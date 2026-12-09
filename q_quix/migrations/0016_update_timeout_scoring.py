from decimal import Decimal

from django.db import migrations
from django.db.models import Count, Sum
from django.db.models import Q


def update_timeout_scores(apps, schema_editor):
    ExamAttempt = apps.get_model("q_quix", "ExamAttempt")
    AttemptQuestion = apps.get_model("q_quix", "AttemptQuestion")
    QQuixProfile = apps.get_model("q_quix", "QQuixProfile")

    for attempt in ExamAttempt.objects.filter(
        status__in=("submitted", "timed_out"),
    ).iterator():
        counts = AttemptQuestion.objects.filter(
            attempt_id=attempt.pk,
        ).aggregate(
            correct=Count(
                "pk",
                filter=Q(status="answered", is_correct=True),
            ),
            wrong=Count(
                "pk",
                filter=Q(status="answered", is_correct=False),
            ),
            unanswered=Count("pk", filter=Q(status="timed_out")),
            skipped=Count("pk", filter=Q(status="skipped")),
        )
        correct = counts["correct"] or 0
        wrong = counts["wrong"] or 0
        unanswered = counts["unanswered"] or 0
        skipped = counts["skipped"] or 0
        score = (
            Decimal(correct) * Decimal("3")
            - Decimal(wrong)
            + Decimal(unanswered) * Decimal("0.3")
        ).quantize(Decimal("0.01"))
        ExamAttempt.objects.filter(pk=attempt.pk).update(
            correct_answers=correct,
            wrong_answers=wrong,
            unanswered_questions=unanswered,
            skipped_questions=skipped,
            final_score=score,
            score_applied=True,
        )

    for profile in QQuixProfile.objects.all().iterator():
        totals = ExamAttempt.objects.filter(
            user_id=profile.user_id,
            status__in=("submitted", "timed_out"),
            score_applied=True,
        ).aggregate(
            points=Sum("final_score"),
            correct=Sum("correct_answers"),
            wrong=Sum("wrong_answers"),
            unanswered=Sum("unanswered_questions"),
            skipped=Sum("skipped_questions"),
            completed=Count("pk"),
        )
        profile.cumulative_points = totals["points"] or Decimal("0.00")
        profile.cumulative_correct_answers = totals["correct"] or 0
        profile.cumulative_wrong_answers = totals["wrong"] or 0
        profile.cumulative_unanswered_questions = totals["unanswered"] or 0
        profile.cumulative_skipped_questions = totals["skipped"] or 0
        profile.completed_examinations = totals["completed"] or 0
        profile.save(
            update_fields=(
                "cumulative_points",
                "cumulative_correct_answers",
                "cumulative_wrong_answers",
                "cumulative_unanswered_questions",
                "cumulative_skipped_questions",
                "completed_examinations",
            )
        )


class Migration(migrations.Migration):
    dependencies = [
        ("q_quix", "0015_point_based_ranking_fields"),
    ]

    operations = [
        migrations.RunPython(update_timeout_scores, migrations.RunPython.noop),
    ]
