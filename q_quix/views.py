from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .exam_engine import (
    ExistingActiveAttempt,
    InsufficientQuestions,
    create_attempt,
    finalize_attempt,
)
from .forms import (
    ExamCategoryForm,
    ExamSelectionForm,
    QuestionForm,
    SubjectForm,
)
from .models import (
    AttemptQuestion,
    ExamAttempt,
    ExamCategory,
    Question,
    Subject,
)


RESOURCE_CONFIG = {
    "categories": {
        "model": ExamCategory,
        "form": ExamCategoryForm,
        "title": "Categories",
        "singular": "Category",
        "search": ("name", "description"),
    },
    "subjects": {
        "model": Subject,
        "form": SubjectForm,
        "title": "Subjects",
        "singular": "Subject",
        "search": ("name", "slug", "category__name"),
    },
    "questions": {
        "model": Question,
        "form": QuestionForm,
        "title": "Questions",
        "singular": "Question",
        "search": ("text", "subject__name", "subject__category__name"),
    },
}


def _home_context(form=None, user=None):
    categories = ExamCategory.objects.filter(is_active=True)
    subjects = Subject.objects.filter(
        is_active=True,
        category__is_active=True,
    )
    active_attempt = None
    if user and user.is_authenticated:
        active_attempt = (
            ExamAttempt.objects.filter(
                user=user,
                status=ExamAttempt.Status.IN_PROGRESS,
                expires_at__gt=timezone.now(),
            )
            .select_related("subject", "subject__category")
            .order_by("-started_at")
            .first()
        )
    return {
        "selection_form": form or ExamSelectionForm(),
        "categories": categories,
        "subjects": subjects,
        "selection_data": {
            "categories": list(categories.values("id")),
            "subjects": list(subjects.values("id", "category_id")),
        },
        "active_attempt": active_attempt,
    }


def home(request):
    return render(
        request,
        "q_quix/home.html",
        _home_context(user=request.user),
    )


@login_required
@require_POST
def start_exam(request):
    form = ExamSelectionForm(request.POST)
    if not form.is_valid():
        return render(
            request,
            "q_quix/home.html",
            _home_context(form=form, user=request.user),
            status=400,
        )

    try:
        attempt = create_attempt(
            request.user,
            form.cleaned_data["subject"],
        )
    except ExistingActiveAttempt as exc:
        return redirect("q_quix:exam_take", attempt_id=exc.attempt.pk)
    except InsufficientQuestions as exc:
        messages.error(
            request,
            f"This subject has {exc.available} active question(s). "
            f"At least {exc.required} are needed to start an exam.",
        )
        return render(
            request,
            "q_quix/home.html",
            _home_context(form=form, user=request.user),
            status=400,
        )
    return redirect("q_quix:exam_take", attempt_id=attempt.pk)


@login_required
def exam_take(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("subject", "subject__category"),
        pk=attempt_id,
        user=request.user,
    )
    if attempt.status != ExamAttempt.Status.IN_PROGRESS:
        return redirect("q_quix:exam_result", attempt_id=attempt.pk)
    if attempt.expires_at <= timezone.now():
        attempt = finalize_attempt(attempt, timed_out=True)
        return redirect("q_quix:exam_result", attempt_id=attempt.pk)

    attempt_questions = list(
        AttemptQuestion.objects.filter(attempt=attempt)
        .select_related("question")
        .order_by("position")
    )
    if not attempt_questions:
        raise Http404("This examination has no questions.")

    try:
        position = int(request.GET.get("q", "1"))
    except (TypeError, ValueError):
        position = 1
    position = min(max(position, 1), len(attempt_questions))
    current = attempt_questions[position - 1]

    if request.method == "POST":
        selected_option = request.POST.get("selected_option", "")
        valid_options = {
            option
            for option, value in (
                ("A", current.question.option_a),
                ("B", current.question.option_b),
                ("C", current.question.option_c),
                ("D", current.question.option_d),
                ("E", current.question.option_e),
            )
            if value.strip()
        }
        if selected_option and selected_option not in valid_options:
            messages.error(request, "Select a valid answer option.")
            return redirect(
                "q_quix:exam_take",
                attempt_id=attempt.pk,
            )

        with transaction.atomic():
            locked_attempt = ExamAttempt.objects.select_for_update().get(
                pk=attempt.pk,
                user=request.user,
            )
            if locked_attempt.status != ExamAttempt.Status.IN_PROGRESS:
                return redirect(
                    "q_quix:exam_result",
                    attempt_id=locked_attempt.pk,
                )
            answer = AttemptQuestion.objects.select_for_update().get(
                pk=current.pk,
                attempt=locked_attempt,
            )
            answer.selected_option = selected_option
            answer.answered_at = timezone.now() if selected_option else None
            answer.save(update_fields=("selected_option", "answered_at"))

        action = request.POST.get("action", "next")
        if action == "submit":
            finalize_attempt(attempt)
            return redirect("q_quix:exam_result", attempt_id=attempt.pk)
        if action == "previous":
            position = max(1, position - 1)
        elif action == "clear":
            return redirect(f"{request.path}?q={position}")
        elif position < len(attempt_questions):
            position += 1
        return redirect(f"{request.path}?q={position}")

    time_remaining = max(
        0,
        int((attempt.expires_at - timezone.now()).total_seconds()),
    )
    answers = {
        answer.position: answer.selected_option
        for answer in attempt_questions
        if answer.selected_option
    }
    return render(
        request,
        "q_quix/exam_take.html",
        {
            "attempt": attempt,
            "attempt_questions": attempt_questions,
            "current": current,
            "position": position,
            "answers": answers,
            "answered_count": len(answers),
            "remaining_count": len(attempt_questions) - len(answers),
            "time_remaining": time_remaining,
            "question": current.question,
            "options": [
                (option, value)
                for option, value in (
                    ("A", current.question.option_a),
                    ("B", current.question.option_b),
                    ("C", current.question.option_c),
                    ("D", current.question.option_d),
                    ("E", current.question.option_e),
                )
                if value.strip()
            ],
        },
    )


