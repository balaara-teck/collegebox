from collections import Counter
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Count, Q

from .models import AttemptQuestion, ExamAttempt, Subject


_COMPLETED_STATUSES = (
    ExamAttempt.Status.SUBMITTED,
    ExamAttempt.Status.TIMED_OUT,
)
_RESOLVED_STATUSES = (
    AttemptQuestion.Status.ANSWERED,
    AttemptQuestion.Status.SKIPPED,
    AttemptQuestion.Status.TIMED_OUT,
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
        status__in=_RESOLVED_STATUSES,
    )


def _timedelta_microseconds(value):
    return (
        (value.days * 86400 + value.seconds) * 1_000_000
        + value.microseconds
    )


def _question_time_microseconds(answer, next_question_started_at=None):
    started_at = answer["question_started_at"]
    if started_at is None:
        return 0

    ended_at = answer["left_at"] or answer["answered_at"]
    if ended_at is None and answer["status"] == AttemptQuestion.Status.SKIPPED:
        ended_at = next_question_started_at or answer["attempt__submitted_at"]
    if (
        ended_at is None
        and answer["status"] == AttemptQuestion.Status.TIMED_OUT
    ):
        ended_at = answer["question_expires_at"]
    if ended_at is None:
        return 0

    time_limit = answer["time_limit_seconds"] * 1_000_000
    expires_at = answer["question_expires_at"]
    if expires_at is None:
        elapsed = _timedelta_microseconds(ended_at - started_at)
    else:
        elapsed = time_limit - _timedelta_microseconds(expires_at - ended_at)
    return min(time_limit, max(0, elapsed))


def _filter_leaderboard_scope(
    answers,
    *,
    category_id=None,
    subject_id=None,
    question_id=None,
):
    if category_id is not None:
        answers = answers.filter(question__subject__category_id=category_id)
    if subject_id is not None:
        answers = answers.filter(question__subject_id=subject_id)
    if question_id is not None:
        answers = answers.filter(question_id=question_id)
    return answers


def _question_tiebreak_stats(
    user_ids,
    *,
    category_id=None,
    subject_id=None,
    question_id=None,
):
    stats = {}
    if not user_ids:
        return stats

    scoped_answers = _filter_leaderboard_scope(
        _resolved_answer_queryset().filter(attempt__user_id__in=user_ids),
        category_id=category_id,
        subject_id=subject_id,
        question_id=question_id,
    )
    scoped_attempt_ids = (
        scoped_answers.order_by().values("attempt_id").distinct()
    )
    answers = list(
        AttemptQuestion.objects.filter(
            attempt__user__is_active=True,
            attempt__user_id__in=user_ids,
            attempt_id__in=scoped_attempt_ids,
        )
        .order_by("attempt_id", "position")
        .values(
            "pk",
            "question_id",
            "question__subject_id",
            "question__subject__category_id",
            "attempt__user_id",
            "attempt_id",
            "attempt__submitted_at",
            "position",
            "status",
            "time_limit_seconds",
            "question_started_at",
            "question_expires_at",
            "answered_at",
            "left_at",
        )
    )
    for index, answer in enumerate(answers):
        if answer["status"] not in _RESOLVED_STATUSES:
            continue
        if (
            category_id is not None
            and answer["question__subject__category_id"] != category_id
        ):
            continue
        if (
            subject_id is not None
            and answer["question__subject_id"] != subject_id
        ):
            continue
        if question_id is not None and answer["question_id"] != question_id:
            continue
        next_question_started_at = None
        if (
            index + 1 < len(answers)
            and answers[index + 1]["attempt_id"] == answer["attempt_id"]
        ):
            next_question_started_at = answers[index + 1][
                "question_started_at"
            ]
        user_stats = stats.setdefault(
            answer["attempt__user_id"],
            {"total_questions_seen": 0, "total_time_microseconds": 0},
        )
        user_stats["total_questions_seen"] += 1
        user_stats["total_time_microseconds"] += _question_time_microseconds(
            answer,
            next_question_started_at,
        )
    return stats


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
        record["total_questions_seen"] = record.get(
            "total_questions_seen",
            record["correct_count"]
            + record["wrong_count"]
            + record["unanswered_count"]
            + record["skipped_count"],
        )
        record["total_time_seconds"] = record.get(
            "total_time_seconds",
            Decimal("0"),
        )
        ranked.append(record)
    ranked.sort(
        key=lambda row: (
            -row["total_points"],
            -row["total_questions_seen"],
            row["total_time_seconds"],
            row["user_id"],
        )
    )
    performance_counts = Counter(
        (
            row["total_points"],
            row["total_questions_seen"],
            row["total_time_seconds"],
        )
        for row in ranked
    )
    for index, row in enumerate(ranked, start=1):
        row["rank"] = index
        row["label"] = f"{index}"
        row["participants"] = len(ranked)
        row["has_similar_performance"] = performance_counts[
            (
                row["total_points"],
                row["total_questions_seen"],
                row["total_time_seconds"],
            )
        ] > 1
        row["accuracy"] = (
            Decimal(row["correct_count"]) * Decimal("100")
            / Decimal(row["attempted_count"])
            if row["attempted_count"]
            else Decimal("0")
        ).quantize(Decimal("0.01"))
    return ranked


def leaderboard_rows(*, category_id=None, subject_id=None, question_id=None):
    answers = _filter_leaderboard_scope(
        _resolved_answer_queryset(),
        category_id=category_id,
        subject_id=subject_id,
        question_id=question_id,
    )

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
    tiebreak_stats = _question_tiebreak_stats(
        {record["user_id"] for record in records},
        category_id=category_id,
        subject_id=subject_id,
        question_id=question_id,
    )
    for record in records:
        stats = tiebreak_stats.get(
            record["user_id"],
            {"total_questions_seen": 0, "total_time_microseconds": 0},
        )
        record["total_questions_seen"] = stats["total_questions_seen"]
        record["total_time_seconds"] = (
            Decimal(stats["total_time_microseconds"]) / Decimal("1000000")
        )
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
