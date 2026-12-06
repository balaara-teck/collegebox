import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from .models import AttemptQuestion, ExamAttempt


class NoQuestionsAvailable(Exception):
    pass


class ExistingActiveAttempt(Exception):
    def __init__(self, attempt):
        self.attempt = attempt
        super().__init__("The user already has an active examination.")


def resolved_question_ids(user):
    return AttemptQuestion.objects.filter(
        attempt__user=user,
        status__in=(
            AttemptQuestion.Status.ANSWERED,
            AttemptQuestion.Status.SKIPPED,
            AttemptQuestion.Status.TIMED_OUT,
        ),
    ).values_list("question_id", flat=True)


def create_attempt(user, subject):
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        active_attempt = (
            ExamAttempt.objects.select_for_update()
            .filter(user=user, status=ExamAttempt.Status.IN_PROGRESS)
            .order_by("-started_at")
            .first()
        )
        if active_attempt:
            raise ExistingActiveAttempt(active_attempt)

        questions = list(
            subject.questions.filter(is_active=True)
            .exclude(pk__in=resolved_question_ids(user))
            .values_list("pk", "time_limit_seconds")
        )
        if not questions:
            raise NoQuestionsAvailable
        random.SystemRandom().shuffle(questions)
        now = timezone.now()

        attempt = ExamAttempt.objects.create(
            user=user,
            subject=subject,
            total_questions=len(questions),
            current_position=1,
        )
        attempt_questions = [
            AttemptQuestion(
                attempt=attempt,
                question_id=question_id,
                position=position,
                time_limit_seconds=time_limit,
            )
            for position, (question_id, time_limit) in enumerate(
                questions,
                start=1,
            )
        ]
        attempt_questions[0].question_started_at = now
        attempt_questions[0].question_expires_at = now + timedelta(
            seconds=attempt_questions[0].time_limit_seconds
        )
        AttemptQuestion.objects.bulk_create(attempt_questions)
    return attempt


def switch_attempt_subject(attempt, subject):
    with transaction.atomic():
        locked_attempt = ExamAttempt.objects.select_for_update().get(
            pk=attempt.pk,
            user=attempt.user,
            status=ExamAttempt.Status.IN_PROGRESS,
        )
        current = AttemptQuestion.objects.select_for_update().get(
            attempt=locked_attempt,
            position=locked_attempt.current_position,
        )
        used_question_ids = AttemptQuestion.objects.filter(
            attempt=locked_attempt,
        ).values_list("question_id", flat=True)
        questions = list(
            subject.questions.filter(is_active=True)
            .exclude(pk__in=used_question_ids)
            .exclude(
                pk__in=resolved_question_ids(locked_attempt.user_id)
            )
            .values_list("pk", "time_limit_seconds")
        )
        if not questions:
            raise NoQuestionsAvailable
        random.SystemRandom().shuffle(questions)

        if current.status == AttemptQuestion.Status.PENDING:
            current.status = AttemptQuestion.Status.SKIPPED
            current.selected_option = ""
            current.is_correct = None
            current.answered_at = None
            current.save(
                update_fields=(
                    "status",
                    "selected_option",
                    "is_correct",
                    "answered_at",
                )
            )
        elif current.status != AttemptQuestion.Status.TIMED_OUT:
            raise ValueError("The current question cannot be switched.")

        AttemptQuestion.objects.filter(
            attempt=locked_attempt,
            position__gt=current.position,
        ).delete()

        now = timezone.now()
        next_position = current.position + 1
        attempt_questions = [
            AttemptQuestion(
                attempt=locked_attempt,
                question_id=question_id,
                position=position,
                time_limit_seconds=time_limit,
            )
            for position, (question_id, time_limit) in enumerate(
                questions,
                start=next_position,
            )
        ]
        attempt_questions[0].question_started_at = now
        attempt_questions[0].question_expires_at = now + timedelta(
            seconds=attempt_questions[0].time_limit_seconds
        )
        AttemptQuestion.objects.bulk_create(attempt_questions)

        locked_attempt.subject = subject
        locked_attempt.current_position = next_position
        locked_attempt.total_questions = current.position + len(questions)
        locked_attempt.save(
            update_fields=("subject", "current_position", "total_questions")
        )
    return locked_attempt


def start_question_timer(attempt_question, now=None):
    if attempt_question.question_expires_at:
        return attempt_question.question_expires_at
    now = now or timezone.now()
    attempt_question.question_started_at = now
    attempt_question.question_expires_at = now + timedelta(
        seconds=attempt_question.time_limit_seconds
    )
    attempt_question.save(
        update_fields=("question_started_at", "question_expires_at")
    )
    return attempt_question.question_expires_at


