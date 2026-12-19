"""Business operations for creating, advancing, and finalizing exam attempts."""

import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .exam_catalogue import available_exam_questions
from .models import AttemptQuestion, ExamAttempt
from .rankings import (
    calculate_attempt_score,
    leaderboard_positions as _leaderboard_positions,
)
from .models import QQuixProfile


_OPTION_LETTERS = ("A", "B", "C", "D")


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


def _option_texts(question):
    return {
        letter: text
        for letter, text in (
            ("A", question.option_a),
            ("B", question.option_b),
            ("C", question.option_c),
            ("D", question.option_d),
        )
        if text.strip()
    }


def _shuffled_option_order(question):
    option_letters = list(_option_texts(question))
    random.SystemRandom().shuffle(option_letters)
    return "".join(option_letters)


def display_option_rows(attempt_question):
    option_texts = _option_texts(attempt_question.question)
    order = attempt_question.option_order
    if (
        len(order) != len(option_texts)
        or len(set(order)) != len(order)
        or set(order) != set(option_texts)
    ):
        order = "".join(option_texts)

    return [
        {
            "letter": _OPTION_LETTERS[position],
            "key": original_letter,
            "text": option_texts[original_letter],
        }
        for position, original_letter in enumerate(order)
    ]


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
            available_exam_questions(subject)
            .exclude(pk__in=resolved_question_ids(user))
            .only(
                "pk",
                "time_limit_seconds",
                "option_a",
                "option_b",
                "option_c",
                "option_d",
            )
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
                question=question,
                position=position,
                option_order=_shuffled_option_order(question),
                time_limit_seconds=question.time_limit_seconds,
            )
            for position, question in enumerate(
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
        if current.status == AttemptQuestion.Status.PENDING:
            next_position = current.position
            old_questions_from = current.position
        elif current.status in (
            AttemptQuestion.Status.ANSWERED,
            AttemptQuestion.Status.SKIPPED,
            AttemptQuestion.Status.TIMED_OUT,
        ):
            next_position = current.position + 1
            old_questions_from = next_position
        else:
            raise ValueError("The current question cannot be switched.")

        used_question_ids = AttemptQuestion.objects.filter(
            attempt=locked_attempt,
            position__lt=next_position,
        ).values_list("question_id", flat=True)
        questions = list(
            available_exam_questions(subject)
            .exclude(
                pk__in=resolved_question_ids(locked_attempt.user_id)
            )
            .exclude(pk__in=used_question_ids)
            .only(
                "pk",
                "time_limit_seconds",
                "option_a",
                "option_b",
                "option_c",
                "option_d",
            )
        )
        if not questions:
            raise NoQuestionsAvailable
        random.SystemRandom().shuffle(questions)

        AttemptQuestion.objects.filter(
            attempt=locked_attempt,
            position__gte=old_questions_from,
        ).delete()

        now = timezone.now()
        attempt_questions = [
            AttemptQuestion(
                attempt=locked_attempt,
                question=question,
                position=position,
                option_order=_shuffled_option_order(question),
                time_limit_seconds=question.time_limit_seconds,
            )
            for position, question in enumerate(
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
        locked_attempt.total_questions = next_position + len(questions) - 1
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
    attempt_question.left_at = now
    attempt_question.status = AttemptQuestion.Status.TIMED_OUT
    attempt_question.save(
        update_fields=(
            "selected_option",
            "is_correct",
            "answered_at",
            "left_at",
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

        profile, _ = QQuixProfile.objects.select_for_update().get_or_create(
            user_id=locked_attempt.user_id
        )
        attempt_questions = list(
            AttemptQuestion.objects.select_for_update()
            .select_related("question")
            .filter(attempt=locked_attempt)
            .order_by("position")
        )
        correct = 0
        wrong = 0
        unanswered = 0
        skipped = 0
        for answer in attempt_questions:
            if answer.status == AttemptQuestion.Status.PENDING:
                answer.status = AttemptQuestion.Status.TIMED_OUT
                answer.selected_option = ""
                answer.is_correct = None
                answer.left_at = answer.question_paused_at or timezone.now()
                answer.save(
                    update_fields=(
                        "status",
                        "selected_option",
                        "is_correct",
                        "left_at",
                    )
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
            elif answer.status == AttemptQuestion.Status.TIMED_OUT:
                unanswered += 1
            elif answer.status == AttemptQuestion.Status.SKIPPED:
                skipped += 1

        final_score = calculate_attempt_score(
            correct,
            wrong,
            unanswered,
            skipped,
        )
        previous_cumulative_points = profile.cumulative_points
        new_cumulative_points = previous_cumulative_points + final_score

        locked_attempt.total_questions = len(attempt_questions)
        locked_attempt.correct_answers = correct
        locked_attempt.wrong_answers = wrong
        locked_attempt.unanswered_questions = unanswered
        locked_attempt.skipped_questions = skipped
        locked_attempt.final_score = final_score
        locked_attempt.score_applied = True
        attempted = correct + wrong
        locked_attempt.accuracy_percent = (
            (
                Decimal(correct)
                * Decimal("100")
                / Decimal(attempted)
            ).quantize(Decimal("0.01"))
            if attempted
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
                "skipped_questions",
                "final_score",
                "score_applied",
                "accuracy_percent",
                "current_position",
                "submitted_at",
                "status",
            )
        )
        profile.cumulative_points = new_cumulative_points
        profile.cumulative_correct_answers += correct
        profile.cumulative_wrong_answers += wrong
        profile.cumulative_unanswered_questions += unanswered
        profile.cumulative_skipped_questions += skipped
        profile.completed_examinations += 1
        profile.save(
            update_fields=(
                "cumulative_points",
                "cumulative_correct_answers",
                "cumulative_wrong_answers",
                "cumulative_unanswered_questions",
                "cumulative_skipped_questions",
                "completed_examinations",
                "updated_at",
            )
        )
    return locked_attempt


def leaderboard_positions(attempt):
    return _leaderboard_positions(
        attempt.user_id,
        attempt.subject.category_id,
        attempt.subject_id,
        current_attempt=(
            attempt
            if attempt.status == ExamAttempt.Status.IN_PROGRESS
            else None
        ),
    )
