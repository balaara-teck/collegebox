from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Count, Q

from .models import AttemptQuestion, ExamAttempt, Subject


_COMPLETED_STATUSES = (
    ExamAttempt.Status.SUBMITTED,
    ExamAttempt.Status.TIMED_OUT,
)
def calculate_attempt_score(correct_count, wrong_count, unanswered_count=0, skipped_count=0):
    if min(correct_count, wrong_count, unanswered_count, skipped_count) < 0:
        raise ValueError("Question counts cannot be negative.")
    points = (
        Decimal(correct_count) * Decimal("3")
        - Decimal(wrong_count)
        + Decimal(unanswered_count) * Decimal("0.3")
    )
    return points.quantize(Decimal("0.01"))


def calculate_performance_score(correct_count, wrong_count, unanswered_count=0, skipped_count=0, benchmark=None):
    attempted_count = correct_count + wrong_count
    points = calculate_attempt_score(
        correct_count,
        wrong_count,
        unanswered_count,
        skipped_count,
    )
    accuracy = (
        Decimal(correct_count) * Decimal("100") / Decimal(attempted_count)
        if attempted_count
        else Decimal("0")
    ).quantize(Decimal("0.01"))
    return {
        "attempted_count": attempted_count,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "unanswered_count": unanswered_count,
        "skipped_count": skipped_count,
        "accuracy": accuracy,
        "performance_score": points,
        "cumulative_points": points,
        "total_points": points,
        "volume_score": Decimal("100.00") if benchmark else points,
        "performance_exact": points,
        "accuracy_exact": accuracy,
    }


def _points_for_counts(counts):
    return calculate_attempt_score(
        counts["correct_count"],
        counts["wrong_count"],
        counts["unanswered_count"],
        counts["skipped_count"],
    )


def _load_users(user_ids):
    if not user_ids:
        return {}
    return get_user_model()._default_manager.filter(
        pk__in=user_ids,
        is_active=True,
    ).only(
        "pk",
        "username",
        "first_name",
        "last_name",
        "q_quix_profile__profile_picture",
    ).select_related("q_quix_profile").in_bulk()


def _resolved_answer_queryset():
    return AttemptQuestion.objects.filter(
        attempt__user__is_active=True,
        status__in=(
            AttemptQuestion.Status.ANSWERED,
            AttemptQuestion.Status.SKIPPED,
            AttemptQuestion.Status.TIMED_OUT,
        ),
    )


def _rank_users(records):
    ranked = []
    for record in records:
        record = dict(record)
        record["total_points"] = record.get(
            "total_points",
            _points_for_counts(record),
        )
        record["performance_score"] = record["total_points"]
        record["attempted_count"] = (
            record["correct_count"] + record["wrong_count"]
        )
        ranked.append(record)
    ranked.sort(
        key=lambda row: (
            row["total_points"],
            row["correct_count"],
            row["attempted_count"],
        ),
        reverse=True,
    )
    previous_points = None
    rank = 0
    for index, row in enumerate(ranked, start=1):
        if row["total_points"] != previous_points:
            rank = index
            previous_points = row["total_points"]
        row["rank"] = rank
        row["label"] = f"{rank}"
        row["participants"] = len(ranked)
        row["accuracy"] = (
            Decimal(row["correct_count"]) * Decimal("100")
            / Decimal(row["attempted_count"])
            if row["attempted_count"]
            else Decimal("0")
        ).quantize(Decimal("0.01"))
    return ranked


