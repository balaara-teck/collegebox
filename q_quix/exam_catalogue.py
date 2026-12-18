from .models import ExamCategory, Question, Subject


def available_exam_categories():
    return ExamCategory.objects.filter(
        is_active=True,
        subjects__is_active=True,
        subjects__questions__is_active=True,
    ).distinct()


def available_exam_subjects(category_id=None):
    subjects = Subject.objects.filter(
        is_active=True,
        category__is_active=True,
        questions__is_active=True,
    ).select_related("category").distinct()
    if category_id is not None:
        subjects = subjects.filter(category_id=category_id)
    return subjects


def available_exam_questions(subject=None):
    questions = Question.objects.filter(
        is_active=True,
        subject__is_active=True,
        subject__category__is_active=True,
    )
    if subject is not None:
        questions = questions.filter(subject=subject)
    return questions
