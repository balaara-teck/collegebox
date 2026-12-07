
from django.urls import path
from . import views
from django.views.generic import TemplateView
from django.contrib.sitemaps.views import sitemap
from .sitemaps import PostSitemap, StaticViewSitemap

sitemaps = {
    'posts': PostSitemap,
    'static': StaticViewSitemap,
}

urlpatterns = [
    path(
        "research_lesson_dashboard/",
        views.dashboard,
        name="dashboard",
    ),
    path(
        "research_lesson_dashboard/upload/action-research/",
        views.upload_action_research,
        name="upload_action_research",
    ),
    path(
        "research_lesson_dashboard/upload/lesson-plan/",
        views.upload_lesson_plan,
        name="upload_lesson_plan",
    ),

    # User Store
    path('my-store/', views.my_store, name='my_store'),

    # Home and document listings
    path("", views.home, name="home"),
    path("all_lesson_plan", views.all_lesson_plan, name="all_lesson_plan"),
    path("all_action_research", views.all_action_research, name="all_action_research"),
    path(
        "action-research/<int:pk>/view/",
        views.action_research_preview,
        name="action_research_preview",
    ),
    path(
        "lesson-plan/<int:pk>/view/",
        views.lesson_plan_preview,
        name="lesson_plan_preview",
    ),

    # Document viewing
    path(
        "view_or_download_any_file/<str:status>/<int:pk>/",
        views.view_or_download_any_file,
        name="view_or_download_any_file"
    ),

    # Paystack purchases
    path(
        "buy/action-research/<int:pk>/",
        views.buy_action_research,
        name="buy_action_research"
    ),

    path(
        "buy/lesson-plan/<int:pk>/",
        views.buy_lesson_plan,
        name="buy_lesson_plan"
    ),
    path(
        "paystack/callback/",
        views.paystack_callback,
        name="paystack_callback"
    ),
    path(
    "complete-profile/",
    views.complete_profile,
    name="complete_profile"
),

    # Other pages
    path("pricing/", views.Pricing, name="pricing"),
    path("contact/", views.contact_view, name="contact"),
    path("donate/", views.donate_view, name="donate"),
    path("about/", views.about_view, name="about"),
    path("coming-soon/", views.under_development_view, name="under_development"),
    path("search/", views.search_files, name="search_files"),
    path("search/<str:category>", views.search_files, name="search_files"),
    path("all_topics/", views.all_topics, name="all_topics"),
    path("load-more/", views.load_more_files, name="load_more_files"),

    # Sitemap
    path(
        "sitemap.xml",
        sitemap,
        {'sitemaps': sitemaps},
        name='django.contrib.sitemaps.views.sitemap'
    ),

    # Other file pages
    path("files/<int:pk>/", views.File_detail, name="file_detail"),
    path("uniquesubject/<str:field>/", views.field_topics, name="field_topic"),
]

urlpatterns += [
    path(
        "robots.txt",
        TemplateView.as_view(
            template_name="robots.txt",
            content_type="text/plain"
        ),
    ),
]
