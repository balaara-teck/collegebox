import uuid
from decimal import Decimal

import requests

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .exam_engine import (
    ExistingActiveAttempt,
    NoQuestionsAvailable,
    finalize_attempt,
    leaderboard_positions,
    mark_question_timed_out,
    start_question_timer,
    switch_attempt_subject,
    create_attempt,
    resolved_question_ids,
)
from .exam_catalogue import (
    available_exam_categories,
    available_exam_questions,
    available_exam_subjects,
)
from .forms import (
    ExamCategoryForm,
    ExamSelectionForm,
    QQuixProfileForm,
    QuestionForm,
    SubjectForm,
)
from .models import (
    AttemptQuestion,
    ExamAttempt,
    ExamCategory,
    QQuixProfile,
    QQuixSubscription,
    QQuixSubscriptionSettings,
    Question,
    Subject,
)
from .subscriptions import (
    has_active_subscription,
    question_requires_subscription,
    requires_subscription,
    seen_question_count,
    subscription_expiry,
)
from .rankings import (
    calculate_attempt_score,
    leaderboard_rows,
    user_ranking_summary,
)


RESOURCE_CONFIG = {
    "categories": {
        "model": ExamCategory,
        "form": ExamCategoryForm,
        "title": "Categories",
        "singular": "Category",
        "search": ("name", "description"),
    },
    "subjects": {
        "model": Subject,
        "form": SubjectForm,
        "title": "Subjects",
        "singular": "Subject",
        "search": ("name", "slug", "category__name"),
    },
    "questions": {
        "model": Question,
        "form": QuestionForm,
        "title": "Questions",
        "singular": "Question",
        "search": ("text", "subject__name", "subject__category__name"),
    },
}


def _active_attempt_for(user):
    if not user or not user.is_authenticated:
        return None
    return (
        ExamAttempt.objects.filter(
            user=user,
            status=ExamAttempt.Status.IN_PROGRESS,
        )
        .select_related("subject", "subject__category")
        .order_by("-started_at")
        .first()
    )


def _active_attempt_content_available(attempt):
    if (
        not attempt
        or not attempt.subject.is_active
        or not attempt.subject.category.is_active
    ):
        return False
    return AttemptQuestion.objects.filter(
        attempt=attempt,
        position=attempt.current_position,
        question__is_active=True,
        question__subject=attempt.subject,
        question__subject__is_active=True,
        question__subject__category__is_active=True,
    ).exists()


def _resolved_question_statuses():
    return (
        AttemptQuestion.Status.ANSWERED,
        AttemptQuestion.Status.SKIPPED,
        AttemptQuestion.Status.TIMED_OUT,
    )


def _global_question_number(attempt, position):
    previous_question_count = AttemptQuestion.objects.filter(
        attempt__user_id=attempt.user_id,
        status__in=_resolved_question_statuses(),
    ).exclude(attempt=attempt).values("question_id").distinct().count()
    return previous_question_count + position


def _lifetime_question_counts(user):
    answers = AttemptQuestion.objects.filter(
        attempt__user=user,
    )
    counts = answers.aggregate(
        answered_count=Count(
            "pk",
            filter=Q(status=AttemptQuestion.Status.ANSWERED),
        ),
        correct_count=Count(
            "pk",
            filter=Q(
                status=AttemptQuestion.Status.ANSWERED,
                is_correct=True,
            ),
        ),
        wrong_count=Count(
            "pk",
            filter=Q(
                status=AttemptQuestion.Status.ANSWERED,
                is_correct=False,
            ),
        ),
        unanswered_count=Count(
            "pk",
            filter=Q(status=AttemptQuestion.Status.TIMED_OUT),
        ),
        skipped_count=Count(
            "pk",
            filter=Q(status=AttemptQuestion.Status.SKIPPED),
        ),
    )
    counts["seen_count"] = answers.filter(
        Q(status__in=_resolved_question_statuses())
        | Q(question_started_at__isnull=False)
    ).values("question_id").distinct().count()
    counts["missed_count"] = (
        counts["unanswered_count"] + counts["skipped_count"]
    )
    counts["total_points"] = calculate_attempt_score(
        counts["correct_count"],
        counts["wrong_count"],
        counts["unanswered_count"],
        counts["skipped_count"],
    )
    return counts


def _home_context(user=None):
    active_attempt = _active_attempt_for(user)
    latest_attempt = None
    if user and user.is_authenticated:
        latest_attempt = (
            ExamAttempt.objects.filter(user=user)
            .select_related("subject", "subject__category")
            .order_by("-started_at")
            .first()
        )
    result_attempt = active_attempt or latest_attempt
    return {
        "active_attempt": active_attempt,
        "active_attempt_content_available": _active_attempt_content_available(
            active_attempt
        ),
        "result_attempt": result_attempt,
        "active_question_number": (
            _global_question_number(
                active_attempt,
                active_attempt.current_position,
            )
            if active_attempt
            else None
        ),
    }


