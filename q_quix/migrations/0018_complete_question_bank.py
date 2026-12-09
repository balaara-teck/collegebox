from django.db import migrations


ADDITIONAL_QUESTIONS = (
    (
        "BECE",
        "Science",
        "Which unit is used to measure electric current?",
        ("Ampere", "Joule", "Newton", "Pascal", "Watt"),
        "A",
    ),
    (
        "BECE",
        "Science",
        "Which planet is closest to the Sun?",
        ("Venus", "Earth", "Mercury", "Mars", "Jupiter"),
        "C",
    ),
    (
        "Teacher Licence Examination",
        "General Professional Knowledge",
        "A learner struggles to read a passage independently. Which response best supports progress?",
        (
            "Give a shorter text with no learning goal",
            "Model a reading strategy, practise it together, then provide guided practice",
            "Ask the learner to copy the passage repeatedly",
            "Exclude the learner from reading activities",
            "Move on without checking understanding",
        ),
        "B",
    ),
)


def complete_question_bank(apps, schema_editor):
    Category = apps.get_model("q_quix", "ExamCategory")
    Subject = apps.get_model("q_quix", "Subject")
    Question = apps.get_model("q_quix", "Question")
    database = schema_editor.connection.alias

    for category_name, subject_name, text, options, correct_option in ADDITIONAL_QUESTIONS:
        category = Category.objects.using(database).filter(
            name=category_name,
        ).first()
        if category is None and category_name == "Teacher Licence Examination":
            category = Category.objects.using(database).filter(
                name="Teacher Licensure Examination",
            ).first()
        if category is None:
            continue
        subject = Subject.objects.using(database).filter(
            category_id=category.pk,
            name=subject_name,
        ).first()
        if subject is None:
            continue
        Question.objects.using(database).get_or_create(
            subject_id=subject.pk,
            text=text,
            defaults={
                "option_a": options[0],
                "option_b": options[1],
                "option_c": options[2],
                "option_d": options[3],
                "option_e": options[4],
                "correct_option": correct_option,
                "time_limit_seconds": 30,
                "is_active": True,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("q_quix", "0017_seed_additional_questions"),
    ]

    operations = [
        migrations.RunPython(complete_question_bank, migrations.RunPython.noop),
    ]
