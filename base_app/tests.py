import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.test import override_settings
from django.urls import reverse

from .models import ActionResearchModel, LessonPlanModel


class SearchScopeTests(TestCase):
    def setUp(self):
        self.research = ActionResearchModel.objects.create(
            topic="Plant growth research",
            subject="Science",
            researcher="Teacher",
            file="uploads/unique-research-document.pdf",
            price="12.50",
        )
        self.lesson_plan = LessonPlanModel.objects.create(
            subject="Science",
            class_level="Basic 1",
            term="First Term",
            week=1,
            strand="Plant growth",
            sub_strand="Seeds",
            indicator="Identify parts of a plant",
            file="lesson_plans/plant.pdf",
            price="7.25",
        )

    def search(self, scope, query="plant"):
        return self.client.post(
            reverse("search_files"),
            {"q": query, "scope": scope},
        )

    def test_all_scope_returns_both_resource_types(self):
        response = self.search("all")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["uploaded_files"].values_list("pk", flat=True)),
            [self.research.pk],
        )
        self.assertEqual(
            list(response.context["lesson_plans"].values_list("pk", flat=True)),
            [self.lesson_plan.pk],
        )

    def test_action_research_scope_excludes_lesson_plans(self):
        response = self.search("action_research")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["uploaded_files"].count(), 1)
        self.assertEqual(response.context["lesson_plans"].count(), 0)

    def test_lesson_plan_scope_excludes_action_research(self):
        response = self.search("lesson_plan")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["uploaded_files"].count(), 0)
        self.assertEqual(response.context["lesson_plans"].count(), 1)

    def test_search_matches_uploaded_file_name(self):
        response = self.search("action_research", "unique-research-document.pdf")

        self.assertEqual(
            list(response.context["uploaded_files"].values_list("pk", flat=True)),
            [self.research.pk],
        )

    def test_search_matches_price(self):
        response = self.search("lesson_plan", "7.25")

        self.assertEqual(
            list(response.context["lesson_plans"].values_list("pk", flat=True)),
            [self.lesson_plan.pk],
        )

    def test_search_matches_uploaded_date(self):
        date_query = self.research.date_uploaded.date().isoformat()
        response = self.search("action_research", date_query)

        self.assertEqual(
            list(response.context["uploaded_files"].values_list("pk", flat=True)),
            [self.research.pk],
        )

    def test_search_matches_boolean_fields(self):
        response = self.search("action_research", "false")

        self.assertEqual(
            list(response.context["uploaded_files"].values_list("pk", flat=True)),
            [self.research.pk],
        )

    def test_search_form_scope_matches_current_listing(self):
        pages = (
            (reverse("home"), "all"),
            (reverse("all_action_research"), "action_research"),
            (reverse("all_lesson_plan"), "lesson_plan"),
        )

        for path, scope in pages:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertContains(response, f'value="{scope}"')


class DashboardUploadTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff_user = user_model.objects.create_user(
            username="staff-uploader",
            password="test-password",
            is_staff=True,
        )
        self.client.force_login(self.staff_user)

    def post_upload(self, route_name, data):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                return self.client.post(reverse(route_name), data)

    def test_staff_can_upload_action_research(self):
        response = self.post_upload("upload_action_research", {
            "topic": "Water conservation",
            "subject": "Science",
            "researcher": "Staff uploader",
            "file": SimpleUploadedFile(
                "water-research.pdf",
                b"research document",
                content_type="application/pdf",
            ),
            "price": "2.50",
            "chapter": "Chapter 1",
        })

        self.assertRedirects(response, reverse("upload_action_research"))
        research = ActionResearchModel.objects.get(topic="Water conservation")
        self.assertEqual(research.file.name, "uploads/water-research.pdf")
        self.assertFalse(research.is_approved)

    def test_staff_can_upload_lesson_plan(self):
        response = self.post_upload("upload_lesson_plan", {
            "subject": "Science",
            "class_level": "Basic 1",
            "term": "First Term",
            "week": "1",
            "strand": "Living things",
            "sub_strand": "Plants",
            "indicator": "Identify parts of a plant",
            "file": SimpleUploadedFile(
                "plant-lesson.pdf",
                b"lesson plan document",
                content_type="application/pdf",
            ),
            "price": "3.00",
        })

        self.assertRedirects(response, reverse("upload_lesson_plan"))
        lesson_plan = LessonPlanModel.objects.get(
            indicator="Identify parts of a plant",
        )
        self.assertEqual(lesson_plan.file.name, "lesson_plans/plant-lesson.pdf")
        self.assertEqual(lesson_plan.uploaded_by, self.staff_user.username)
        self.assertFalse(lesson_plan.is_approved)

    def test_non_staff_cannot_access_dashboard_uploads(self):
        self.client.logout()
        user = get_user_model().objects.create_user(
            username="regular-user",
            password="test-password",
        )
        self.client.force_login(user)

        for route_name in (
            "dashboard",
            "upload_action_research",
            "upload_lesson_plan",
        ):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 302)

    def test_dashboard_shows_analytics_and_no_admin_links(self):
        response = self.client.get(reverse("dashboard"))

        self.assertContains(response, "Research by Subject")
        self.assertContains(response, reverse("upload_action_research"))
        self.assertContains(response, reverse("upload_lesson_plan"))
        self.assertNotContains(response, "/admin/")