def _exam_selection_context(form=None, user=None):
    categories = available_exam_categories()
    subjects = available_exam_subjects()
    subscription_settings = QQuixSubscriptionSettings.get_solo()
    seen_count = (
        seen_question_count(user)
        if user and user.is_authenticated
        else 0
    )
    return {
        **_home_context(user=user),
        "selection_form": form or ExamSelectionForm(),
        "categories": categories,
        "subjects": subjects,
        "seen_question_count": seen_count,
        "free_question_limit": subscription_settings.free_question_limit,
        "has_active_subscription": (
            has_active_subscription(user)
            if user and user.is_authenticated
            else False
        ),
        "selection_data": {
            "categories": list(categories.values("id")),
            "subjects": list(subjects.values("id", "category_id")),
        },
    }


def home(request):
    return render(
        request,
        "q_quix/home.html",
        _home_context(user=request.user),
    )


@login_required
def exam_selection(request):
    return render(
        request,
        "q_quix/exam_selection.html",
        _exam_selection_context(user=request.user),
    )


@login_required
def subscription_plans(request):
    subscription_settings = QQuixSubscriptionSettings.get_solo()
    active_subscription = (
        QQuixSubscription.objects.filter(
            user=request.user,
            status=QQuixSubscription.Status.ACTIVE,
            starts_at__lte=timezone.now(),
            expires_at__gt=timezone.now(),
        )
        .order_by("-expires_at")
        .first()
    )
    return render(
        request,
        "q_quix/subscription_plans.html",
        {
            "subscription_settings": subscription_settings,
            "seen_question_count": seen_question_count(request.user),
            "active_subscription": active_subscription,
        },
    )


@login_required
@require_POST
def start_subscription(request):
    plan = request.POST.get("plan")
    if plan not in QQuixSubscription.Plan.values:
        messages.error(request, "Choose a valid subscription plan.")
        return redirect("q_quix:subscription_plans")

    if has_active_subscription(request.user):
        messages.info(request, "You already have an active subscription.")
        return redirect("q_quix:exam_selection")

    if not request.user.email:
        messages.error(
            request,
            "Please add an email address to your account before subscribing.",
        )
        return redirect("q_quix:subscription_plans")

    if not settings.PAYSTACK_SECRET_KEY:
        messages.error(request, "Payment configuration is unavailable.")
        return redirect("q_quix:subscription_plans")

    subscription_settings = QQuixSubscriptionSettings.get_solo()
    amount = (
        subscription_settings.monthly_price
        if plan == QQuixSubscription.Plan.MONTHLY
        else subscription_settings.yearly_price
    )
    reference = f"QQ-{uuid.uuid4().hex}"
    subscription = QQuixSubscription.objects.create(
        user=request.user,
        plan=plan,
        amount=amount,
        reference=reference,
    )
    callback_url = request.build_absolute_uri(
        reverse("q_quix:subscription_callback")
    )
    headers = {
        "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "email": request.user.email,
        "amount": int(amount * 100),
        "currency": "GHS",
        "reference": reference,
        "callback_url": callback_url,
        "metadata": {
            "subscription_reference": reference,
            "user_id": request.user.pk,
            "plan": plan,
        },
    }

    try:
        response = requests.post(
            "https://api.paystack.co/transaction/initialize",
            headers=headers,
            json=payload,
            timeout=30,
        )
        response_data = response.json()
    except requests.RequestException:
        messages.error(
            request,
            "We could not contact Paystack. Please try again shortly.",
        )
        return redirect("q_quix:subscription_plans")
    except ValueError:
        response_data = {}

    data = (
        response_data.get("data", {})
        if isinstance(response_data, dict)
        else {}
    )
    authorization_url = (
        data.get("authorization_url")
        if isinstance(data, dict)
        else None
    )
    if (
        response.status_code == 200
        and isinstance(response_data, dict)
        and response_data.get("status")
        and authorization_url
    ):
        return redirect(authorization_url)

    subscription.status = QQuixSubscription.Status.FAILED
    subscription.save(update_fields=("status",))
    message = (
        response_data.get("message", "Could not initialize payment.")
        if isinstance(response_data, dict)
        else "Paystack returned an unexpected response."
    )
    messages.error(request, message)
    return redirect("q_quix:subscription_plans")