def leaderboard_rows(*, category_id=None, subject_id=None, question_id=None):
    answers = _resolved_answer_queryset()
    if category_id is not None:
        answers = answers.filter(question__subject__category_id=category_id)
    if subject_id is not None:
        answers = answers.filter(question__subject_id=subject_id)
    if question_id is not None:
        answers = answers.filter(question_id=question_id)

    records = [
        {
            "user_id": row["attempt__user_id"],
            "correct_count": row["correct_count"],
            "wrong_count": row["wrong_count"],
            "unanswered_count": row["unanswered_count"],
            "skipped_count": row["skipped_count"],
            "completed_examinations": row["completed_examinations"],
            "total_points": _points_for_counts(row),
        }
        for row in answers.order_by()
        .values("attempt__user_id")
        .annotate(
            correct_count=Count(
                "pk",
                filter=Q(status=AttemptQuestion.Status.ANSWERED, is_correct=True),
            ),
            wrong_count=Count(
                "pk",
                filter=Q(status=AttemptQuestion.Status.ANSWERED, is_correct=False),
            ),
            unanswered_count=Count(
                "pk",
                filter=Q(status=AttemptQuestion.Status.TIMED_OUT),
            ),
            skipped_count=Count(
                "pk",
                filter=Q(status=AttemptQuestion.Status.SKIPPED),
            ),
            completed_examinations=Count(
                "attempt_id",
                filter=Q(
                    attempt__status__in=_COMPLETED_STATUSES,
                    attempt__score_applied=True,
                ),
                distinct=True,
            ),
        )
    ]
    users = _load_users({record["user_id"] for record in records})
    ranked = _rank_users(records)
    for row in ranked:
        row["user"] = users.get(row["user_id"])
    return ranked


def user_ranking_summary(user_id, current_attempt=None):
    overall_records = leaderboard_rows()
    own_overall = next(
        (row for row in overall_records if row["user_id"] == user_id),
        None,
    )
    if own_overall is None:
        own_overall = {
            "rank": None,
            "label": "Unranked",
            "total_points": Decimal("0.00"),
            "participants": len(overall_records),
            "correct_count": 0,
            "wrong_count": 0,
            "unanswered_count": 0,
            "skipped_count": 0,
            "attempted_count": 0,
            "completed_examinations": 0,
        }

    category_rows = []
    for category_id in _resolved_answer_queryset().order_by().values_list(
        "question__subject__category_id",
        flat=True,
    ).distinct():
        rows = leaderboard_rows(category_id=category_id)
        category = Subject.objects.select_related("category").filter(
            category_id=category_id
        ).first()
        if not rows or not category:
            continue
        own = next((row for row in rows if row["user_id"] == user_id), None)
        if own:
            category_rows.append({
                "category": category.category,
                **own,
            })
    category_rows.sort(key=lambda row: row["category"].name.casefold())

    subject_rows = []
    for subject_id in _resolved_answer_queryset().order_by().values_list(
        "question__subject_id",
        flat=True,
    ).distinct():
        subject = Subject.objects.select_related("category").filter(pk=subject_id).first()
        if not subject:
            continue
        rows = leaderboard_rows(subject_id=subject_id)
        own = next((row for row in rows if row["user_id"] == user_id), None)
        if own:
            subject_rows.append({
                "subject": subject,
                "category": subject.category,
                **own,
            })

    if current_attempt and current_attempt.user_id == user_id:
        answered = AttemptQuestion.objects.filter(
            attempt=current_attempt,
            status=AttemptQuestion.Status.ANSWERED,
        )
        live_correct = answered.filter(is_correct=True).count()
        live_wrong = answered.filter(is_correct=False).count()
        live_skipped = AttemptQuestion.objects.filter(
            attempt=current_attempt,
            status=AttemptQuestion.Status.SKIPPED,
        ).count()
        live_unanswered = AttemptQuestion.objects.filter(
            attempt=current_attempt,
            status=AttemptQuestion.Status.TIMED_OUT,
        ).count()
        live_points = calculate_attempt_score(
            live_correct,
            live_wrong,
            live_unanswered,
            live_skipped,
        )

        own_overall["live_points"] = live_points
        own_overall["live_correct"] = live_correct
        own_overall["live_wrong"] = live_wrong
        own_overall["live_skipped"] = live_skipped
        own_overall["live_unanswered"] = live_unanswered

    return {
        "overall": own_overall,
        "categories": category_rows,
        "subjects": subject_rows,
    }


def leaderboard_positions(user_id, category_id, subject_id, current_attempt=None):
    summary = user_ranking_summary(user_id, current_attempt)
    category = next(
        (row for row in summary["categories"] if row["category"].pk == category_id),
        None,
    )
    subject = next(
        (row for row in summary["subjects"] if row["subject"].pk == subject_id),
        None,
    )
    return {
        "overall": summary["overall"],
        "category": category,
        "subject": subject,
    }
