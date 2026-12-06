from django.db import migrations


DEFAULT_CATEGORIES = (
    ("Teacher Licensure Examination", "teacher-licensure"),
    ("BECE", "bece"),
    ("WASSCE", "wassce"),
    ("Current Affairs", "current-affairs"),
)


def create_default_categories(apps, schema_editor):
    category_model = apps.get_model("q_quix", "ExamCategory")
    database = schema_editor.connection.alias

    for name, slug in DEFAULT_CATEGORIES:
        category_model.objects.using(database).get_or_create(
            slug=slug,
            defaults={"name": name},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("q_quix", "0002_exampaper_subjects"),
    ]

    operations = [
        migrations.RunPython(
            create_default_categories,
            migrations.RunPython.noop,
        ),
    ]
