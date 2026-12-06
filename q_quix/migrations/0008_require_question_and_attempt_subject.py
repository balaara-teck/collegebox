import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("q_quix", "0007_remove_activesession_user_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="question",
            name="subject",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="questions",
                to="q_quix.subject",
            ),
        ),
        migrations.AlterField(
            model_name="examattempt",
            name="subject",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="attempts",
                to="q_quix.subject",
            ),
        ),
    ]
