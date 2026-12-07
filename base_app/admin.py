from django.contrib import admin
from django.contrib.auth.models import Permission

from .models import ActionResearchModel, LessonPlanModel, PurchaseModel


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ("name", "content_type", "codename")
    list_filter = ("content_type__app_label",)
    search_fields = ("name", "codename", "content_type__model")


@admin.register(ActionResearchModel)
class ActionResearchAdmin(admin.ModelAdmin):
    list_display = (
        "topic",
        "subject",
        "researcher",
        "price",
        "is_approved",
        "date_uploaded",
    )
    list_filter = ("subject", "is_approved", "date_uploaded")
    search_fields = ("topic", "researcher", "chapter")
    date_hierarchy = "date_uploaded"


@admin.register(LessonPlanModel)
class LessonPlanAdmin(admin.ModelAdmin):
    list_display = (
        "indicator",
        "subject",
        "class_level",
        "term",
        "week",
        "price",
        "is_approved",
        "created_at",
    )
    list_filter = ("subject", "class_level", "term", "is_approved")
    search_fields = ("indicator", "strand", "sub_strand", "uploaded_by")
    date_hierarchy = "created_at"


@admin.register(PurchaseModel)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = (
        "reference",
        "user",
        "action_research",
        "lesson_plan",
        "amount",
        "status",
        "purchased_at",
        "paid_at",
    )
    list_filter = ("status", "purchased_at", "paid_at")
    search_fields = (
        "reference",
        "user__username",
        "user__email",
        "action_research__topic",
        "lesson_plan__indicator",
    )
    date_hierarchy = "purchased_at"