def mark_question_timed_out(attempt_question, now=None):
    now = now or timezone.now()
    if (
        attempt_question.status != AttemptQuestion.Status.PENDING
        or not attempt_question.question_expires_at
        or attempt_question.question_expires_at > now
    ):
        return False

    attempt_question.selected_option = ""
    attempt_question.is_correct = None
    attempt_question.answered_at = None
    attempt_question.status = AttemptQuestion.Status.TIMED_OUT
    attempt_question.save(
        update_fields=(
            "selected_option",
            "is_correct",
            "answered_at",
            "status",
        )
    )
    return True


def finalize_attempt(attempt):
    with transaction.atomic():
        locked_attempt = ExamAttempt.objects.select_for_update().get(
            pk=attempt.pk
        )
        if locked_attempt.status != ExamAttempt.Status.IN_PROGRESS:
            return locked_attempt

        attempt_questions = list(
            AttemptQuestion.objects.select_for_update()
            .select_related("question")
            .filter(attempt=locked_attempt)
            .order_by("position")
        )
        correct = 0
        wrong = 0
        unanswered = 0
        for answer in attempt_questions:
            if answer.status == AttemptQuestion.Status.PENDING:
                answer.status = AttemptQuestion.Status.SKIPPED
                answer.selected_option = ""
                answer.is_correct = None
                answer.save(
                    update_fields=("status", "selected_option", "is_correct")
                )
            if answer.status == AttemptQuestion.Status.ANSWERED:
                answer.is_correct = (
                    answer.selected_option == answer.question.correct_option
                )
                if answer.is_correct:
                    correct += 1
                else:
                    wrong += 1
                answer.save(update_fields=("is_correct",))
            else:
                unanswered += 1

        locked_attempt.total_questions = len(attempt_questions)
        locked_attempt.correct_answers = correct
        locked_attempt.wrong_answers = wrong
        locked_attempt.unanswered_questions = unanswered
        locked_attempt.accuracy_percent = (
            (
                Decimal(correct)
                * Decimal("100")
                / Decimal(locked_attempt.total_questions)
            ).quantize(Decimal("0.01"))
            if locked_attempt.total_questions
            else Decimal("0.00")
        )
        locked_attempt.current_position = len(attempt_questions) + 1
        locked_attempt.submitted_at = timezone.now()
        locked_attempt.status = ExamAttempt.Status.SUBMITTED
        locked_attempt.save(
            update_fields=(
                "total_questions",
                "correct_answers",
                "wrong_answers",
                "unanswered_questions",
                "accuracy_percent",
                "current_position",
                "submitted_at",
                "status",
            )
        )
    return locked_attempt


def _leaderboard_position(queryset, user_id):
    results = list(
        queryset.order_by()
        .values("attempt__user_id")
        .annotate(
            correct=Count(
                "pk",
                filter=Q(
                    status=AttemptQuestion.Status.ANSWERED,
                    is_correct=True,
                ),
            ),
            total=Count("pk"),
        )
    )
    for result in results:
        result["accuracy"] = (
            (
                Decimal(result["correct"])
                * Decimal("100")
                / Decimal(result["total"])
            ).quantize(Decimal("0.01"))
            if result["total"]
            else Decimal("0.00")
        )
    results.sort(
        key=lambda result: (
            -result["accuracy"],
            -result["correct"],
            result["attempt__user_id"],
        )
    )

    rank = 0
    previous_score = None
    current_result = None
    for index, result in enumerate(results, start=1):
        score = (result["accuracy"], result["correct"])
        if score != previous_score:
            rank = index
            previous_score = score
        result["rank"] = rank
        if result["attempt__user_id"] == user_id:
            current_result = result

    if not current_result:
        return {"rank": None, "participants": len(results)}
    return {
        "rank": current_result["rank"],
        "participants": len(results),
        "accuracy": current_result["accuracy"],
    }


def _ordinal(number):
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def leaderboard_positions(attempt):
    completed_answers = AttemptQuestion.objects.filter(
        attempt__status__in=(
            ExamAttempt.Status.SUBMITTED,
            ExamAttempt.Status.TIMED_OUT,
        )
    )
    scopes = {
        "subject": completed_answers.filter(
            question__subject_id=attempt.subject_id
        ),
        "category": completed_answers.filter(
            question__subject__category_id=attempt.subject.category_id
        ),
        "overall": completed_answers,
    }
    positions = {}
    for scope, queryset in scopes.items():
        position = _leaderboard_position(queryset, attempt.user_id)
        position["label"] = (
            _ordinal(position["rank"])
            if position["rank"] is not None
            else "Unranked"
        )
        positions[scope] = position
    return positions