@login_required
def exam_result(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("subject", "subject__category"),
        pk=attempt_id,
        user=request.user,
    )
    if attempt.status == ExamAttempt.Status.IN_PROGRESS:
        if attempt.expires_at <= timezone.now():
            attempt = finalize_attempt(attempt, timed_out=True)
        else:
            return redirect("q_quix:exam_take", attempt_id=attempt.pk)
    attempt_questions = (
        AttemptQuestion.objects.filter(attempt=attempt)
        .select_related("question")
        .order_by("position")
    )
    return render(
        request,
        "q_quix/exam_result.html",
        {
            "attempt": attempt,
            "attempt_questions": attempt_questions,
        },
    )


@staff_member_required
def staff_dashboard(request):
    categories = (
        ExamCategory.objects.select_related("created_by")
        .annotate(
            subject_count=Count("subjects", distinct=True),
            question_count=Count("subjects__questions", distinct=True),
        )
    )
    subjects = (
        Subject.objects.select_related("category", "created_by")
        .annotate(question_count=Count("questions", distinct=True))
    )
    return render(
        request,
        "q_quix/staff_dashboard.html",
        {
            "category_count": ExamCategory.objects.count(),
            "subject_count": Subject.objects.count(),
            "question_count": Question.objects.count(),
            "active_question_count": Question.objects.filter(
                is_active=True,
                subject__is_active=True,
                subject__category__is_active=True,
            ).count(),
            "categories": categories,
            "subjects": subjects,
            "attempt_count": ExamAttempt.objects.count(),
        },
    )


def _resource_config(resource):
    try:
        return RESOURCE_CONFIG[resource]
    except KeyError as exc:
        raise Http404("Unknown Q-Quix resource.") from exc


@staff_member_required
def resource_list(request, resource):
    config = _resource_config(resource)
    queryset = config["model"].objects.all()
    if resource == "categories":
        queryset = queryset.select_related("created_by")
    elif resource == "subjects":
        queryset = queryset.select_related("category", "created_by")
    elif resource == "questions":
        queryset = queryset.select_related(
            "subject",
            "subject__category",
            "created_by",
        )

    search_term = request.GET.get("q", "").strip()
    if search_term:
        search_query = Q()
        for field in config["search"]:
            search_query |= Q(**{f"{field}__icontains": search_term})
        queryset = queryset.filter(search_query)

    page = Paginator(queryset, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "q_quix/resource_list.html",
        {
            "resource": resource,
            "resource_title": config["title"],
            "resource_singular": config["singular"],
            "page_obj": page,
            "search_term": search_term,
        },
    )


@staff_member_required
def resource_create(request, resource):
    config = _resource_config(resource)
    form = config["form"](
        request.POST or None,
        request.FILES or None,
    )
    if request.method == "POST" and form.is_valid():
        instance = form.save(commit=False)
        instance.created_by = request.user
        instance.save()
        messages.success(request, f"{config['singular']} created.")
        return redirect(
            "q_quix:staff_resource_list",
            resource=resource,
        )
    return render(
        request,
        "q_quix/resource_form.html",
        {
            "form": form,
            "resource": resource,
            "resource_title": config["title"],
            "resource_singular": config["singular"],
            "is_edit": False,
        },
    )


@staff_member_required
def resource_update(request, resource, pk):
    config = _resource_config(resource)
    instance = get_object_or_404(config["model"], pk=pk)
    form = config["form"](
        request.POST or None,
        request.FILES or None,
        instance=instance,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{config['singular']} updated.")
        return redirect(
            "q_quix:staff_resource_list",
            resource=resource,
        )
    return render(
        request,
        "q_quix/resource_form.html",
        {
            "form": form,
            "resource": resource,
            "resource_title": config["title"],
            "resource_singular": config["singular"],
            "is_edit": True,
            "instance": instance,
        },
    )


@staff_member_required
def question_preview(request, pk):
    question = get_object_or_404(
        Question.objects.select_related(
            "subject",
            "subject__category",
            "created_by",
        ),
        pk=pk,
    )
    return render(
        request,
        "q_quix/question_preview.html",
        {"question": question},
    )


@staff_member_required
@require_POST
def question_toggle(request, pk):
    question = get_object_or_404(Question, pk=pk)
    question.is_active = not question.is_active
    question.save(update_fields=("is_active", "updated_at"))
    state = "published" if question.is_active else "unpublished"
    messages.success(request, f"Question {state}.")
    return redirect(
        "q_quix:staff_resource_list",
        resource="questions",
    )