@login_required
def subscription_callback(request):
    reference = request.GET.get("reference")
    if not reference:
        messages.error(request, "Payment reference is missing.")
        return redirect("q_quix:subscription_plans")

    subscription = get_object_or_404(
        QQuixSubscription,
        reference=reference,
        user=request.user,
    )
    if subscription.status == QQuixSubscription.Status.ACTIVE:
        return redirect("q_quix:exam_selection")

    if not settings.PAYSTACK_SECRET_KEY:
        messages.error(request, "Payment configuration is unavailable.")
        return redirect("q_quix:subscription_plans")

    try:
        response = requests.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={
                "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
            },
            timeout=30,
        )
        result = response.json()
    except (requests.RequestException, ValueError):
        messages.error(
            request,
            "We could not verify your payment. Please try again shortly.",
        )
        return redirect("q_quix:subscription_plans")

    payment_data = result.get("data", {}) if isinstance(result, dict) else {}
    payment_is_valid = (
        response.status_code == 200
        and isinstance(result, dict)
        and result.get("status")
        and isinstance(payment_data, dict)
        and payment_data.get("status") == "success"
        and payment_data.get("reference") == subscription.reference
        and payment_data.get("amount") == int(subscription.amount * 100)
        and payment_data.get("currency") == "GHS"
    )
    if not payment_is_valid:
        if subscription.status == QQuixSubscription.Status.PENDING:
            subscription.status = QQuixSubscription.Status.FAILED
            subscription.save(update_fields=("status",))
        messages.error(
            request,
            "Payment was not successful or the payment details did not match.",
        )
        return redirect("q_quix:subscription_plans")

    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        locked_subscription = QQuixSubscription.objects.select_for_update().get(
            pk=subscription.pk,
        )
        if locked_subscription.status == QQuixSubscription.Status.PENDING:
            now = timezone.now()
            latest_subscription = (
                QQuixSubscription.objects.filter(
                    user=request.user,
                    status=QQuixSubscription.Status.ACTIVE,
                    expires_at__gt=now,
                )
                .order_by("-expires_at")
                .first()
            )
            starts_at = (
                max(now, latest_subscription.expires_at)
                if latest_subscription
                else now
            )
            locked_subscription.starts_at = starts_at
            locked_subscription.expires_at = subscription_expiry(
                starts_at,
                locked_subscription.plan,
            )
            locked_subscription.status = QQuixSubscription.Status.ACTIVE
            locked_subscription.save(
                update_fields=("starts_at", "expires_at", "status"),
            )

    messages.success(request, "Your subscription is active.")
    return redirect("q_quix:exam_selection")


@login_required
@require_POST
def start_exam(request):
    active_attempt = _active_attempt_for(request.user)
    form = ExamSelectionForm(request.POST)
    if active_attempt:
        if not form.is_valid():
            return redirect("q_quix:exam_take", attempt_id=active_attempt.pk)

        selected_subject = form.cleaned_data["subject"]
        if (
            selected_subject.pk == active_attempt.subject_id
            and _active_attempt_content_available(active_attempt)
        ):
            return redirect("q_quix:exam_take", attempt_id=active_attempt.pk)
        if requires_subscription(request.user):
            return redirect("q_quix:subscription_plans")

        try:
            switch_attempt_subject(active_attempt, selected_subject)
        except NoQuestionsAvailable:
            messages.error(
                request,
                "There are no active questions left in that subject that you have not already answered, skipped, or timed out.",
            )
            return render(
                request,
                "q_quix/exam_selection.html",
                _exam_selection_context(form=form, user=request.user),
                status=400,
            )
        return redirect("q_quix:exam_take", attempt_id=active_attempt.pk)

    if not form.is_valid():
        return render(
            request,
            "q_quix/exam_selection.html",
            _exam_selection_context(form=form, user=request.user),
            status=400,
        )

    if requires_subscription(request.user):
        return redirect("q_quix:subscription_plans")

    try:
        attempt = create_attempt(
            request.user,
            form.cleaned_data["subject"],
        )
    except ExistingActiveAttempt as exc:
        return redirect("q_quix:exam_take", attempt_id=exc.attempt.pk)
    except NoQuestionsAvailable:
        messages.error(
            request,
            "There are no active questions left in this subject that you have not already answered, skipped, or timed out.",
        )
        return render(
            request,
            "q_quix/exam_selection.html",
            _exam_selection_context(form=form, user=request.user),
            status=400,
        )
    return redirect("q_quix:exam_take", attempt_id=attempt.pk)


def _question_counts(attempt):
    answers = AttemptQuestion.objects.filter(attempt=attempt)
    correct_count = answers.filter(
            status=AttemptQuestion.Status.ANSWERED,
            is_correct=True,
        ).count()
    wrong_count = answers.filter(
            status=AttemptQuestion.Status.ANSWERED,
            is_correct=False,
        ).count()
    unanswered_count = answers.filter(
            status=AttemptQuestion.Status.TIMED_OUT,
        ).count()
    skipped_count = answers.filter(
            status=AttemptQuestion.Status.SKIPPED,
        ).count()
    attempted_count = answers.filter(
            status=AttemptQuestion.Status.ANSWERED,
        ).count()
    progress_count = answers.exclude(
            status=AttemptQuestion.Status.PENDING,
        ).count()
    return {
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "unanswered_count": unanswered_count,
        "skipped_count": skipped_count,
        "attempted_count": attempted_count,
        "progress_count": progress_count,
        "current_points": calculate_attempt_score(
            correct_count,
            wrong_count,
            unanswered_count,
            skipped_count,
        ),
    }


