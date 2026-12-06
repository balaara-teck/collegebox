import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import AttemptQuestion, ExamAttempt


QUESTIONS_PER_EXAM = 10
EXAM_DURATION_MINUTES = 30


class InsufficientQuestions(Exception):
    def __init__(self, available, required=QUESTIONS_PER_EXAM):
        self.available = available
        self.required = required
        super().__init__(
            f"Only {available} active questions are available; "
            f"{required} are required."
        )


class ExistingActiveAttempt(Exception):
    def __init__(self, attempt):
        self.attempt = attempt
        super().__init__("The user already has an active examination.")


def create_attempt(user, subject):
    question_ids = list(
        subject.questions.filter(is_active=True).values_list("pk", flat=True)
    )
    if len(question_ids) < QUESTIONS_PER_EXAM:
        raise InsufficientQuestions(len(question_ids))

    selected_ids = random.SystemRandom().sample(
        question_ids,
        QUESTIONS_PER_EXAM,
    )
    now = timezone.now()

    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        active_attempts = list(
            ExamAttempt.objects.select_for_update()
            .filter(user=user, status=ExamAttempt.Status.IN_PROGRESS)
            .order_by("-started_at")
        )
        for active_attempt in active_attempts:
            if active_attempt.expires_at > now:
                raise ExistingActiveAttempt(active_attempt)
            finalize_attempt(active_attempt, timed_out=True)

        attempt = ExamAttempt.objects.create(
            user=user,
            subject=subject,
            expires_at=now + timedelta(minutes=EXAM_DURATION_MINUTES),
            total_questions=QUESTIONS_PER_EXAM,
        )
        AttemptQuestion.objects.bulk_create(
            [
                AttemptQuestion(
                    attempt=attempt,
                    question_id=question_id,
                    position=position,
                )
                for position, question_id in enumerate(selected_ids, start=1)
            ]
        )
    return attempt


def finalize_attempt(attempt, timed_out=False):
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
        )
        correct = 0
        wrong = 0
        unanswered = 0
        for answer in attempt_questions:
            if not answer.selected_option:
                answer.is_correct = None
                unanswered += 1
            else:
                answer.is_correct = (
                    answer.selected_option == answer.question.correct_option
                )
                if answer.is_correct:
                    correct += 1
                else:
                    wrong += 1
            answer.save(update_fields=("is_correct",))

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
        locked_attempt.submitted_at = timezone.now()
        locked_attempt.status = (
            ExamAttempt.Status.TIMED_OUT
            if timed_out
            else ExamAttempt.Status.SUBMITTED
        )
        locked_attempt.save(
            update_fields=(
                "correct_answers",
                "wrong_answers",
                "unanswered_questions",
                "accuracy_percent",
                "submitted_at",
                "status",
            )
        )
    return locked_attempt
