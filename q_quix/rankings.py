from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db.models import Count, Q

from .models import AttemptQuestion, ExamAttempt, Subject


_COMPLETED_ATTEMPT_STATUSES = (
    ExamAttempt.Status.SUBMITTED,
    ExamAttempt.Status.TIMED_OUT,
)
_ANSWERED_STATUS = AttemptQuestion.Status.ANSWERED
_UNANSWERED_STATUSES = (
    AttemptQuestion.Status.SKIPPED,
    AttemptQuestion.Status.TIMED_OUT,
)
_ZERO_COUNTS = {
    "correct_count": 0,
    "wrong_count": 0,
    "unanswered_count": 0,
}


def _ranking_benchmark():
    benchmark = settings.Q_QUIX_RANKING_BENCHMARK_CORRECT_ANSWERS
    if isinstance(benchmark, bool) or not isinstance(benchmark, int) or benchmark < 1:
        raise ImproperlyConfigured(
            "Q_QUIX_RANKING_BENCHMARK_CORRECT_ANSWERS must be a positive integer."
        )
    return benchmark


def _as_display_decimal(value):
    with localcontext() as context:
        context.prec = 40
        return (
            Decimal(value.numerator) / Decimal(value.denominator)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_performance_score(correct_count, wrong_count, benchmark=None):
    if correct_count < 0 or wrong_count < 0:
        raise ValueError("Answer counts cannot be negative.")
    benchmark = _ranking_benchmark() if benchmark is None else benchmark
    if isinstance(benchmark, bool) or not isinstance(benchmark, int) or benchmark < 1:
        raise ValueError("The correct-answer benchmark must be a positive integer.")

    attempted_count = correct_count + wrong_count
    accuracy_exact = (
        Fraction(correct_count * 100, attempted_count)
        if attempted_count
        else Fraction(0)
    )
    volume_exact = Fraction(min(correct_count, benchmark) * 100, benchmark)
    performance_exact = (
        accuracy_exact * Fraction(60, 100)
        + volume_exact * Fraction(40, 100)
    )
    return {
        "attempted_count": attempted_count,
        "accuracy": _as_display_decimal(accuracy_exact),
        "volume_score": _as_display_decimal(volume_exact),
        "performance_score": _as_display_decimal(performance_exact),
        "accuracy_exact": accuracy_exact,
        "performance_exact": performance_exact,
    }


def _completed_answer_queryset():
    return AttemptQuestion.objects.filter(
        attempt__status__in=_COMPLETED_ATTEMPT_STATUSES,
        attempt__user__is_active=True,
    )


def _aggregate_answers(group_fields, filters=None):
    queryset = _completed_answer_queryset()
    if filters:
        queryset = queryset.filter(**filters)
    return list(
        queryset.order_by()
        .values(*group_fields)
        .annotate(
            correct_count=Count(
                "pk",
                filter=Q(status=_ANSWERED_STATUS, is_correct=True),
            ),
            wrong_count=Count(
                "pk",
                filter=Q(status=_ANSWERED_STATUS, is_correct=False),
            ),
            unanswered_count=Count(
                "pk",
                filter=Q(status__in=_UNANSWERED_STATUSES),
            ),
        )
    )


def _aggregate_in_progress_answers(user_id, attempt):
    records = (
        AttemptQuestion.objects.filter(
            attempt=attempt,
            status__in=(
                AttemptQuestion.Status.ANSWERED,
                AttemptQuestion.Status.SKIPPED,
                AttemptQuestion.Status.TIMED_OUT,
            ),
        )
        .order_by()
        .values(
            "question__subject_id",
            "question__subject__category_id",
        )
        .annotate(
            correct_count=Count(
                "pk",
                filter=Q(status=_ANSWERED_STATUS, is_correct=True),
            ),
            wrong_count=Count(
                "pk",
                filter=Q(status=_ANSWERED_STATUS, is_correct=False),
            ),
            unanswered_count=Count(
                "pk",
                filter=Q(status__in=_UNANSWERED_STATUSES),
            ),
        )
    )
    return [
        {"attempt__user_id": user_id, **record}
        for record in records
    ]


def _load_users(user_ids):
    if not user_ids:
        return {}
    user_model = get_user_model()
    return user_model._default_manager.filter(pk__in=user_ids).only(
        "pk",
        "username",
        "first_name",
        "last_name",
        "q_quix_profile__user_id",
        "q_quix_profile__profile_picture",
    ).select_related("q_quix_profile").in_bulk()


def _rank_rows(records, users):
    ranked = []
    for source in records:
        record = dict(source)
        record.setdefault(
            "attempted_count",
            record["correct_count"] + record["wrong_count"],
        )
        if record["attempted_count"] == 0:
            continue
        score = calculate_performance_score(
            record["correct_count"],
            record["wrong_count"],
        )
        user_id = record["user_id"]
        record.update(score)
        record["user"] = users.get(user_id)
        record["_rank_key"] = (
            score["performance_exact"],
            score["accuracy_exact"],
            record["correct_count"],
            score["attempted_count"],
        )
        ranked.append(record)

    ranked.sort(key=lambda result: result["_rank_key"], reverse=True)
    previous_key = None
    rank = 0
    for index, record in enumerate(ranked, start=1):
        if record["_rank_key"] != previous_key:
            rank = index
            previous_key = record["_rank_key"]
        record["rank"] = rank
        record["label"] = _ordinal(rank)
        del record["_rank_key"]
    return ranked


def _ordinal(number):
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def leaderboard_rows(*, category_id=None, subject_id=None):
    filters = {}
    if category_id is not None:
        filters["question__subject__category_id"] = category_id
    if subject_id is not None:
        filters["question__subject_id"] = subject_id

    records = _aggregate_answers(
        ("attempt__user_id",),
        filters,
    )
    records = [
        {
            "user_id": record["attempt__user_id"],
            "correct_count": record["correct_count"],
            "wrong_count": record["wrong_count"],
            "unanswered_count": record["unanswered_count"],
            "attempted_count": (
                record["correct_count"] + record["wrong_count"]
            ),
        }
        for record in records
    ]
    users = _load_users({record["user_id"] for record in records})
    return _rank_rows(records, users)


def _add_counts(target, source):
    for key in _ZERO_COUNTS:
        target[key] += source[key]


def _position_for_user(user_id, records, users, user_counts=None):
    ranked = _rank_rows(records, users)
    result = next(
        (record for record in ranked if record["user_id"] == user_id),
        None,
    )
    counts = user_counts or _ZERO_COUNTS
    score = calculate_performance_score(
        counts["correct_count"],
        counts["wrong_count"],
    )
    return {
        **counts,
        **score,
        "rank": result["rank"] if result else None,
        "label": result["label"] if result else "Unranked",
        "participants": len(ranked),
    }


def user_ranking_summary(user_id, current_attempt=None):
    grouped = _aggregate_answers(
        (
            "attempt__user_id",
            "question__subject_id",
            "question__subject__category_id",
        )
    )
    if (
        current_attempt is not None
        and current_attempt.user_id == user_id
        and current_attempt.status == ExamAttempt.Status.IN_PROGRESS
    ):
        grouped.extend(
            _aggregate_in_progress_answers(user_id, current_attempt)
        )
    users = _load_users(
        {record["attempt__user_id"] for record in grouped}
    )

    overall_counts = defaultdict(lambda: dict(_ZERO_COUNTS))
    category_counts = defaultdict(lambda: defaultdict(lambda: dict(_ZERO_COUNTS)))
    subject_counts = defaultdict(lambda: defaultdict(lambda: dict(_ZERO_COUNTS)))
    category_subjects = defaultdict(set)
    for record in grouped:
        current_user_id = record["attempt__user_id"]
        category_id = record["question__subject__category_id"]
        subject_id = record["question__subject_id"]
        _add_counts(overall_counts[current_user_id], record)
        _add_counts(category_counts[category_id][current_user_id], record)
        _add_counts(subject_counts[subject_id][current_user_id], record)
        category_subjects[category_id].add(subject_id)

    overall_records = [
        {"user_id": current_user_id, **counts}
        for current_user_id, counts in overall_counts.items()
    ]
    own_overall_counts = overall_counts.get(user_id, dict(_ZERO_COUNTS))
    overall = _position_for_user(
        user_id,
        overall_records,
        users,
        own_overall_counts,
    )

    subjects = Subject.objects.filter(
        pk__in={
            record["question__subject_id"]
            for record in grouped
        }
    ).select_related("category").in_bulk()
    category_positions = []
    for category_id, users_counts in category_counts.items():
        records = [
            {"user_id": current_user_id, **counts}
            for current_user_id, counts in users_counts.items()
        ]
        own_counts = users_counts.get(user_id)
        if own_counts is None:
            continue
        category = subjects[next(iter(category_subjects[category_id]))].category
        category_positions.append(
            {
                "category": category,
                **_position_for_user(user_id, records, users, own_counts),
            }
        )
    category_positions.sort(key=lambda item: item["category"].name.casefold())

    subject_positions = []
    for subject_id, users_counts in subject_counts.items():
        own_counts = users_counts.get(user_id)
        if own_counts is None:
            continue
        subject = subjects[subject_id]
        records = [
            {"user_id": current_user_id, **counts}
            for current_user_id, counts in users_counts.items()
        ]
        subject_positions.append(
            {
                "subject": subject,
                "category": subject.category,
                **_position_for_user(user_id, records, users, own_counts),
            }
        )
    subject_positions.sort(
        key=lambda item: (
            item["category"].name.casefold(),
            item["subject"].name.casefold(),
        )
    )
    return {
        "overall": overall,
        "categories": category_positions,
        "subjects": subject_positions,
    }


def leaderboard_positions(
    user_id,
    category_id,
    subject_id,
    current_attempt=None,
):
    summary = user_ranking_summary(user_id, current_attempt)
    category = next(
        (
            row
            for row in summary["categories"]
            if row["category"].pk == category_id
        ),
        None,
    )
    subject = next(
        (
            row
            for row in summary["subjects"]
            if row["subject"].pk == subject_id
        ),
        None,
    )
    return {
        "overall": summary["overall"],
        "category": category or _position_for_user(
            user_id,
            [],
            {},
        ),
        "subject": subject or _position_for_user(
            user_id,
            [],
            {},
        ),
    }
