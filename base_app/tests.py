import tempfile
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import mail
from django.test import TestCase
from django.test import override_settings
from django.urls import reverse
import pymupdf

from .models import ActionResearchModel, LessonPlanModel, PurchaseModel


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


class ActionResearchPaymentPreviewTests(TestCase):
    def setUp(self):
        self.research = ActionResearchModel.objects.create(
            topic="Plant growth research",
            subject="Science",
            researcher="Teacher",
            file="uploads/plant-growth.pdf",
            price="3.50",
        )

    def test_action_research_listing_links_to_view_preview(self):
        response = self.client.get(reverse("all_action_research"))

        self.assertContains(
            response,
            reverse("action_research_preview", args=(self.research.pk,)),
        )
        self.assertContains(response, "View")

    def test_unpaid_document_preview_explains_support_and_offers_payment(self):
        response = self.client.get(
            reverse("action_research_preview", args=(self.research.pk,))
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "To view this document")
        self.assertContains(response, "support CollegeBox")
        self.assertContains(response, "GH₵3.50")
        self.assertContains(
            response,
            reverse("buy_action_research", args=(self.research.pk,)),
        )
        self.assertContains(response, "Pay to view file")
        self.assertContains(response, "listed price")
        self.assertContains(response, "automatically")
        self.assertContains(response, reverse("my_store"))
        self.assertContains(response, "tel:0274206832")
        self.assertContains(response, "https://wa.me/233274203832")

    @override_settings(PAYSTACK_SECRET_KEY="test-secret")
    def test_checkout_charges_the_current_document_price(self):
        user = get_user_model().objects.create_user(
            username="research-buyer",
            password="test-password",
            email="buyer@example.com",
            first_name="Research",
            last_name="Buyer",
        )
        self.client.force_login(user)
        paystack_response = Mock(status_code=200)
        paystack_response.json.return_value = {
            "status": True,
            "data": {"authorization_url": "https://paystack.example/checkout"},
        }

        with patch(
            "base_app.views.requests.post",
            return_value=paystack_response,
        ) as initialize_payment:
            response = self.client.get(
                reverse("buy_action_research", args=(self.research.pk,))
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            initialize_payment.call_args.kwargs["json"]["amount"],
            350,
        )
        purchase = PurchaseModel.objects.get(user=user)
        self.assertEqual(purchase.amount, Decimal("3.50"))

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="support@collegebox.test",
    )
    def test_verified_payment_emails_and_downloads_the_personalized_pdf(self):
        user = get_user_model().objects.create_user(
            username="document-buyer",
            password="test-password",
            email="buyer@example.com",
            first_name="Research",
            last_name="Buyer",
        )
        self.client.force_login(user)

        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((72, 72), "Name: Original Name")
        page.insert_text((72, 100), "Email: original@example.com")
        pdf_bytes = pdf.tobytes()
        pdf.close()

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                research = ActionResearchModel.objects.create(
                    topic="Plant growth research",
                    subject="Science",
                    researcher="Teacher",
                    file=SimpleUploadedFile(
                        "plant-growth.pdf",
                        pdf_bytes,
                        content_type="application/pdf",
                    ),
                    price="3.50",
                )
                purchase = PurchaseModel.objects.create(
                    user=user,
                    action_research=research,
                    amount=research.price,
                    reference="verified-research-reference",
                )
                paystack_response = Mock(status_code=200)
                paystack_response.json.return_value = {
                    "status": True,
                    "data": {
                        "status": "success",
                        "reference": purchase.reference,
                        "amount": 350,
                        "currency": "GHS",
                    },
                }

                with patch(
                    "base_app.views.requests.get",
                    return_value=paystack_response,
                ):
                    response = self.client.get(
                        reverse("paystack_callback"),
                        {"reference": purchase.reference},
                    )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response["Content-Disposition"],
                    'attachment; filename="plant-growth_personalized.pdf"',
                )
                self.assertEqual(
                    PurchaseModel.objects.get(pk=purchase.pk).status,
                    "PAID",
                )
                self.assertEqual(len(mail.outbox), 1)
                self.assertEqual(mail.outbox[0].to, [user.email])
                self.assertIn("My Store", mail.outbox[0].body)
                self.assertEqual(
                    mail.outbox[0].attachments[0][0],
                    "plant-growth_personalized.pdf",
                )
                self.assertEqual(
                    mail.outbox[0].attachments[0][1],
                    response.content,
                )

    def test_paid_user_is_sent_to_the_file_instead_of_the_payment_preview(self):
        user = get_user_model().objects.create_user(
            username="research-purchaser",
            password="test-password",
        )
        PurchaseModel.objects.create(
            user=user,
            action_research=self.research,
            amount=self.research.price,
            reference="paid-research-reference",
            status="PAID",
        )
        self.client.force_login(user)

        response = self.client.get(
            reverse("action_research_preview", args=(self.research.pk,))
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            reverse(
                "view_or_download_any_file",
                args=("action_research", self.research.pk),
            ),
        )

    def test_free_document_skips_the_payment_preview(self):
        self.research.price = 0
        self.research.save(update_fields=("price",))

        response = self.client.get(
            reverse("action_research_preview", args=(self.research.pk,))
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            reverse(
                "view_or_download_any_file",
                args=("action_research", self.research.pk),
            ),
        )


class LessonPlanPaymentPreviewTests(TestCase):
    def setUp(self):
        self.lesson_plan = LessonPlanModel.objects.create(
            subject="Science",
            class_level="Basic 1",
            term="First Term",
            week=2,
            strand="Living things",
            sub_strand="Plants",
            indicator="Identify parts of a plant",
            file="lesson_plans/plant.pdf",
            price="7.25",
        )

    def test_lesson_plan_listing_links_to_view_preview(self):
        response = self.client.get(reverse("all_lesson_plan"))
        preview_url = reverse(
            "lesson_plan_preview",
            args=(self.lesson_plan.pk,),
        )

        self.assertContains(response, preview_url)
        self.assertContains(response, "View")

    def test_unpaid_lesson_plan_preview_offers_its_price_and_checkout(self):
        response = self.client.get(
            reverse(
                "lesson_plan_preview",
                args=(self.lesson_plan.pk,),
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Lesson Plan")
        self.assertContains(response, "Identify parts of a plant")
        self.assertContains(response, "GH₵7.25")
        self.assertContains(response, "Pay to view file")
        self.assertContains(
            response,
            reverse("buy_lesson_plan", args=(self.lesson_plan.pk,)),
        )

    def test_unpaid_lesson_plan_file_route_redirects_to_preview(self):
        user = get_user_model().objects.create_user(
            username="lesson-plan-viewer",
            password="test-password",
        )
        self.client.force_login(user)

        response = self.client.get(
            reverse(
                "view_or_download_any_file",
                args=("lesson_plan", self.lesson_plan.pk),
            )
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            reverse(
                "lesson_plan_preview",
                args=(self.lesson_plan.pk,),
            ),
        )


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
