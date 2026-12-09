from decimal import Decimal

from django.db import migrations, models
import django.db.models


def populate_legacy_scores(apps, schema_editor):
    ExamAttempt = apps.get_model("q_quix", "ExamAttempt")
    AttemptQuestion = apps.get_model("q_quix", "AttemptQuestion")
    QQuixProfile = apps.get_model("q_quix", "QQuixProfile")

    for attempt in ExamAttempt.objects.filter(status__in=("submitted", "timed_out")).iterator():
        answers = AttemptQuestion.objects.filter(attempt_id=attempt.pk)
        correct = answers.filter(status="answered", is_correct=True).count()
        wrong = answers.filter(status="answered", is_correct=False).count()
        unanswered = answers.filter(status="timed_out").count()
        skipped = answers.filter(status="skipped").count()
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
        attempts = ExamAttempt.objects.filter(
            user_id=profile.user_id,
            status__in=("submitted", "timed_out"),
            score_applied=True,
        )
        totals = attempts.aggregate(
            points=django.db.models.Sum("final_score"),
            correct=django.db.models.Sum("correct_answers"),
            wrong=django.db.models.Sum("wrong_answers"),
            unanswered=django.db.models.Sum("unanswered_questions"),
            skipped=django.db.models.Sum("skipped_questions"),
            completed=django.db.models.Count("pk"),
        )
        profile.cumulative_points = totals["points"] or Decimal("0")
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

    for user_id in ExamAttempt.objects.values_list("user_id", flat=True).distinct():
        profile, _ = QQuixProfile.objects.get_or_create(user_id=user_id)
        attempts = ExamAttempt.objects.filter(
            user_id=user_id,
            status__in=("submitted", "timed_out"),
            score_applied=True,
        )
        totals = attempts.aggregate(
            points=django.db.models.Sum("final_score"),
            correct=django.db.models.Sum("correct_answers"),
            wrong=django.db.models.Sum("wrong_answers"),
            unanswered=django.db.models.Sum("unanswered_questions"),
            skipped=django.db.models.Sum("skipped_questions"),
            completed=django.db.models.Count("pk"),
        )
        profile.cumulative_points = totals["points"] or Decimal("0")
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
        ("q_quix", "0014_attemptquestion_left_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="examattempt",
            name="final_score",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=8),
        ),
        migrations.AddField(
            model_name="examattempt",
            name="skipped_questions",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="examattempt",
            name="score_applied",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="qquixprofile",
            name="completed_examinations",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="qquixprofile",
            name="cumulative_correct_answers",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="qquixprofile",
            name="cumulative_points",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=12),
        ),
        migrations.AddField(
            model_name="qquixprofile",
            name="cumulative_skipped_questions",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="qquixprofile",
            name="cumulative_unanswered_questions",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="qquixprofile",
            name="cumulative_wrong_answers",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.RunPython(populate_legacy_scores, migrations.RunPython.noop),
    ]