def _advance_attempt(locked_attempt, now):
    locked_attempt.current_position += 1
    locked_attempt.save(update_fields=("current_position",))
    if locked_attempt.current_position > locked_attempt.total_questions:
        return True

    next_question = AttemptQuestion.objects.select_for_update().get(
        attempt=locked_attempt,
        position=locked_attempt.current_position,
    )
    if not requires_subscription(locked_attempt.user):
        start_question_timer(next_question, now)
    return False


def _render_timeout(request, attempt, current):
    return render(
        request,
        "q_quix/timeout_reveal.html",
        {
            "attempt": attempt,
            "current": current,
            "question": current.question,
            "question_number": _global_question_number(
                attempt,
                current.position,
            ),
            "lifetime_stats": _lifetime_question_counts(request.user),
            **_question_counts(attempt),
        },
    )


def _render_exam_question(request, attempt, current):
    expires_at = start_question_timer(current)
    is_frozen = current.question_paused_at is not None
    time_remaining = max(
        0,
        int(
            (
                expires_at
                - (
                    current.question_paused_at
                    if is_frozen
                    else timezone.now()
                )
            ).total_seconds()
        ),
    )
    options = [
        (option, value)
        for option, value in (
            ("A", current.question.option_a),
            ("B", current.question.option_b),
            ("C", current.question.option_c),
            ("D", current.question.option_d),
        )
        if value.strip()
    ]
    return render(
        request,
        "q_quix/exam_take.html",
        {
            "attempt": attempt,
            "current": current,
            "position": current.position,
            "question_number": _global_question_number(
                attempt,
                current.position,
            ),
            "question": current.question,
            "options": options,
            "time_remaining": time_remaining,
            "is_frozen": is_frozen,
            "lifetime_stats": _lifetime_question_counts(request.user),
            "leaderboard": leaderboard_positions(attempt),
            "exam_counts": _question_counts(attempt),
        },
    )


