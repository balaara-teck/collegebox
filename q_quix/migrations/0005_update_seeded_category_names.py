from django.db import migrations


CATEGORY_NAMES = {
    "teacher-licensure": (
        "Teacher Licensure Examination",
        "Teacher Licensure Examination (GTLE)",
    ),
    "bece": (
        "BECE",
        "Basic Education Certificate Examination (BECE)",
    ),
    "wassce": (
        "WASSCE",
        "West African Senior School Certificate Examination (WASSCE)",
    ),
}


def update_seeded_names(apps, schema_editor):
    category_model = apps.get_model("q_quix", "ExamCategory")
    manager = category_model.objects.using(schema_editor.connection.alias)
    for slug, (old_name, new_name) in CATEGORY_NAMES.items():
        manager.filter(slug=slug, name=old_name).update(name=new_name)


def restore_seeded_names(apps, schema_editor):
    category_model = apps.get_model("q_quix", "ExamCategory")
    manager = category_model.objects.using(schema_editor.connection.alias)
    for slug, (old_name, new_name) in CATEGORY_NAMES.items():
        manager.filter(slug=slug, name=new_name).update(name=old_name)


class Migration(migrations.Migration):
    dependencies = [
        ("q_quix", "0004_question_exam_year_papercomponent_and_more"),
    ]

    operations = [
        migrations.RunPython(update_seeded_names, restore_seeded_names),
    ]
