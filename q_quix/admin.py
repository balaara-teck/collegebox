from django.contrib import admin

from .models import (
    AttemptQuestion,
    ExamAttempt,
    ExamCategory,
    QQuixProfile,
    Question,
    Subject,
)


@admin.register(ExamCategory)
class ExamCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "created_by", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "slug", "is_active", "created_by")
    list_filter = ("category", "is_active")
    search_fields = ("name", "slug", "category__name")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "subject",
        "correct_option",
        "time_limit_seconds",
        "is_active",
        "created_by",
    )
    list_filter = ("subject__category", "subject", "is_active")
    search_fields = ("text", "subject__name", "subject__category__name")


class AttemptQuestionInline(admin.TabularInline):
    model = AttemptQuestion
    extra = 0
    can_delete = False
    fields = (
        "question",
        "position",
        "time_limit_seconds",
        "question_started_at",
        "question_expires_at",
        "status",
        "selected_option",
        "is_correct",
        "answered_at",
    )
    readonly_fields = fields


@admin.register(AttemptQuestion)
class AttemptQuestionAdmin(admin.ModelAdmin):
    list_display = (
        "attempt",
        "question",
        "position",
        "status",
        "selected_option",
        "is_correct",
        "answered_at",
    )
    list_filter = (
        "status",
        "is_correct",
        "attempt__subject__category",
        "attempt__subject",
    )
    search_fields = (
        "attempt__user__username",
        "attempt__user__email",
        "question__text",
        "attempt__subject__name",
    )


@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "subject",
        "status",
        "correct_answers",
        "final_score",
        "total_questions",
        "started_at",
    )
    list_filter = ("status", "subject__category", "subject")
    search_fields = ("user__username", "subject__name")
    readonly_fields = (
        "started_at",
        "submitted_at",
        "current_position",
        "correct_answers",
        "wrong_answers",
        "unanswered_questions",
        "skipped_questions",
        "final_score",
        "score_applied",
        "accuracy_percent",
    )
    inlines = (AttemptQuestionInline,)


@admin.register(QQuixProfile)
class QQuixProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "cumulative_points", "completed_examinations", "joined_at", "updated_at")
    search_fields = ("user__username", "user__first_name", "user__last_name")
    readonly_fields = ("joined_at", "updated_at")