@login_required
def exam_take(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("subject", "subject__category"),
        pk=attempt_id,
        user=request.user,
    )
    if attempt.status != ExamAttempt.Status.IN_PROGRESS:
        return redirect("q_quix:exam_result", attempt_id=attempt.pk)
    if attempt.current_position > attempt.total_questions:
        attempt = finalize_attempt(attempt)
        return redirect("q_quix:exam_result", attempt_id=attempt.pk)
    if not _active_attempt_content_available(attempt):
        messages.info(
            request,
            "The current question or subject is no longer available. Choose an active subject to continue.",
        )
        return redirect("q_quix:exam_selection")

    now = timezone.now()
    expired = False
    leave = False
    redirect_to_result = False
    invalid_answer = False
    timer_toggled = False
    unavailable_content = False
    subscription_required = False

    with transaction.atomic():
        locked_attempt = ExamAttempt.objects.select_for_update().get(
            pk=attempt.pk,
            user=request.user,
        )
        if locked_attempt.status != ExamAttempt.Status.IN_PROGRESS:
            return redirect(
                "q_quix:exam_result",
                attempt_id=locked_attempt.pk,
            )
        if locked_attempt.current_position > locked_attempt.total_questions:
            redirect_to_result = True
            current = None
        else:
            current = AttemptQuestion.objects.select_for_update().select_related(
                "question",
                "question__subject",
                "question__subject__category",
            ).get(
                attempt=locked_attempt,
                position=locked_attempt.current_position,
            )
            if (
                not locked_attempt.subject.is_active
                or not locked_attempt.subject.category.is_active
                or not current.question.is_active
                or not current.question.subject.is_active
                or not current.question.subject.category.is_active
                or current.question.subject_id != locked_attempt.subject_id
            ):
                unavailable_content = True
            elif (
                question_requires_subscription(request.user, current)
            ):
                subscription_required = True
            elif request.method == "POST":
                try:
                    posted_position = int(request.POST.get("position", ""))
                except (TypeError, ValueError):
                    posted_position = None
                if posted_position != current.position:
                    return redirect(
                        "q_quix:exam_take",
                        attempt_id=locked_attempt.pk,
                    )

                action = request.POST.get("action")
                if current.status == AttemptQuestion.Status.TIMED_OUT:
                    if action == "continue":
                        _advance_attempt(locked_attempt, now)
                        redirect_to_result = True
                    else:
                        expired = True
                elif current.status != AttemptQuestion.Status.PENDING:
                    redirect_to_result = _advance_attempt(
                        locked_attempt,
                        now,
                    )
                else:
                    expires_at = start_question_timer(current, now)
                    if current.question_paused_at:
                        if action == "unfreeze":
                            current.question_expires_at = now + (
                                expires_at - current.question_paused_at
                            )
                            current.question_paused_at = None
                            current.save(
                                update_fields=(
                                    "question_expires_at",
                                    "question_paused_at",
                                )
                            )
                            timer_toggled = True
                    elif expires_at <= now or action == "timeout":
                        expired = mark_question_timed_out(current, now)
                        if not expired:
                            expired = (
                                current.status
                                == AttemptQuestion.Status.TIMED_OUT
                            )
                    elif action == "freeze":
                        current.question_paused_at = now
                        current.save(update_fields=("question_paused_at",))
                        timer_toggled = True
                    elif action == "leave":
                        selected_option = request.POST.get(
                            "selected_option",
                            "",
                        )
                        valid_options = {
                            option
                            for option, value in (
                                ("A", current.question.option_a),
                                ("B", current.question.option_b),
                                ("C", current.question.option_c),
                                ("D", current.question.option_d),
                            )
                            if value.strip()
                        }
                        if selected_option and selected_option not in valid_options:
                            invalid_answer = True
                        elif selected_option:
                            current.selected_option = selected_option
                            current.save(update_fields=("selected_option",))
                            leave = True
                        else:
                            leave = True
                    elif action == "skip":
                        current.selected_option = ""
                        current.is_correct = None
                        current.status = AttemptQuestion.Status.SKIPPED
                        current.answered_at = None
                        current.left_at = now
                        current.save(
                            update_fields=(
                                "selected_option",
                                "is_correct",
                                "status",
                                "answered_at",
                                "left_at",
                            )
                        )
                        redirect_to_result = _advance_attempt(
                            locked_attempt,
                            now,
                        )
                    elif action == "answer":
                        selected_option = request.POST.get(
                            "selected_option",
                            "",
                        )
                        valid_options = {
                            option
                            for option, value in (
                                ("A", current.question.option_a),
                                ("B", current.question.option_b),
                                ("C", current.question.option_c),
                                ("D", current.question.option_d),
                            )
                            if value.strip()
                        }
                        if selected_option not in valid_options:
                            invalid_answer = True
                        else:
                            current.selected_option = selected_option
                            current.is_correct = (
                                selected_option
                                == current.question.correct_option
                            )
                            current.status = AttemptQuestion.Status.ANSWERED
                            current.answered_at = now
                            current.left_at = now
                            current.save(
                                update_fields=(
                                    "selected_option",
                                    "is_correct",
                                    "status",
                                    "answered_at",
                                    "left_at",
                                )
                            )
                            redirect_to_result = _advance_attempt(
                                locked_attempt,
                                now,
                            )

    if unavailable_content:
        messages.info(
            request,
            "The current question or subject is no longer available. Choose an active subject to continue.",
        )
        return redirect("q_quix:exam_selection")
    if subscription_required:
        return redirect("q_quix:subscription_plans")
    if expired:
        return _render_timeout(request, attempt, current)
    if redirect_to_result:
        if locked_attempt.current_position > locked_attempt.total_questions:
            finalize_attempt(locked_attempt)
            return redirect(
                "q_quix:exam_result",
                attempt_id=locked_attempt.pk,
            )
        return redirect("q_quix:exam_take", attempt_id=locked_attempt.pk)
    if timer_toggled:
        return redirect("q_quix:exam_take", attempt_id=locked_attempt.pk)
    if leave:
        messages.info(request, "Your progress is saved. Resume the exam anytime.")
        return redirect("q_quix:home")
    if invalid_answer:
        messages.error(request, "Select a valid answer option.")
        return redirect("q_quix:exam_take", attempt_id=attempt.pk)

    if current.status == AttemptQuestion.Status.TIMED_OUT:
        return _render_timeout(request, attempt, current)
    if current.status != AttemptQuestion.Status.PENDING:
        return redirect("q_quix:exam_take", attempt_id=attempt.pk)
    if (
        not current.question_paused_at
        and current.question_expires_at
        and current.question_expires_at <= now
    ):
        with transaction.atomic():
            current = AttemptQuestion.objects.select_for_update().select_related(
                "question"
            ).get(pk=current.pk)
            expired = mark_question_timed_out(current, timezone.now())
        if expired:
            return _render_timeout(request, attempt, current)
    return _render_exam_question(request, attempt, current)


