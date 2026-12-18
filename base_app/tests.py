import tempfile
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import mail
from django.test import TestCase
from django.test import override_settings
from django.urls import reverse
from allauth.account.models import EmailAddress
import pymupdf

from .models import ActionResearchModel, LessonPlanModel, PurchaseModel


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AccountRegistrationAndLoginTests(TestCase):
    def test_signup_sends_verification_email_and_does_not_authenticate_user(self):
        response = self.client.post(
            reverse("account_signup"),
            {
                "username": "newlearner",
                "email": "newlearner@example.com",
                "password1": "StrongPassword123!",
                "password2": "StrongPassword123!",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("newlearner@example.com", mail.outbox[0].to)
        self.assertEqual(mail.outbox[0].subject, "Please Confirm Your Email Address")
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        html_body, content_type = mail.outbox[0].alternatives[0]
        self.assertEqual(content_type, "text/html")
        self.assertIn("Verify my email", html_body)
        user = get_user_model().objects.get(username="newlearner")
        address = EmailAddress.objects.get(user=user, email=user.email)
        self.assertFalse(address.verified)
        self.assertNotIn("_auth_user_id", self.client.session)

        self.client.post(
            reverse("account_login"),
            {"login": user.username, "password": "StrongPassword123!"},
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_verification_pages_use_collegebox_templates(self):
        verification_sent = self.client.get(
            reverse("account_email_verification_sent")
        )
        self.assertEqual(verification_sent.status_code, 200)
        self.assertContains(verification_sent, "Check your email")

        invalid_confirmation = self.client.get(
            reverse("account_confirm_email", args=["invalid-key"])
        )
        self.assertEqual(invalid_confirmation.status_code, 200)
        self.assertContains(invalid_confirmation, "invalid or has expired")

    def test_verified_user_can_login_with_email_or_username(self):
        user = get_user_model().objects.create_user(
            username="existinglearner",
            email="existinglearner@example.com",
            password="StrongPassword123!",
        )
        EmailAddress.objects.create(
            user=user,
            email=user.email,
            primary=True,
            verified=True,
        )

        for identifier in (user.email, user.username):
            with self.subTest(identifier=identifier):
                response = self.client.post(
                    reverse("account_login"),
                    {"login": identifier, "password": "StrongPassword123!"},
                )

                self.assertEqual(response.status_code, 302)
                self.assertEqual(
                    self.client.session["_auth_user_id"], str(user.pk)
                )
                self.client.logout()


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


class ActionResearchListingEmptyStateTests(TestCase):
    def test_action_research_listing_explains_when_no_content_is_available(self):
        response = self.client.get(reverse("all_action_research"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No action research content is available yet.")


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

    def test_staff_can_edit_any_action_research_from_dashboard(self):
        research = ActionResearchModel.objects.create(
            topic="Original research",
            subject="Science",
            researcher="Original author",
            file="uploads/original-research.pdf",
            price="2.50",
            chapter="Chapter 1",
        )
        edit_url = reverse("edit_action_research", args=(research.pk,))

        page = self.client.get(edit_url)
        response = self.client.post(
            edit_url,
            {
                "topic": "Updated research",
                "subject": "Mathematics",
                "researcher": "Updated author",
                "price": "4.00",
                "chapter": "Chapter 2",
                "is_approved": "on",
            },
        )

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Edit Action Research")
        self.assertRedirects(response, reverse("action_research_dashboard"))
        research.refresh_from_db()
        self.assertEqual(research.topic, "Updated research")
        self.assertEqual(research.subject, "Mathematics")
        self.assertEqual(research.file.name, "uploads/original-research.pdf")
        self.assertTrue(research.is_approved)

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

    def test_staff_can_edit_any_lesson_plan_from_dashboard(self):
        lesson_plan = LessonPlanModel.objects.create(
            subject="Science",
            class_level="Basic 1",
            term="First Term",
            week=1,
            strand="Original strand",
            sub_strand="Original sub-strand",
            indicator="Original indicator",
            file="lesson_plans/original-lesson.pdf",
            uploaded_by=self.staff_user.username,
            price="2.50",
        )
        edit_url = reverse("edit_lesson_plan", args=(lesson_plan.pk,))

        page = self.client.get(edit_url)
        response = self.client.post(
            edit_url,
            {
                "subject": "Mathematics",
                "class_level": "Basic 2",
                "term": "Second Term",
                "week": "3",
                "strand": "Updated strand",
                "sub_strand": "Updated sub-strand",
                "indicator": "Updated indicator",
                "uploaded_by": "Updated uploader",
                "price": "4.00",
                "is_approved": "on",
            },
        )

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Edit Lesson Plan")
        self.assertRedirects(response, reverse("lesson_plan_dashboard"))
        lesson_plan.refresh_from_db()
        self.assertEqual(lesson_plan.indicator, "Updated indicator")
        self.assertEqual(lesson_plan.class_level, "Basic 2")
        self.assertEqual(lesson_plan.file.name, "lesson_plans/original-lesson.pdf")
        self.assertEqual(lesson_plan.uploaded_by, "Updated uploader")
        self.assertTrue(lesson_plan.is_approved)

    def test_non_staff_cannot_access_dashboard_uploads(self):
        self.client.logout()
        user = get_user_model().objects.create_user(
            username="regular-user",
            password="test-password",
        )
        self.client.force_login(user)

        for route_name in (
            "action_research_dashboard",
            "action_research_dashboard_overview",
            "lesson_plan_dashboard",
            "lesson_plan_dashboard_overview",
            "upload_action_research",
            "upload_lesson_plan",
        ):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 302)

        edit_response = self.client.get(
            reverse("edit_action_research", args=(1,))
        )
        self.assertEqual(edit_response.status_code, 302)
        lesson_edit_response = self.client.get(
            reverse("edit_lesson_plan", args=(1,))
        )
        self.assertEqual(lesson_edit_response.status_code, 302)

    def test_legacy_dashboard_url_redirects_to_action_research_dashboard(self):
        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(
            response,
            reverse("action_research_dashboard"),
            status_code=301,
        )

    def test_staff_home_sidebar_links_to_both_content_dashboards(self):
        response = self.client.get(reverse("home"))
        sidebar = response.content.decode().split("<aside", 1)[1].split(
            "</aside>",
            1,
        )[0]

        self.assertIn(
            reverse("action_research_dashboard"),
            sidebar,
        )
        self.assertIn(
            reverse("lesson_plan_dashboard"),
            sidebar,
        )
        self.assertIn(
            reverse("q_quix:staff_dashboard"),
            sidebar,
        )
        self.assertIn("Staff Tools", sidebar)
        self.assertNotIn(reverse("my_store"), sidebar)
        self.assertNotIn('id="subjectsToggle"', sidebar)
        self.assertNotIn("Introduction To Research", sidebar)

    def test_non_staff_home_sidebar_hides_content_dashboards(self):
        self.client.logout()
        user = get_user_model().objects.create_user(
            username="home-visitor",
            password="test-password",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("home"))
        sidebar = response.content.decode().split("<aside", 1)[1].split(
            "</aside>",
            1,
        )[0]

        self.assertNotContains(
            response,
            reverse("action_research_dashboard"),
        )
        self.assertNotContains(
            response,
            reverse("lesson_plan_dashboard"),
        )
        self.assertNotContains(
            response,
            reverse("q_quix:staff_dashboard"),
        )
        self.assertIn(reverse("my_store"), sidebar)
        self.assertIn('id="subjectsToggle"', sidebar)
        self.assertIn("Introduction To Research", sidebar)

    def test_action_research_dashboard_is_a_dedicated_file_list_page(self):
        response = self.client.get(reverse("action_research_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Action Research Files")
        self.assertContains(response, "Search all action research")
        self.assertNotContains(response, "Research by Subject")
        self.assertContains(response, reverse("upload_action_research"))
        self.assertContains(response, reverse("upload_lesson_plan"))
        self.assertContains(response, "dashboard-theme-toggle")
        self.assertNotContains(response, "/admin/")
        self.assertNotIn("total_lesson_plans", response.context)
        self.assertNotIn("total_research", response.context)

    def test_action_research_overview_is_separate_from_file_search(self):
        response = self.client.get(
            reverse("action_research_dashboard_overview")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Action Research Dashboard")
        self.assertContains(response, "Research by Subject")
        self.assertContains(response, "Manage Action Research Files")
        self.assertNotContains(response, "Search all action research")
        self.assertNotIn("page_obj", response.context)

    def test_lesson_plan_dashboard_is_a_dedicated_file_list_page(self):
        response = self.client.get(
            reverse("lesson_plan_dashboard"),
            {
                "q": "",
                "subject": "",
                "class_level": "",
                "term": "",
                "status": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Lesson Plan Files")
        self.assertContains(response, "Search all lesson plans")
        self.assertNotContains(response, "Lesson Plans by Subject")
        self.assertNotContains(response, "Research by Subject")
        self.assertContains(response, reverse("upload_lesson_plan"))
        self.assertNotIn("total_research", response.context)
        self.assertNotIn("total_lesson_plans", response.context)

    def test_lesson_plan_overview_is_separate_from_file_search(self):
        response = self.client.get(reverse("lesson_plan_dashboard_overview"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Lesson Plan Dashboard")
        self.assertContains(response, "Lesson Plans by Subject")
        self.assertContains(response, "Manage Lesson Plan Files")
        self.assertNotContains(response, "Search all lesson plans")
        self.assertNotIn("page_obj", response.context)

    def test_action_research_dashboard_searches_filters_and_paginates_files(self):
        ActionResearchModel.objects.bulk_create(
            [
                ActionResearchModel(
                    topic=(
                        "Distinctive action research"
                        if index == 20
                        else f"Research item {index}"
                    ),
                    subject="Science",
                    researcher="CollegeBox staff",
                    chapter="Unique chapter" if index == 20 else "Chapter 1",
                    file=f"uploads/research-{index}.pdf",
                    is_approved=True,
                )
                for index in range(21)
            ]
        )
        url = reverse("action_research_dashboard")

        first_page = self.client.get(url, {"subject": "Science", "status": "approved"})
        second_page = self.client.get(
            url,
            {"subject": "Science", "status": "approved", "page": "2"},
        )
        search_page = self.client.get(url, {"q": "Unique chapter"})

        self.assertEqual(first_page.context["page_obj"].paginator.count, 21)
        self.assertEqual(len(first_page.context["page_obj"]), 20)
        self.assertEqual(first_page.context["pagination_query"], "subject=Science&status=approved")
        first_research = first_page.context["page_obj"][0]
        self.assertContains(
            first_page,
            reverse("edit_action_research", args=(first_research.pk,)),
        )
        self.assertEqual(len(second_page.context["page_obj"]), 1)
        self.assertEqual(search_page.context["page_obj"].paginator.count, 1)
        self.assertContains(first_page, "Page 1 of 2")
    def test_lesson_plan_dashboard_searches_filters_and_paginates_files(self):
        LessonPlanModel.objects.bulk_create(
            [
                LessonPlanModel(
                    subject="Science",
                    class_level="Basic 1",
                    term="First Term",
                    week=index + 1,
                    strand=(
                        "Unique plant strand"
                        if index == 20
                        else "Living things"
                    ),
                    sub_strand="Plants",
                    indicator=f"Lesson indicator {index}",
                    file=f"lesson_plans/plan-{index}.pdf",
                    uploaded_by="CollegeBox staff",
                    is_approved=False,
                )
                for index in range(21)
            ]
        )
        url = reverse("lesson_plan_dashboard")

        first_page = self.client.get(
            url,
            {
                "subject": "Science",
                "class_level": "Basic 1",
                "term": "First Term",
                "status": "pending",
            },
        )
        second_page = self.client.get(
            url,
            {
                "subject": "Science",
                "class_level": "Basic 1",
                "term": "First Term",
                "status": "pending",
                "page": "2",
            },
        )
        search_page = self.client.get(url, {"q": "Unique plant strand"})

        self.assertEqual(first_page.context["page_obj"].paginator.count, 21)
        self.assertEqual(len(first_page.context["page_obj"]), 20)
        self.assertEqual(len(second_page.context["page_obj"]), 1)
        self.assertEqual(search_page.context["page_obj"].paginator.count, 1)
        first_lesson = first_page.context["page_obj"][0]
        self.assertContains(
            first_page,
            reverse("edit_lesson_plan", args=(first_lesson.pk,)),
        )
        self.assertContains(first_page, "Page 1 of 2")


class LogoutPageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="logout-user",
            password="test-password",
        )
        self.client.force_login(self.user)

    def test_logout_confirmation_is_styled_and_post_still_signs_out(self):
        url = reverse("account_logout")

        page = self.client.get(url)

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Sign out?")
        self.assertContains(page, "logout-user")
        self.assertContains(page, "Keep me signed in")
        self.assertContains(page, "bg-rose-600")

        response = self.client.post(url)

        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)
