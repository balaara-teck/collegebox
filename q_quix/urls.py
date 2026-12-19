from django.urls import path

from . import views


app_name = "q_quix"

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.user_dashboard, name="dashboard"),
    path("question-history/", views.question_history, name="question_history"),
    path(
        "subscription/",
        views.subscription_plans,
        name="subscription_plans",
    ),
    path(
        "subscription/start/",
        views.start_subscription,
        name="subscription_start",
    ),
    path(
        "subscription/callback/",
        views.subscription_callback,
        name="subscription_callback",
    ),
    path("leaderboards/", views.leaderboard, name="leaderboard"),
    path(
        "leaderboards/category/<slug:category_slug>/",
        views.category_leaderboard,
        name="category_leaderboard",
    ),
    path(
        "leaderboards/category/<slug:category_slug>/subject/<slug:subject_slug>/",
        views.subject_leaderboard,
        name="subject_leaderboard",
    ),
    path(
        "leaderboards/question/<int:question_id>/",
        views.question_leaderboard,
        name="question_leaderboard",
    ),
    path("users/<int:user_id>/", views.public_profile, name="public_profile"),
    path("exam/", views.exam_selection, name="exam_selection"),
    path("exam/start/", views.start_exam, name="exam_start"),
    path(
        "exam/<uuid:attempt_id>/",
        views.exam_take,
        name="exam_take",
    ),
    path(
        "exam/<uuid:attempt_id>/result/",
        views.exam_result,
        name="exam_result",
    ),
    path("staff/", views.staff_dashboard, name="staff_dashboard"),
    path(
        "staff/manage/<slug:resource>/",
        views.resource_list,
        name="staff_resource_list",
    ),
    path(
        "staff/manage/<slug:resource>/new/",
        views.resource_create,
        name="staff_resource_create",
    ),
    path(
        "staff/manage/<slug:resource>/<int:pk>/edit/",
        views.resource_update,
        name="staff_resource_update",
    ),
    path(
        "staff/questions/<int:pk>/preview/",
        views.question_preview,
        name="staff_question_preview",
    ),
    path(
        "staff/questions/<int:pk>/toggle/",
        views.question_toggle,
        name="staff_question_toggle",
    ),
]