@login_required
def exam_result(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("subject", "subject__category"),
        pk=attempt_id,
        user=request.user,
    )
    is_in_progress = attempt.status == ExamAttempt.Status.IN_PROGRESS
    if attempt.status == ExamAttempt.Status.IN_PROGRESS:
        if attempt.current_position > attempt.total_questions:
            attempt = finalize_attempt(attempt)
            is_in_progress = False
        else:
            is_in_progress = True
    suggested_subjects = []
    if not is_in_progress:
        available_subject_ids = available_exam_questions().exclude(
            pk__in=resolved_question_ids(request.user),
        ).values("subject_id")
        suggested_subjects = list(
            available_exam_subjects()
            .filter(pk__in=available_subject_ids)
            .exclude(pk=attempt.subject_id)
            .order_by("category__name", "name")
        )
    profile = QQuixProfile.objects.filter(user=request.user).first()
    if is_in_progress:
        previous_cumulative_points = profile.cumulative_points if profile else Decimal("0")
        new_cumulative_points = previous_cumulative_points
    else:
        new_cumulative_points = profile.cumulative_points if profile else Decimal("0")
        previous_cumulative_points = new_cumulative_points - attempt.final_score
    score_breakdown = {
        "correct_points": Decimal(attempt.correct_answers) * Decimal("3"),
        "wrong_points": -Decimal(attempt.wrong_answers),
        "timeout_points": Decimal(attempt.unanswered_questions) * Decimal("0.3"),
        "skipped_points": Decimal("0"),
        "final_score": attempt.final_score if not is_in_progress else Decimal("0"),
    }
    return render(
        request,
        "q_quix/exam_result.html",
        {
            "attempt": attempt,
            "leaderboard": leaderboard_positions(attempt),
            "is_in_progress": is_in_progress,
            "previous_cumulative_points": previous_cumulative_points,
            "new_cumulative_points": new_cumulative_points,
            "score_breakdown": score_breakdown,
            "suggested_subjects": suggested_subjects,
            "question_number": _global_question_number(
                attempt,
                attempt.current_position,
            ),
            "lifetime_stats": _lifetime_question_counts(request.user),
            **_question_counts(attempt),
        },
    )


@login_required
def question_history(request):
    history_statuses = (
        AttemptQuestion.Status.ANSWERED,
        AttemptQuestion.Status.SKIPPED,
        AttemptQuestion.Status.TIMED_OUT,
    )
    previous_question_count = (
        AttemptQuestion.objects.filter(
            attempt__user_id=OuterRef("attempt__user_id"),
            attempt__started_at__lt=OuterRef("attempt__started_at"),
            status__in=history_statuses,
        )
        .order_by()
        .values("attempt__user_id")
        .annotate(question_count=Count("question_id", distinct=True))
        .values("question_count")[:1]
    )
    latest_history = (
        AttemptQuestion.objects.filter(
            attempt__user=request.user,
            status__in=history_statuses,
        )
        .annotate(
            history_at=Coalesce(
                "answered_at",
                "question_started_at",
                "attempt__submitted_at",
                "attempt__started_at",
            ),
        )
        .filter(question_id=OuterRef("question_id"))
        .order_by(
            "-history_at",
            "-attempt__started_at",
            "-position",
            "-pk",
        )
        .values("pk")[:1]
    )
    history = (
        AttemptQuestion.objects.filter(
            attempt__user=request.user,
            status__in=history_statuses,
        )
        .annotate(
            history_at=Coalesce(
                "answered_at",
                "question_started_at",
                "attempt__submitted_at",
                "attempt__started_at",
            ),
            question_number=(
                Coalesce(Subquery(previous_question_count), 0)
                + F("position")
            ),
        )
        .filter(pk=Subquery(latest_history))
        .select_related(
            "attempt",
            "question",
            "question__subject",
            "question__subject__category",
        )
        .order_by(
            "-history_at",
            "-attempt__started_at",
            "-position",
            "-pk",
        )
    )
    categories = ExamCategory.objects.filter(
        subjects__questions__attempt_questions__attempt__user=request.user,
        subjects__questions__attempt_questions__status__in=history_statuses,
    ).distinct()
    selected_category = request.GET.get("category", "")
    if selected_category and categories.filter(slug=selected_category).exists():
        history = history.filter(
            question__subject__category__slug=selected_category
        )
    else:
        selected_category = ""

    subjects = Subject.objects.filter(
        questions__attempt_questions__attempt__user=request.user,
        questions__attempt_questions__status__in=history_statuses,
    ).select_related("category").distinct()

    selected_subject = request.GET.get("subject", "")
    selected_subject_record = None
    if selected_subject.isdecimal() and len(selected_subject) <= 19:
        selected_subject_record = subjects.filter(
            pk=int(selected_subject)
        ).first()
    if selected_subject_record and (
        not selected_category
        or selected_subject_record.category.slug == selected_category
    ):
        history = history.filter(question__subject=selected_subject_record)
        selected_subject = selected_subject_record.pk
    else:
        selected_subject = ""

    page_obj = Paginator(history, 20).get_page(request.GET.get("page"))
    question_items = list(page_obj.object_list)
    for item in question_items:
        question = item.question
        item.option_rows = [
            {
                "letter": letter,
                "text": text,
                "is_correct": letter == question.correct_option,
                "is_selected": letter == item.selected_option,
            }
            for letter, text in (
                ("A", question.option_a),
                ("B", question.option_b),
                ("C", question.option_c),
                ("D", question.option_d),
            )
            if text.strip()
        ]

    if request.GET.get("partial") == "1":
        return JsonResponse(
            {
                "html": render_to_string(
                    "q_quix/question_history_items.html",
                    {"question_items": question_items},
                    request=request,
                ),
                "has_next": page_obj.has_next(),
                "next_page": (
                    page_obj.next_page_number()
                    if page_obj.has_next()
                    else None
                ),
                "item_count": len(question_items),
                "total_count": page_obj.paginator.count,
            }
        )

    return render(
        request,
        "q_quix/question_history.html",
        {
            "page_obj": page_obj,
            "question_items": question_items,
            "categories": categories,
            "selected_category": selected_category,
            "subjects": subjects,
            "selected_subject": selected_subject,
        },
    )


