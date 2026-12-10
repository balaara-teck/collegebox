from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("q_quix", "0019_shared_unique_catalogue_names"),
    ]

    operations = [
        migrations.AddField(
            model_name="attemptquestion",
            name="question_paused_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
