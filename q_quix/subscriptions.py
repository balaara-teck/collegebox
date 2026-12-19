import calendar

from django.db.models import Q
from django.utils import timezone

from .models import (
    AttemptQuestion,
    QQuixSubscription,
    QQuixSubscriptionSettings,
)


def seen_question_count(user):
    resolved_statuses = (
        AttemptQuestion.Status.ANSWERED,
        AttemptQuestion.Status.SKIPPED,
        AttemptQuestion.Status.TIMED_OUT,
    )
    return (
        AttemptQuestion.objects.filter(attempt__user=user)
        .filter(
            Q(status__in=resolved_statuses)
            | Q(question_started_at__isnull=False)
        )
        .values("question_id")
        .distinct()
        .count()
    )


def has_active_subscription(user, *, at=None):
    at = at or timezone.now()
    return QQuixSubscription.objects.filter(
        user=user,
        status=QQuixSubscription.Status.ACTIVE,
        starts_at__lte=at,
        expires_at__gt=at,
    ).exists()


def requires_subscription(user):
    settings = QQuixSubscriptionSettings.get_solo()
    return (
        seen_question_count(user) >= settings.free_question_limit
        and not has_active_subscription(user)
    )


def question_requires_subscription(user, question):
    settings = QQuixSubscriptionSettings.get_solo()
    seen_count = seen_question_count(user)
    if has_active_subscription(user):
        return False
    if question.question_started_at is not None:
        return seen_count > settings.free_question_limit
    return seen_count >= settings.free_question_limit


def subscription_expiry(started_at, plan):
    months = 1 if plan == QQuixSubscription.Plan.MONTHLY else 12
    month_index = started_at.month - 1 + months
    year = started_at.year + month_index // 12
    month = month_index % 12 + 1
    day = min(started_at.day, calendar.monthrange(year, month)[1])
    return started_at.replace(year=year, month=month, day=day)