def _leaderboard_page(request, *, category=None, subject=None, question=None):
    rows = leaderboard_rows(
        category_id=category.pk if category else None,
        subject_id=subject.pk if subject else None,
        question_id=question.pk if question else None,
    )
    categories = ExamCategory.objects.prefetch_related("subjects").order_by("name")
    if question:
        title = f"{category.name} · {subject.name} Question Leaderboard"
    elif subject:
        title = f"{category.name} · {subject.name} Leaderboard"
    elif category:
        title = f"{category.name} Leaderboard"
    else:
        title = "Q-Quix Overall Leaderboard"
    page_obj = Paginator(rows, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "q_quix/leaderboard.html",
        {
            "title": title,
            "page_obj": page_obj,
            "categories": categories,
            "active_category": category,
            "active_subject": subject,
            "active_question": question,
            "participants": len(rows),
        },
    )


def leaderboard(request):
    return _leaderboard_page(request)


def category_leaderboard(request, category_slug):
    category = get_object_or_404(ExamCategory, slug=category_slug)
    return _leaderboard_page(request, category=category)


def subject_leaderboard(request, category_slug, subject_slug):
    subject = get_object_or_404(
        Subject.objects.select_related("category"),
        category__slug=category_slug,
        slug=subject_slug,
    )
    return _leaderboard_page(
        request,
        category=subject.category,
        subject=subject,
    )


def question_leaderboard(request, question_id):
    question = get_object_or_404(
        Question.objects.select_related("subject", "subject__category"),
        pk=question_id,
    )
    return _leaderboard_page(
        request,
        category=question.subject.category,
        subject=question.subject,
        question=question,
    )


@login_required
def user_dashboard(request):
    profile = QQuixProfile.objects.filter(user=request.user).first()
    active_attempt = _active_attempt_for(request.user)
    rankings = user_ranking_summary(
        request.user.pk,
        current_attempt=active_attempt,
    )
    profile_form = QQuixProfileForm(
        request.POST or None,
        request.FILES or None,
        instance=profile,
    )
    if request.method == "POST":
        if profile_form.is_valid():
            saved_profile = profile_form.save(commit=False)
            saved_profile.user = request.user
            saved_profile.save()
            messages.success(
                request,
                "Your profile picture is now visible on public Q-Quix pages.",
            )
            return redirect("q_quix:dashboard")
        messages.error(request, "Please choose a valid image no larger than 5 MB.")
    return render(
        request,
        "q_quix/dashboard.html",
        {
            "rankings": rankings,
            "profile_form": profile_form,
            "profile": profile,
            "active_attempt": active_attempt,
        },
    )


def public_profile(request, user_id):
    user = get_object_or_404(
        get_user_model()._default_manager.select_related("q_quix_profile"),
        pk=user_id,
        is_active=True,
    )
    rankings = user_ranking_summary(user.pk)
    if rankings["overall"]["attempted_count"] == 0:
        raise Http404("This user has no completed Q-Quix performance yet.")
    return render(
        request,
        "q_quix/public_profile.html",
        {"profile_user": user, "rankings": rankings},
    )


@staff_member_required
def staff_dashboard(request):
    categories = (
        ExamCategory.objects.select_related("created_by")
        .annotate(
            subject_count=Count("subjects", distinct=True),
            question_count=Count("subjects__questions", distinct=True),
        )
        .order_by("name", "pk")
    )
    subjects = (
        Subject.objects.select_related("category", "created_by")
        .annotate(question_count=Count("questions", distinct=True))
        .order_by("name", "pk")
    )
    categories = Paginator(categories, 10).get_page(
        request.GET.get("category_page")
    )
    subjects = Paginator(subjects, 10).get_page(
        request.GET.get("subject_page")
    )
    return render(
        request,
        "q_quix/staff_dashboard.html",
        {
            "category_count": ExamCategory.objects.count(),
            "subject_count": Subject.objects.count(),
            "question_count": Question.objects.count(),
            "active_question_count": Question.objects.filter(
                is_active=True,
                subject__is_active=True,
                subject__category__is_active=True,
            ).count(),
            "categories": categories,
            "subjects": subjects,
            "attempt_count": ExamAttempt.objects.count(),
        },
    )


def _resource_config(resource):
    try:
        return RESOURCE_CONFIG[resource]
    except KeyError as exc:
        raise Http404("Unknown Q-Quix resource.") from exc


@staff_member_required
def resource_list(request, resource):
    config = _resource_config(resource)
    queryset = config["model"].objects.all()
    categories = ExamCategory.objects.none()
    subjects = Subject.objects.none()
    selected_category = ""
    selected_subject = ""
    if resource == "categories":
        queryset = queryset.select_related("created_by").annotate(
            subject_count=Count("subjects", distinct=True),
            question_count=Count("subjects__questions", distinct=True)
        ).order_by("name", "pk")
    elif resource == "subjects":
        queryset = queryset.select_related("category", "created_by")
    elif resource == "questions":
        queryset = queryset.select_related(
            "subject",
            "subject__category",
            "created_by",
        )
        categories = ExamCategory.objects.order_by("name")
        subjects = Subject.objects.select_related("category").order_by(
            "category__name",
            "name",
        )

        requested_category = request.GET.get("category", "").strip()
        if requested_category and categories.filter(
            slug=requested_category
        ).exists():
            selected_category = requested_category
            queryset = queryset.filter(
                subject__category__slug=selected_category
            )

        requested_subject = request.GET.get("subject", "").strip()
        if requested_subject.isdecimal() and len(requested_subject) <= 19:
            subject = subjects.filter(pk=int(requested_subject)).first()
            if subject and (
                not selected_category
                or subject.category.slug == selected_category
            ):
                selected_subject = subject.pk
                queryset = queryset.filter(subject=subject)

    search_term = request.GET.get("q", "").strip()
    if search_term:
        search_query = Q()
        for field in config["search"]:
            search_query |= Q(**{f"{field}__icontains": search_term})
        queryset = queryset.filter(search_query)

    paginator = Paginator(queryset, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "q_quix/resource_list.html",
        {
            "resource": resource,
            "resource_title": config["title"],
            "resource_singular": config["singular"],
            "page_obj": page,
            "search_term": search_term,
            "categories": categories,
            "subjects": subjects,
            "selected_category": selected_category,
            "selected_subject": selected_subject,
            "total_question_count": (
                paginator.count if resource == "questions" else None
            ),
        },
    )


@staff_member_required
def resource_create(request, resource):
    config = _resource_config(resource)
    form = config["form"](
        request.POST or None,
        request.FILES or None,
    )
    if request.method == "POST" and form.is_valid():
        instance = form.save(commit=False)
        instance.created_by = request.user
        instance.save()
        messages.success(request, f"{config['singular']} created.")
        return redirect(
            "q_quix:staff_resource_list",
            resource=resource,
        )
    return render(
        request,
        "q_quix/resource_form.html",
        {
            "form": form,
            "resource": resource,
            "resource_title": config["title"],
            "resource_singular": config["singular"],
            "is_edit": False,
        },
    )


@staff_member_required
def resource_update(request, resource, pk):
    config = _resource_config(resource)
    instance = get_object_or_404(config["model"], pk=pk)
    form = config["form"](
        request.POST or None,
        request.FILES or None,
        instance=instance,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{config['singular']} updated.")
        return redirect(
            "q_quix:staff_resource_list",
            resource=resource,
        )
    return render(
        request,
        "q_quix/resource_form.html",
        {
            "form": form,
            "resource": resource,
            "resource_title": config["title"],
            "resource_singular": config["singular"],
            "is_edit": True,
            "instance": instance,
        },
    )


@staff_member_required
def question_preview(request, pk):
    question = get_object_or_404(
        Question.objects.select_related(
            "subject",
            "subject__category",
            "created_by",
        ),
        pk=pk,
    )
    return render(
        request,
        "q_quix/question_preview.html",
        {"question": question},
    )


@staff_member_required
@require_POST
def question_toggle(request, pk):
    question = get_object_or_404(Question, pk=pk)
    question.is_active = not question.is_active
    question.save(update_fields=("is_active", "updated_at"))
    state = "published" if question.is_active else "unpublished"
    messages.success(request, f"Question {state}.")
    return redirect(
        "q_quix:staff_resource_list",
        resource="questions",
    )
