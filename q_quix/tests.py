from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils import timezone
from PIL import Image

from .exam_engine import (
    create_attempt,
    finalize_attempt,
    leaderboard_positions,
)
from .forms import ExamSelectionForm, QuestionForm
from .rankings import (
    calculate_attempt_score,
    calculate_performance_score,
    leaderboard_rows,
    user_ranking_summary,
)
from .models import (
    AttemptQuestion,
    ExamAttempt,
    ExamCategory,
    QQuixProfile,
    QQuixSubscription,
    QQuixSubscriptionSettings,
    Question,
    Subject,
)


class CollegeBoxAdminTests(TestCase):
    def setUp(self):
        admin_user = get_user_model().objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin_user)

    def test_admin_dashboard_uses_collegebox_theme(self):
        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "CollegeBox")
        self.assertContains(response, "admin/css/custom_admin.css")
        self.assertContains(response, "admin/js/brand_theme.js")

    def test_purchase_attempt_answer_and_permission_records_are_available(self):
        for route_name in (
            "admin:base_app_purchasemodel_changelist",
            "admin:q_quix_attemptquestion_changelist",
            "admin:auth_permission_changelist",
        ):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)

    def test_superuser_can_edit_q_quix_subscription_settings(self):
        response = self.client.get(
            reverse("admin:q_quix_qquixsubscriptionsettings_changelist"),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        settings = QQuixSubscriptionSettings.get_solo()
        self.assertEqual(settings.free_question_limit, 30)
        self.assertEqual(settings.monthly_price, Decimal("31.00"))
        self.assertEqual(settings.yearly_price, Decimal("310.00"))

        response = self.client.post(
            reverse(
                "admin:q_quix_qquixsubscriptionsettings_change",
                args=(settings.pk,),
            ),
            {
                "free_question_limit": "40",
                "monthly_price": "32.00",
                "yearly_price": "320.00",
                "_save": "Save",
            },
        )

        self.assertEqual(response.status_code, 302)
        settings.refresh_from_db()
        self.assertEqual(settings.free_question_limit, 40)
        self.assertEqual(settings.monthly_price, Decimal("32.00"))
        self.assertEqual(settings.yearly_price, Decimal("320.00"))


class QQuixCatalogueMigrationTests(TestCase):
    def test_additional_question_bank_is_seeded(self):
        self.assertEqual(Question.objects.filter(is_active=True).count(), 49)
        self.assertEqual(
            Question.objects.filter(
                is_active=False,
                correct_option="",
            ).count(),
            1,
        )
        self.assertEqual(
            AttemptQuestion.objects.filter(selected_option="E").count(),
            0,
        )
        self.assertEqual(Subject.objects.count(), 6)
        self.assertTrue(
            Subject.objects.filter(
                category__slug="current-affairs",
                name="General Knowledge",
            ).exists()
        )


class QQuixCatalogueDeduplicationMigrationTests(TransactionTestCase):
    def test_seeded_category_aliases_merge_without_losing_content(self):
        migrate_from = [("q_quix", "0018_complete_question_bank")]
        migrate_to = [("q_quix", "0019_shared_unique_catalogue_names")]

        executor = MigrationExecutor(connection)
        executor.migrate(migrate_from)
        old_apps = executor.loader.project_state(migrate_from).apps
        Category = old_apps.get_model("q_quix", "ExamCategory")
        SubjectRecord = old_apps.get_model("q_quix", "Subject")
        QuestionRecord = old_apps.get_model("q_quix", "Question")
        AttemptRecord = old_apps.get_model("q_quix", "ExamAttempt")

        licence_category = Category.objects.get(
            name="Teacher Licence Examination",
        )
        legacy_category = Category.objects.create(
            name="Teacher Licensure Examination (GTLE)",
            slug="teacher-licensure-migration-copy",
        )
        legacy_subject = SubjectRecord.objects.get(
            category_id=licence_category.pk,
            name="General Professional Knowledge",
        )
        duplicate_subject = SubjectRecord.objects.create(
            category_id=legacy_category.pk,
            name="General Professional Knowledge",
            slug="migration-gpk-copy",
        )
        question = QuestionRecord.objects.create(
            subject_id=duplicate_subject.pk,
            text="Question preserved during catalogue merge",
            option_a="A",
            option_b="B",
            option_c="C",
            option_d="D",
            correct_option="A",
        )
        user = get_user_model().objects.create_user(
            username="catalogue-migration-user",
            password="test-password",
        )
        attempt = AttemptRecord.objects.create(
            user_id=user.pk,
            subject_id=duplicate_subject.pk,
        )

        executor = MigrationExecutor(connection)
        executor.migrate(migrate_to)
        new_apps = executor.loader.project_state(migrate_to).apps
        Category = new_apps.get_model("q_quix", "ExamCategory")
        SubjectRecord = new_apps.get_model("q_quix", "Subject")
        QuestionRecord = new_apps.get_model("q_quix", "Question")
        AttemptRecord = new_apps.get_model("q_quix", "ExamAttempt")

        merged_category = Category.objects.get(
            name="Teacher Licence Examination",
        )
        self.assertEqual(
            Category.objects.filter(name="Teacher Licence Examination").count(),
            1,
        )
        merged_subject = SubjectRecord.objects.get(
            category_id=merged_category.pk,
            name="General Professional Knowledge",
        )
        self.assertEqual(
            SubjectRecord.objects.filter(
                category_id=merged_category.pk,
                name="General Professional Knowledge",
            ).count(),
            1,
        )
        self.assertEqual(
            QuestionRecord.objects.get(pk=question.pk).subject_id,
            merged_subject.pk,
        )
        self.assertEqual(
            AttemptRecord.objects.get(pk=attempt.pk).subject_id,
            merged_subject.pk,
        )


class QQuixCatalogueTests(TestCase):
    def setUp(self):
        self.category = ExamCategory.objects.create(
            name="Practice",
            slug="practice",
        )
        self.subject = Subject.objects.create(
            category=self.category,
            name="Mathematics",
            slug="mathematics",
        )

    def make_question(self, subject, *, is_active=True):
        return Question.objects.create(
            subject=subject,
            text=f"Question for {subject.name}",
            option_a="A",
            option_b="B",
            option_c="C",
            option_d="D",
            correct_option="A",
            is_active=is_active,
        )

    def test_bece_social_studies_has_twenty_active_questions(self):
        subject = Subject.objects.get(
            category__slug="bece",
            slug="social-studies",
        )
        questions = list(subject.questions.all())

        self.assertTrue(subject.is_active)
        self.assertEqual(len(questions), 20)
        self.assertTrue(all(question.is_active for question in questions))
        self.assertTrue(
            all(
                question.correct_option in ("A", "B", "C", "D")
                for question in questions
            )
        )

    def test_questions_require_subject_and_default_to_one_minute(self):
        form = QuestionForm()
        self.assertEqual(form.fields["time_limit_seconds"].initial, 60)
        self.assertEqual(
            Question._meta.get_field("time_limit_seconds").default,
            60,
        )
        self.assertEqual(
            AttemptQuestion._meta.get_field("time_limit_seconds").default,
            60,
        )
        self.assertNotIn("image", form.fields)
        self.assertNotIn("option_e", form.fields)
        self.assertNotIn("explanation", form.fields)
        self.assertIn("learning_url", form.fields)
        self.assertNotIn(
            "explanation",
            {field.name for field in Question._meta.get_fields()},
        )
        self.assertEqual(
            [
                choice[0]
                for choice in Question._meta.get_field(
                    "correct_option"
                ).choices
            ],
            ["A", "B", "C", "D"],
        )

        invalid_form = QuestionForm(
            data={
                "text": "Which option is correct?",
                "option_a": "A",
                "option_b": "B",
                "option_c": "C",
                "option_d": "D",
                "correct_option": "A",
                "time_limit_seconds": "30",
            }
        )
        self.assertFalse(invalid_form.is_valid())
        self.assertIn("subject", invalid_form.errors)

    def test_inactive_question_may_lack_an_answer_but_active_question_may_not(self):
        question = Question(
            subject=self.subject,
            text="Which option is correct?",
            option_a="A",
            option_b="B",
            option_c="C",
            option_d="D",
            correct_option="",
        )
        question.full_clean()
        self.assertEqual(question.time_limit_seconds, 60)

        question.is_active = True
        with self.assertRaises(ValidationError) as raised:
            question.full_clean()
        self.assertIn("correct_option", raised.exception.message_dict)

    def test_exam_selection_rejects_subject_from_another_category(self):
        self.make_question(self.subject)
        other_category = ExamCategory.objects.create(
            name="Other category",
            slug="other-category",
        )
        other_subject = Subject.objects.create(
            category=other_category,
            name="Other subject",
            slug="other-subject",
        )
        self.make_question(other_subject)
        form = ExamSelectionForm(
            data={
                "category": self.category.pk,
                "subject": other_subject.pk,
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("subject", form.errors)

    def test_exam_selection_only_lists_active_categories_and_subjects_with_published_questions(self):
        self.make_question(self.subject)
        inactive_category = ExamCategory.objects.create(
            name="Inactive category",
            slug="inactive-category",
            is_active=False,
        )
        inactive_category_subject = Subject.objects.create(
            category=inactive_category,
            name="Inactive category subject",
            slug="inactive-category-subject",
        )
        self.make_question(inactive_category_subject)

        inactive_subject = Subject.objects.create(
            category=self.category,
            name="Inactive subject",
            slug="inactive-subject",
            is_active=False,
        )
        self.make_question(inactive_subject)

        unpublished_subject = Subject.objects.create(
            category=self.category,
            name="Unpublished questions",
            slug="unpublished-questions",
        )
        self.make_question(unpublished_subject, is_active=False)

        empty_subject = Subject.objects.create(
            category=self.category,
            name="No published questions",
            slug="no-published-questions",
        )

        user = get_user_model().objects.create_user(
            username="catalogue-visibility-user",
            password="test-password",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("q_quix:exam_selection"))

        self.assertEqual(response.status_code, 200)
        category_ids = list(
            response.context["categories"].values_list("pk", flat=True)
        )
        subject_ids = list(
            response.context["subjects"].values_list("pk", flat=True)
        )
        self.assertIn(self.category.pk, category_ids)
        self.assertNotIn(inactive_category.pk, category_ids)
        self.assertIn(self.subject.pk, subject_ids)
        self.assertNotIn(inactive_category_subject.pk, subject_ids)
        self.assertNotIn(inactive_subject.pk, subject_ids)
        self.assertNotIn(unpublished_subject.pk, subject_ids)
        self.assertNotIn(empty_subject.pk, subject_ids)
        self.assertNotContains(response, "Inactive category subject")
        self.assertNotContains(response, "Inactive subject")
        self.assertNotContains(response, "Unpublished questions")
        self.assertNotContains(response, "No published questions")

    def test_q_quix_home_links_to_separate_exam_selection_page(self):
        home_page = self.client.get(reverse("q_quix:home"))

        self.assertEqual(home_page.status_code, 200)
        self.assertContains(home_page, "Start an examination")
        self.assertContains(home_page, "styles/brand.css")
        self.assertContains(home_page, "imagery/collegebox-preview.png")
        self.assertContains(home_page, 'content="1200"')
        self.assertContains(home_page, 'content="630"')
        self.assertContains(
            home_page,
            reverse("q_quix:exam_selection"),
        )
        self.assertNotContains(home_page, "id_category")
        self.assertContains(home_page, "Exam rules &amp; learning goals")
        self.assertContains(
            home_page,
            "ultimate goal is to help you learn academic knowledge about the world",
        )

        self.make_question(self.subject)
        user = get_user_model().objects.create_user(
            username="exam-selection-user",
            password="test-password",
        )
        self.client.force_login(user)
        selection_page = self.client.get(reverse("q_quix:exam_selection"))

        self.assertEqual(selection_page.status_code, 200)
        self.assertContains(selection_page, self.category.name)
        self.assertContains(selection_page, "styles/brand.css")
        self.assertNotContains(selection_page, "10-question exam")
        self.assertContains(selection_page, "Exam rules &amp; learning goals")
        subject_rows = selection_page.context["selection_data"]["subjects"]
        self.assertIn(
            {"id": self.subject.pk, "category_id": self.category.pk},
            subject_rows,
        )

    def test_anonymous_users_are_redirected_from_exam_selection(self):
        response = self.client.get(reverse("q_quix:exam_selection"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            response["Location"].startswith(reverse("account_login"))
        )
        self.assertIn("next=", response["Location"])

    def test_normal_users_do_not_see_staff_controls_on_q_quix_home(self):
        user = get_user_model().objects.create_user(
            username="ordinary-home-user",
            password="test-password",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("q_quix:home"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Manage Q-Quix")


class QQuixStaffManagementTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff = user_model.objects.create_user(
            username="qquix-staff",
            password="test-password",
            is_staff=True,
        )
        self.client.force_login(self.staff)
        self.category = ExamCategory.objects.create(
            name="Staff Practice",
            slug="staff-practice",
        )
        self.subject = Subject.objects.create(
            category=self.category,
            name="Mathematics",
            slug="mathematics",
        )

    def test_staff_can_create_category_subject_and_question(self):
        category_response = self.client.post(
            reverse(
                "q_quix:staff_resource_create",
                kwargs={"resource": "categories"},
            ),
            {
                "name": "New examination",
                "slug": "new-examination",
                "description": "",
                "is_active": "on",
            },
        )
        self.assertEqual(category_response.status_code, 302)
        category = ExamCategory.objects.get(slug="new-examination")
        self.assertEqual(category.created_by, self.staff)

        subject_response = self.client.post(
            reverse(
                "q_quix:staff_resource_create",
                kwargs={"resource": "subjects"},
            ),
            {
                "category": category.pk,
                "name": "New subject",
                "slug": "new-subject",
                "description": "",
                "is_active": "on",
            },
        )
        self.assertEqual(subject_response.status_code, 302)
        subject = Subject.objects.get(category=category, slug="new-subject")
        self.assertEqual(subject.created_by, self.staff)

        question_response = self.client.post(
            reverse(
                "q_quix:staff_resource_create",
                kwargs={"resource": "questions"},
            ),
            {
                "subject": subject.pk,
                "text": "Which option is correct?",
                "option_a": "A",
                "option_b": "B",
                "option_c": "C",
                "option_d": "D",
                "correct_option": "B",
                "time_limit_seconds": "60",
                "learning_url": "https://learn.example.org/question",
            },
        )
        self.assertEqual(question_response.status_code, 302)
        question = Question.objects.get(
            subject=subject,
            text="Which option is correct?",
        )
        self.assertEqual(question.subject, subject)
        self.assertEqual(question.created_by, self.staff)
        self.assertEqual(question.time_limit_seconds, 60)
        self.assertEqual(
            question.learning_url,
            "https://learn.example.org/question",
        )
        self.assertFalse(question.is_active)

        edit_response = self.client.post(
            reverse(
                "q_quix:staff_resource_update",
                kwargs={"resource": "questions", "pk": question.pk},
            ),
            {
                "subject": subject.pk,
                "text": question.text,
                "option_a": question.option_a,
                "option_b": question.option_b,
                "option_c": question.option_c,
                "option_d": question.option_d,
                "correct_option": question.correct_option,
                "time_limit_seconds": question.time_limit_seconds,
                "learning_url": "https://learn.example.org/updated-question",
            },
        )
        self.assertEqual(edit_response.status_code, 302)
        question.refresh_from_db()
        self.assertEqual(
            question.learning_url,
            "https://learn.example.org/updated-question",
        )

    def test_staff_share_categories_and_cannot_create_duplicate_names(self):
        other_staff = get_user_model().objects.create_user(
            username="catalogue-staff",
            password="test-password",
            is_staff=True,
        )
        self.client.force_login(other_staff)

        duplicate_category_response = self.client.post(
            reverse(
                "q_quix:staff_resource_create",
                kwargs={"resource": "categories"},
            ),
            {
                "name": self.category.name.lower(),
                "slug": "another-staff-practice",
                "description": "",
                "is_active": "on",
            },
        )
        self.assertEqual(duplicate_category_response.status_code, 200)
        self.assertEqual(
            ExamCategory.objects.filter(
                name__iexact=self.category.name,
            ).count(),
            1,
        )

        duplicate_subject_response = self.client.post(
            reverse(
                "q_quix:staff_resource_create",
                kwargs={"resource": "subjects"},
            ),
            {
                "category": self.category.pk,
                "name": self.subject.name.lower(),
                "slug": "different-mathematics-slug",
                "description": "",
                "is_active": "on",
            },
        )
        self.assertEqual(duplicate_subject_response.status_code, 200)
        self.assertEqual(
            Subject.objects.filter(
                category=self.category,
                name__iexact=self.subject.name,
            ).count(),
            1,
        )

        shared_subject_response = self.client.post(
            reverse(
                "q_quix:staff_resource_create",
                kwargs={"resource": "subjects"},
            ),
            {
                "category": self.category.pk,
                "name": "Science",
                "slug": "science",
                "description": "",
                "is_active": "on",
            },
        )
        self.assertEqual(shared_subject_response.status_code, 302)
        shared_subject = Subject.objects.get(
            category=self.category,
            slug="science",
        )
        self.assertEqual(shared_subject.created_by, other_staff)

    def test_staff_share_dashboard_and_can_see_content_creators(self):
        other_staff = get_user_model().objects.create_user(
            username="another-staff",
            password="test-password",
            is_staff=True,
        )
        self.category.created_by = other_staff
        self.category.save(update_fields=("created_by",))
        Question.objects.create(
            subject=self.subject,
            text="What is 2 + 2?",
            option_a="3",
            option_b="4",
            option_c="5",
            option_d="6",
            correct_option="B",
            created_by=self.staff,
        )
        self.client.force_login(self.staff)

        dashboard = self.client.get(reverse("q_quix:staff_dashboard"))
        category_list = self.client.get(
            reverse(
                "q_quix:staff_resource_list",
                kwargs={"resource": "categories"},
            )
        )

        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, other_staff.username)
        self.assertEqual(category_list.status_code, 200)
        self.assertContains(category_list, other_staff.username)
        self.assertContains(category_list, "Subjects")
        self.assertContains(category_list, "Questions")
        category_row = next(
            row
            for row in category_list.context["page_obj"]
            if row.pk == self.category.pk
        )
        self.assertEqual(category_row.subject_count, 1)
        self.assertEqual(category_row.question_count, 1)

    def test_staff_dashboard_paginates_categories_and_subjects_independently(self):
        for index in range(10):
            ExamCategory.objects.create(
                name=f"Category {index:02}",
                slug=f"category-{index:02}",
            )
            Subject.objects.create(
                category=self.category,
                name=f"Subject {index:02}",
                slug=f"subject-{index:02}",
            )

        response = self.client.get(
            reverse("q_quix:staff_dashboard"),
            {"category_page": "2", "subject_page": "2"},
        )

        self.assertEqual(response.status_code, 200)
        categories = response.context["categories"]
        subjects = response.context["subjects"]
        self.assertEqual(categories.paginator.count, 15)
        self.assertEqual(categories.number, 2)
        self.assertEqual(len(categories), 5)
        self.assertEqual(subjects.paginator.count, 17)
        self.assertEqual(subjects.number, 2)
        self.assertEqual(len(subjects), 7)
        self.assertContains(response, "?category_page=1&amp;subject_page=2")
        self.assertContains(response, "?category_page=2&amp;subject_page=1")

    def test_staff_question_filters_show_total_matching_count_across_pages(self):
        self.make_question()
        Question.objects.bulk_create(
            [
                Question(
                    subject=self.subject,
                    text=f"Matching question {index}",
                    option_a="A",
                    option_b="B",
                    option_c="C",
                    option_d="D",
                    correct_option="A",
                )
                for index in range(20)
            ]
        )
        other_subject = Subject.objects.create(
            category=self.category,
            name="Science",
            slug="science",
        )
        Question.objects.create(
            subject=other_subject,
            text="Question in another subject",
            option_a="A",
            option_b="B",
            option_c="C",
            option_d="D",
            correct_option="A",
        )

        response = self.client.get(
            reverse(
                "q_quix:staff_resource_list",
                kwargs={"resource": "questions"},
            ),
            {
                "category": self.category.slug,
                "subject": self.subject.pk,
                "page": "2",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_question_count"], 21)
        self.assertEqual(response.context["page_obj"].paginator.count, 21)
        self.assertEqual(len(response.context["page_obj"]), 1)
        self.assertEqual(response.context["selected_category"], self.category.slug)
        self.assertEqual(response.context["selected_subject"], self.subject.pk)
        self.assertContains(response, "Total matching questions:")
        self.assertContains(
            response,
            f"?category={self.category.slug}&amp;subject={self.subject.pk}&amp;page=1",
        )

    def test_staff_pages_render_and_preview_answer_is_protected(self):
        self.assertContains(
            self.client.get(reverse("q_quix:home")),
            "Manage Q-Quix",
        )
        staff_dashboard = self.client.get(reverse("q_quix:staff_dashboard"))
        self.assertEqual(staff_dashboard.status_code, 200)
        self.assertContains(staff_dashboard, "styles/brand.css")
        for url in (
            reverse(
                "q_quix:staff_resource_list",
                kwargs={"resource": "questions"},
            ),
            reverse(
                "q_quix:staff_resource_create",
                kwargs={"resource": "questions"},
            ),
        ):
            self.assertEqual(self.client.get(url).status_code, 200)

        question = self.make_question()
        preview_url = reverse(
            "q_quix:staff_question_preview",
            kwargs={"pk": question.pk},
        )
        self.assertContains(self.client.get(preview_url), "Correct answer: B")

        student = get_user_model().objects.create_user(
            username="ordinary-student",
            password="test-password",
        )
        self.client.force_login(student)
        self.assertEqual(self.client.get(preview_url).status_code, 302)
        self.assertEqual(
            self.client.get(reverse("q_quix:staff_dashboard")).status_code,
            302,
        )

    def test_question_toggle_requires_post(self):
        question = self.make_question()
        url = reverse(
            "q_quix:staff_question_toggle",
            kwargs={"pk": question.pk},
        )

        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        question.refresh_from_db()
        self.assertTrue(question.is_active)

    def make_question(self):
        return Question.objects.create(
            subject=self.subject,
            text="What is 2 + 2?",
            option_a="3",
            option_b="4",
            option_c="5",
            option_d="6",
            correct_option="B",
            created_by=self.staff,
        )


class QQuixSubscriptionPaymentTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="subscription-user",
            email="subscription@example.com",
            password="test-password",
        )
        self.client.force_login(self.user)

    @override_settings(PAYSTACK_SECRET_KEY="test-secret")
    @patch("q_quix.views.requests.post")
    def test_yearly_subscription_initializes_paystack_with_ghs_price(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {
            "status": True,
            "data": {"authorization_url": "https://paystack.example/checkout"},
        }

        response = self.client.post(
            reverse("q_quix:subscription_start"),
            {"plan": QQuixSubscription.Plan.YEARLY},
        )

        self.assertRedirects(
            response,
            "https://paystack.example/checkout",
            fetch_redirect_response=False,
        )
        self.assertEqual(post.call_args.kwargs["json"]["amount"], 31000)
        self.assertEqual(post.call_args.kwargs["json"]["currency"], "GHS")
        subscription = QQuixSubscription.objects.get(user=self.user)
        self.assertEqual(subscription.plan, QQuixSubscription.Plan.YEARLY)
        self.assertEqual(subscription.amount, Decimal("310.00"))
        self.assertEqual(subscription.status, QQuixSubscription.Status.PENDING)

    @override_settings(PAYSTACK_SECRET_KEY="test-secret")
    @patch("q_quix.views.requests.get")
    def test_verified_paystack_callback_activates_subscription(self, get):
        subscription = QQuixSubscription.objects.create(
            user=self.user,
            plan=QQuixSubscription.Plan.MONTHLY,
            amount=Decimal("31.00"),
            reference="test-monthly-subscription",
        )
        get.return_value.status_code = 200
        get.return_value.json.return_value = {
            "status": True,
            "data": {
                "status": "success",
                "reference": subscription.reference,
                "amount": 3100,
                "currency": "GHS",
            },
        }

        response = self.client.get(
            reverse("q_quix:subscription_callback"),
            {"reference": subscription.reference},
        )

        self.assertEqual(response.status_code, 302)
        subscription.refresh_from_db()
        self.assertEqual(subscription.status, QQuixSubscription.Status.ACTIVE)
        self.assertIsNotNone(subscription.starts_at)
        self.assertGreater(subscription.expires_at, subscription.starts_at)

    @override_settings(PAYSTACK_SECRET_KEY="test-secret")
    @patch("q_quix.views.requests.get")
    def test_callback_rejects_a_payment_with_the_wrong_amount(self, get):
        subscription = QQuixSubscription.objects.create(
            user=self.user,
            plan=QQuixSubscription.Plan.MONTHLY,
            amount=Decimal("31.00"),
            reference="test-invalid-subscription",
        )
        get.return_value.status_code = 200
        get.return_value.json.return_value = {
            "status": True,
            "data": {
                "status": "success",
                "reference": subscription.reference,
                "amount": 1,
                "currency": "GHS",
            },
        }

        self.client.get(
            reverse("q_quix:subscription_callback"),
            {"reference": subscription.reference},
        )

        subscription.refresh_from_db()
        self.assertEqual(subscription.status, QQuixSubscription.Status.FAILED)
        self.assertIsNone(subscription.starts_at)


class QQuixExamFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="exam-student",
            password="test-password",
        )
        self.category = ExamCategory.objects.create(
            name="Practice",
            slug="practice",
        )
        self.subject = Subject.objects.create(
            category=self.category,
            name="Mathematics",
            slug="mathematics",
        )
        self.client.force_login(self.user)

    def add_questions(self, count=3, *, subject=None, time_limit=30):
        subject = subject or self.subject
        return [
            Question.objects.create(
                subject=subject,
                text=f"What is {index} + 1?",
                option_a="Correct",
                option_b="Wrong",
                option_c="Wrong",
                option_d="Wrong",
                correct_option="A",
                is_active=True,
                time_limit_seconds=time_limit,
            )
            for index in range(count)
        ]

    def start_exam(self, category=None, subject=None):
        return self.client.post(
            reverse("q_quix:exam_start"),
            {
                "category": (category or self.category).pk,
                "subject": (subject or self.subject).pk,
            },
        )

    def test_exam_page_shows_progress_and_all_action_buttons(self):
        self.add_questions(3)
        response = self.start_exam()

        attempt = ExamAttempt.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(attempt.total_questions, 3)
        exam_page = self.client.get(
            reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        )
        self.assertEqual(exam_page.status_code, 200)
        self.assertContains(exam_page, "Question 1:")
        self.assertContains(exam_page, "Time left")
        self.assertContains(exam_page, "Seen: <strong>1</strong>")
        self.assertContains(exam_page, 'title="Seen since joining Q-Quix"')
        self.assertContains(exam_page, "Answered: <strong>0</strong>")
        self.assertContains(exam_page, "Correct: <strong>0</strong>")
        self.assertContains(exam_page, "Wrong: <strong>0</strong>")
        self.assertContains(exam_page, "Missed: <strong>0</strong>")
        self.assertContains(exam_page, "(0 timed out, 0 skipped)")
        self.assertContains(exam_page, "Points: <strong>0.00</strong>")
        self.assertNotContains(exam_page, "Total questions")
        self.assertNotContains(exam_page, "of 3")
        self.assertContains(exam_page, "Save &amp; exit")
        self.assertContains(exam_page, "Skip")
        self.assertContains(exam_page, "Submit answer")
        self.assertContains(exam_page, "dark:bg-slate-900/95")
        self.assertContains(exam_page, "dark:text-indigo-200")
        self.assertContains(exam_page, "dark:text-amber-200")
        self.assertEqual(exam_page.context["lifetime_stats"]["seen_count"], 1)
        self.assertEqual(exam_page.context["lifetime_stats"]["missed_count"], 0)
        self.assertEqual(
            exam_page.context["lifetime_stats"]["total_points"],
            Decimal("0.00"),
        )

    def test_attempt_options_are_shuffled_and_saved_with_the_question(self):
        question = self.add_questions(1)[0]
        question.option_a = "Option A"
        question.option_b = "Option B"
        question.option_c = "Option C"
        question.option_d = "Option D"
        question.correct_option = "D"
        question.save(
            update_fields=(
                "option_a",
                "option_b",
                "option_c",
                "option_d",
                "correct_option",
                "updated_at",
            )
        )
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        current = AttemptQuestion.objects.get(attempt=attempt, position=1)

        self.assertEqual(len(current.option_order), 4)
        self.assertEqual(set(current.option_order), set("ABCD"))

        current.option_order = "DCBA"
        current.save(update_fields=("option_order",))
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        exam_page = self.client.get(take_url)
        expected_options = [
            {"letter": "A", "key": "D", "text": "Option D"},
            {"letter": "B", "key": "C", "text": "Option C"},
            {"letter": "C", "key": "B", "text": "Option B"},
            {"letter": "D", "key": "A", "text": "Option A"},
        ]

        self.assertEqual(exam_page.context["options"], expected_options)
        self.assertContains(exam_page, 'value="D"')
        self.assertEqual(
            self.client.get(take_url).context["options"],
            expected_options,
        )

        self.client.post(
            take_url,
            {
                "position": "1",
                "selected_option": "D",
                "action": "answer",
            },
        )
        current.refresh_from_db()
        self.assertEqual(current.selected_option, "D")
        self.assertTrue(current.is_correct)

    def test_unpublished_question_in_saved_exam_is_hidden_and_replaced(self):
        self.add_questions(2)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        current = AttemptQuestion.objects.get(
            attempt=attempt,
            position=attempt.current_position,
        )
        unpublished_text = current.question.text
        current.question.is_active = False
        current.question.save(update_fields=("is_active", "updated_at"))
        take_url = reverse(
            "q_quix:exam_take",
            kwargs={"attempt_id": attempt.pk},
        )

        response = self.client.get(take_url)

        self.assertRedirects(
            response,
            reverse("q_quix:exam_selection"),
            fetch_redirect_response=False,
        )
        selection_page = self.client.get(reverse("q_quix:exam_selection"))
        self.assertContains(
            selection_page,
            "A question or subject in your saved exam is no longer available.",
        )
        self.assertNotContains(selection_page, unpublished_text)

        self.start_exam()
        attempt.refresh_from_db()
        replacement = AttemptQuestion.objects.get(
            attempt=attempt,
            position=attempt.current_position,
        )
        self.assertTrue(replacement.question.is_active)
        self.assertNotEqual(replacement.question.text, unpublished_text)
        exam_page = self.client.get(take_url)
        self.assertContains(exam_page, replacement.question.text)

    def test_switching_subject_assigns_option_orders_to_new_questions(self):
        self.add_questions(1)
        other_subject = Subject.objects.create(
            category=self.category,
            name="Science",
            slug="science",
        )
        self.add_questions(2, subject=other_subject)
        self.start_exam()

        response = self.start_exam(subject=other_subject)
        attempt = ExamAttempt.objects.get(user=self.user)
        switched_questions = AttemptQuestion.objects.filter(
            attempt=attempt,
            question__subject=other_subject,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(switched_questions.count(), 2)
        for answer in switched_questions:
            self.assertEqual(len(answer.option_order), 4)
            self.assertEqual(set(answer.option_order), set("ABCD"))

    def test_freezing_exam_pauses_timer_and_hides_question_until_unfrozen(self):
        self.add_questions(2)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        self.client.post(
            take_url,
            {"position": 1, "selected_option": "A", "action": "answer"},
        )
        attempt.refresh_from_db()
        current = AttemptQuestion.objects.get(
            attempt=attempt,
            position=attempt.current_position,
        )
        original_expiration = current.question_expires_at

        freeze_response = self.client.post(
            take_url,
            {"position": current.position, "action": "freeze"},
        )
        current.refresh_from_db()
        frozen_page = self.client.get(take_url)

        self.assertEqual(freeze_response.status_code, 302)
        self.assertIsNotNone(current.question_paused_at)
        self.assertEqual(current.question_expires_at, original_expiration)
        self.assertTrue(frozen_page.context["is_frozen"])
        self.assertContains(frozen_page, 'data-frozen="true"')
        self.assertNotContains(frozen_page, current.question.text)
        self.assertNotContains(frozen_page, 'name="selected_option"')
        self.assertContains(frozen_page, "Current exam progress")
        self.assertContains(frozen_page, "Correct: <strong>1</strong>")
        self.assertContains(frozen_page, "Points: <strong>3.00</strong>")
        self.assertContains(frozen_page, "Unfreeze and continue")

        current.question_paused_at = timezone.now() - timedelta(seconds=10)
        current.save(update_fields=("question_paused_at",))
        paused_expiration = current.question_expires_at
        unfreeze_response = self.client.post(
            take_url,
            {"position": current.position, "action": "unfreeze"},
        )
        current.refresh_from_db()
        resumed_page = self.client.get(take_url)

        self.assertEqual(unfreeze_response.status_code, 302)
        self.assertIsNone(current.question_paused_at)
        self.assertGreaterEqual(
            current.question_expires_at,
            paused_expiration + timedelta(seconds=9),
        )
        self.assertFalse(resumed_page.context["is_frozen"])
        self.assertContains(resumed_page, current.question.text)
        self.assertContains(resumed_page, "Freeze")

    def test_exam_page_shows_cumulative_points_after_an_answer(self):
        self.add_questions(2)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        self.client.get(take_url)

        answer_response = self.client.post(
            take_url,
            {"position": 1, "selected_option": "A", "action": "answer"},
        )
        exam_page = self.client.get(take_url)

        self.assertEqual(answer_response.status_code, 302)
        self.assertContains(exam_page, "Points: <strong>3.00</strong>")
        self.assertEqual(
            exam_page.context["lifetime_stats"]["total_points"],
            Decimal("3.00"),
        )

    def test_user_can_start_with_one_active_question(self):
        self.add_questions(1)

        response = self.start_exam()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(ExamAttempt.objects.get().total_questions, 1)

    def test_start_requires_at_least_one_active_question(self):
        response = self.start_exam()

        self.assertEqual(response.status_code, 400)
        self.assertFalse(ExamAttempt.objects.exists())
        self.assertNotIn(
            self.category.pk,
            response.context["selection_data"]["categories"],
        )
        available_subject_ids = [
            row["id"] for row in response.context["selection_data"]["subjects"]
        ]
        self.assertNotIn(
            self.subject.pk,
            available_subject_ids,
        )

    def test_subscription_is_required_before_the_question_after_the_free_limit(self):
        QQuixSubscriptionSettings.objects.create(
            free_question_limit=1,
        )
        self.add_questions(2)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse(
            "q_quix:exam_take",
            kwargs={"attempt_id": attempt.pk},
        )
        self.assertEqual(self.client.get(take_url).status_code, 200)

        answer_response = self.client.post(
            take_url,
            {
                "position": 1,
                "selected_option": "A",
                "action": "answer",
            },
        )
        current = AttemptQuestion.objects.get(
            attempt=attempt,
            position=2,
        )
        blocked_response = self.client.get(take_url)

        self.assertEqual(answer_response.status_code, 302)
        self.assertIsNone(current.question_started_at)
        self.assertRedirects(
            blocked_response,
            reverse("q_quix:subscription_plans"),
            fetch_redirect_response=False,
        )
        plans_response = self.client.get(
            reverse("q_quix:subscription_plans"),
        )
        self.assertContains(plans_response, "GH₵31.00")
        self.assertContains(plans_response, "GH₵310.00")

    def test_active_subscription_allows_questions_beyond_the_free_limit(self):
        QQuixSubscriptionSettings.objects.create(
            free_question_limit=1,
        )
        self.add_questions(2)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        first_question = AttemptQuestion.objects.get(
            attempt=attempt,
            position=1,
        )
        first_question.question_started_at = timezone.now()
        first_question.save(update_fields=("question_started_at",))
        QQuixSubscription.objects.create(
            user=self.user,
            plan=QQuixSubscription.Plan.MONTHLY,
            amount=Decimal("31.00"),
            reference="test-active-subscription",
            status=QQuixSubscription.Status.ACTIVE,
            starts_at=timezone.now() - timedelta(days=1),
            expires_at=timezone.now() + timedelta(days=29),
        )
        take_url = reverse(
            "q_quix:exam_take",
            kwargs={"attempt_id": attempt.pk},
        )

        self.client.post(
            take_url,
            {
                "position": 1,
                "selected_option": "A",
                "action": "answer",
            },
        )
        next_question_page = self.client.get(take_url)

        self.assertEqual(next_question_page.status_code, 200)
        self.assertContains(next_question_page, "Question 2:")

    def test_answered_skipped_and_timed_out_questions_are_not_reused_for_life(self):
        used_questions = self.add_questions(3)
        previous_attempt = create_attempt(self.user, self.subject)
        previous_answers = list(
            AttemptQuestion.objects.filter(
                attempt=previous_attempt,
            ).order_by("position")
        )
        previous_answers[0].status = AttemptQuestion.Status.ANSWERED
        previous_answers[0].selected_option = "A"
        previous_answers[0].answered_at = timezone.now()
        previous_answers[0].save(
            update_fields=("status", "selected_option", "answered_at")
        )
        previous_answers[1].status = AttemptQuestion.Status.SKIPPED
        previous_answers[1].save(update_fields=("status",))
        previous_answers[2].status = AttemptQuestion.Status.TIMED_OUT
        previous_answers[2].save(update_fields=("status",))
        finalize_attempt(previous_attempt)

        remaining_question = self.add_questions(1)[0]
        next_attempt = create_attempt(self.user, self.subject)

        self.assertEqual(next_attempt.total_questions, 1)
        self.assertEqual(
            AttemptQuestion.objects.get(attempt=next_attempt).question,
            remaining_question,
        )
        self.assertEqual(
            {
                answer.question_id
                for answer in AttemptQuestion.objects.filter(
                    attempt=next_attempt,
                )
            }
            & {question.pk for question in used_questions},
            set(),
        )

    def test_question_numbers_and_totals_continue_across_attempts(self):
        self.add_questions(4)
        previous_attempt = create_attempt(self.user, self.subject)
        previous_answers = list(
            AttemptQuestion.objects.filter(
                attempt=previous_attempt,
            ).order_by("position")
        )
        previous_answers[0].status = AttemptQuestion.Status.ANSWERED
        previous_answers[0].selected_option = "A"
        previous_answers[0].answered_at = timezone.now()
        previous_answers[0].save(
            update_fields=("status", "selected_option", "answered_at")
        )
        previous_answers[1].status = AttemptQuestion.Status.ANSWERED
        previous_answers[1].selected_option = "B"
        previous_answers[1].answered_at = timezone.now()
        previous_answers[1].save(
            update_fields=("status", "selected_option", "answered_at")
        )
        previous_answers[2].status = AttemptQuestion.Status.SKIPPED
        previous_answers[2].save(update_fields=("status",))
        previous_answers[3].status = AttemptQuestion.Status.TIMED_OUT
        previous_answers[3].save(update_fields=("status",))
        finalize_attempt(previous_attempt)
        self.add_questions(2)

        start_response = self.start_exam()
        attempt = ExamAttempt.objects.get(
            user=self.user,
            status=ExamAttempt.Status.IN_PROGRESS,
        )
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        first_question_page = self.client.get(take_url)

        self.assertEqual(start_response.status_code, 302)
        self.assertContains(first_question_page, "Question 5")
        self.assertEqual(
            first_question_page.context["lifetime_stats"],
            {
                "answered_count": 2,
                "correct_count": 1,
                "wrong_count": 1,
                "unanswered_count": 1,
                "skipped_count": 1,
                "seen_count": 5,
                "missed_count": 2,
                "total_points": Decimal("2.30"),
            },
        )

        self.client.post(
            take_url,
            {
                "position": "1",
                "action": "answer",
                "selected_option": "A",
            },
        )
        next_question_page = self.client.get(take_url)

        self.assertContains(next_question_page, "Question 6")
        self.assertEqual(
            next_question_page.context["lifetime_stats"],
            {
                "answered_count": 3,
                "correct_count": 2,
                "wrong_count": 1,
                "unanswered_count": 1,
                "skipped_count": 1,
                "seen_count": 6,
                "missed_count": 2,
                "total_points": Decimal("5.30"),
            },
        )

    def test_global_question_number_counts_each_prior_question_once(self):
        questions = self.add_questions(3)
        now = timezone.now()
        for _ in range(2):
            previous_attempt = ExamAttempt.objects.create(
                user=self.user,
                subject=self.subject,
                status=ExamAttempt.Status.SUBMITTED,
                total_questions=2,
            )
            AttemptQuestion.objects.bulk_create(
                [
                    AttemptQuestion(
                        attempt=previous_attempt,
                        question=question,
                        position=position,
                        status=AttemptQuestion.Status.ANSWERED,
                        selected_option="A",
                        is_correct=True,
                        question_started_at=now,
                        answered_at=now,
                    )
                    for position, question in enumerate(questions[:2], start=1)
                ]
            )

        self.start_exam()
        attempt = ExamAttempt.objects.get(
            user=self.user,
            status=ExamAttempt.Status.IN_PROGRESS,
        )
        response = self.client.get(
            reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        )

        self.assertEqual(attempt.total_questions, 1)
        self.assertEqual(response.context["question_number"], 3)
        self.assertContains(response, "Question 3")

    def test_active_attempt_resumes_same_path_at_current_question(self):
        self.add_questions(2)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})

        leave_response = self.client.post(
            take_url,
            {
                "position": "1",
                "action": "leave",
                "selected_option": "A",
            },
        )
        self.assertEqual(leave_response.status_code, 302)
        self.assertEqual(leave_response.url, reverse("q_quix:home"))
        home_page = self.client.get(reverse("q_quix:home"))
        result_url = reverse(
            "q_quix:exam_result",
            kwargs={"attempt_id": attempt.pk},
        )
        self.assertContains(home_page, "View progress and results")
        self.assertContains(home_page, result_url)

        resume_response = self.start_exam()

        self.assertEqual(resume_response.status_code, 302)
        self.assertEqual(resume_response.url, take_url)
        self.assertEqual(ExamAttempt.objects.count(), 1)
        attempt.refresh_from_db()
        self.assertEqual(attempt.subject, self.subject)
        self.assertEqual(attempt.current_position, 1)
        exam_page = self.client.get(take_url)
        self.assertContains(exam_page, 'value="A"')

    def test_home_links_to_the_latest_completed_exam_result(self):
        self.add_questions(1)
        attempt = self.complete_attempt(self.user, self.subject, 1)

        home_page = self.client.get(reverse("q_quix:home"))

        self.assertContains(home_page, "View latest exam results")
        self.assertContains(
            home_page,
            reverse(
                "q_quix:exam_result",
                kwargs={"attempt_id": attempt.pk},
            ),
        )

    def test_different_path_replaces_the_pending_question_at_the_same_position(self):
        self.add_questions(13)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})

        for position in range(1, 11):
            answer_response = self.client.post(
                take_url,
                {
                    "position": str(position),
                    "action": "answer",
                    "selected_option": "A",
                },
            )
            self.assertEqual(answer_response.status_code, 302)
        attempt.refresh_from_db()
        self.assertEqual(attempt.current_position, 11)

        leave_response = self.client.post(
            take_url,
            {
                "position": "11",
                "action": "leave",
                "selected_option": "A",
            },
        )
        self.assertEqual(leave_response.status_code, 302)

        another_category = ExamCategory.objects.create(
            name="Another category",
            slug="another-category",
        )
        another_subject = Subject.objects.create(
            category=another_category,
            name="Science",
            slug="science",
        )
        self.add_questions(2, subject=another_subject)
        resume_response = self.start_exam(another_category, another_subject)

        self.assertEqual(resume_response.status_code, 302)
        self.assertEqual(resume_response.url, take_url)
        self.assertEqual(ExamAttempt.objects.count(), 1)
        attempt.refresh_from_db()
        self.assertEqual(attempt.subject, another_subject)
        self.assertEqual(attempt.current_position, 11)
        self.assertEqual(attempt.total_questions, 12)

        current = AttemptQuestion.objects.get(
            attempt=attempt,
            position=11,
        )
        self.assertEqual(current.status, AttemptQuestion.Status.PENDING)
        self.assertEqual(current.question.subject, another_subject)
        self.assertEqual(
            AttemptQuestion.objects.filter(
                attempt=attempt,
                position__gt=11,
                question__subject=self.subject,
            ).count(),
            0,
        )
        self.assertEqual(
            AttemptQuestion.objects.filter(
                attempt=attempt,
                position__gte=11,
                question__subject=another_subject,
            ).count(),
            2,
        )
        exam_page = self.client.get(take_url)
        self.assertContains(exam_page, "Question 11")

    def test_result_url_shows_live_progress_and_returns_to_current_question(self):
        self.add_questions(3)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        result_url = reverse(
            "q_quix:exam_result",
            kwargs={"attempt_id": attempt.pk},
        )
        self.client.post(
            take_url,
            {
                "position": "1",
                "action": "answer",
                "selected_option": "A",
            },
        )
        unanswered_question = AttemptQuestion.objects.get(
            attempt=attempt,
            position=2,
        ).question

        progress_page = self.client.get(result_url)

        self.assertEqual(progress_page.status_code, 200)
        self.assertContains(progress_page, "Exam progress")
        self.assertContains(progress_page, "Continue exam")
        self.assertContains(progress_page, "Review all seen questions")
        self.assertEqual(progress_page.context["correct_count"], 1)
        self.assertNotContains(progress_page, unanswered_question.text)
        self.assertContains(self.client.get(take_url), "Question 2")

    def test_in_progress_result_ranks_answered_questions_in_all_scopes(self):
        self.add_questions(2)
        other_user = get_user_model().objects.create_user(
            username="completed-exam-student",
            password="test-password",
        )
        self.complete_attempt(other_user, self.subject, 2)

        self.start_exam()
        attempt = ExamAttempt.objects.get(user=self.user)
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        self.client.post(
            take_url,
            {
                "position": "1",
                "action": "answer",
                "selected_option": "A",
            },
        )

        result_page = self.client.get(
            reverse("q_quix:exam_result", kwargs={"attempt_id": attempt.pk})
        )

        self.assertEqual(result_page.status_code, 200)
        self.assertTrue(result_page.context["is_in_progress"])
        self.assertEqual(result_page.context["lifetime_stats"]["answered_count"], 1)
        for scope in ("subject", "category", "overall"):
            position = result_page.context["leaderboard"][scope]
            self.assertEqual(position["rank"], 2)
            self.assertEqual(position["participants"], 2)
            self.assertEqual(position["attempted_count"], 1)
        self.assertContains(result_page, "Since joining Q-Quix")
        self.assertContains(result_page, "Provisional positions")
        self.assertContains(result_page, "Current subject")
        self.assertContains(result_page, "Current category")
        self.assertContains(result_page, "Overall since joining")

    def test_completed_exam_suggests_another_active_subject(self):
        self.add_questions(1)
        suggested_category = ExamCategory.objects.create(
            name="Next category",
            slug="next-category",
        )
        suggested_subject = Subject.objects.create(
            category=suggested_category,
            name="Science",
            slug="science",
        )
        self.add_questions(1, subject=suggested_subject)
        empty_category = ExamCategory.objects.create(
            name="Empty category",
            slug="empty-category",
        )
        empty_subject = Subject.objects.create(
            category=empty_category,
            name="Unavailable subject",
            slug="unavailable-subject",
        )
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})
        self.client.post(
            take_url,
            {
                "position": "1",
                "action": "answer",
                "selected_option": "A",
            },
        )
        result_url = reverse(
            "q_quix:exam_result",
            kwargs={"attempt_id": attempt.pk},
        )

        result_page = self.client.get(result_url)

        self.assertEqual(result_page.status_code, 200)
        self.assertContains(
            result_page,
            "All questions in this subject are complete.",
        )
        self.assertContains(result_page, "Continue with another subject")
        suggested_subject_ids = {
            subject.pk for subject in result_page.context["suggested_subjects"]
        }
        self.assertIn(suggested_subject.pk, suggested_subject_ids)
        self.assertNotIn(self.subject.pk, suggested_subject_ids)
        self.assertNotIn(empty_subject.pk, suggested_subject_ids)
        self.assertContains(result_page, suggested_category.name)

        start_response = self.client.post(
            reverse("q_quix:exam_start"),
            {
                "category": suggested_category.pk,
                "subject": suggested_subject.pk,
            },
        )
        next_attempt = ExamAttempt.objects.get(
            user=self.user,
            status=ExamAttempt.Status.IN_PROGRESS,
        )
        self.assertEqual(start_response.status_code, 302)
        self.assertEqual(next_attempt.subject, suggested_subject)

    def test_timeout_reveals_answer_and_continues_to_next_question(self):
        self.add_questions(2, time_limit=30)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        current = AttemptQuestion.objects.get(
            attempt=attempt,
            position=attempt.current_position,
        )
        current.question_expires_at = timezone.now()
        current.option_order = "DCBA"
        current.save(update_fields=("question_expires_at", "option_order"))
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})

        timeout_page = self.client.get(take_url)

        self.assertEqual(timeout_page.status_code, 200)
        self.assertContains(timeout_page, "Time is up")
        self.assertEqual(
            timeout_page.context["correct_option_display"],
            {"letter": "D", "key": "A", "text": "Correct"},
        )
        self.assertContains(timeout_page, "Correct answer: D. Correct")
        current.refresh_from_db()
        self.assertEqual(current.status, AttemptQuestion.Status.TIMED_OUT)

        next_response = self.client.post(
            take_url,
            {"position": str(current.position), "action": "continue"},
        )
        attempt.refresh_from_db()
        self.assertEqual(next_response.status_code, 302)
        self.assertEqual(attempt.current_position, current.position + 1)

    def test_wrong_skipped_and_timed_out_answers_are_locked_and_reviewable(self):
        self.add_questions(3)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})

        response = self.client.post(
            take_url,
            {
                "position": "1",
                "action": "answer",
                "selected_option": "B",
            },
        )
        self.assertEqual(response.status_code, 302)
        answered_question = AttemptQuestion.objects.get(
            attempt=attempt,
            position=1,
        )
        self.assertIsNotNone(answered_question.left_at)
        response = self.client.post(
            take_url,
            {"position": "2", "action": "skip"},
        )
        self.assertEqual(response.status_code, 302)
        skipped_question = AttemptQuestion.objects.get(
            attempt=attempt,
            position=2,
        )
        self.assertIsNotNone(skipped_question.left_at)

        last_question = AttemptQuestion.objects.get(
            attempt=attempt,
            position=3,
        )
        last_question.question_expires_at = timezone.now()
        last_question.save(update_fields=("question_expires_at",))
        timeout_page = self.client.get(take_url)
        self.assertContains(timeout_page, "The answer is shown below")
        last_question.refresh_from_db()
        self.assertIsNotNone(last_question.left_at)

        response = self.client.post(
            take_url,
            {"position": "3", "action": "continue"},
        )
        self.assertEqual(response.status_code, 302)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, ExamAttempt.Status.SUBMITTED)
        self.assertEqual(attempt.correct_answers, 0)
        self.assertEqual(attempt.wrong_answers, 1)
        self.assertEqual(attempt.unanswered_questions, 1)
        self.assertEqual(attempt.skipped_questions, 1)
        self.assertEqual(attempt.final_score, Decimal("-0.70"))

        result_url = reverse("q_quix:exam_result", kwargs={"attempt_id": attempt.pk})
        result_page = self.client.get(result_url)
        self.assertEqual(result_page.status_code, 200)
        self.assertContains(result_page, "Wrong")
        self.assertContains(result_page, "Unanswered")
        self.assertContains(result_page, "Review all seen questions")
        self.assertNotContains(result_page, "Correct answer:")
        self.assertNotContains(result_page, "Edit answer")

        history_page = self.client.get(reverse("q_quix:question_history"))
        self.assertEqual(history_page.status_code, 200)
        self.assertContains(history_page, "Correct answer")
        self.assertContains(history_page, "Your answer")
        self.assertContains(history_page, "You skipped this question")
        self.assertContains(history_page, "You did not answer before time expired")

    def test_leaderboards_rank_subject_category_and_overall_cumulative_accuracy(self):
        self.add_questions(2)
        my_attempt = self.complete_attempt(self.user, self.subject, 1)
        other_user = get_user_model().objects.create_user(
            username="higher-scoring-student",
            password="test-password",
        )
        self.complete_attempt(other_user, self.subject, 2)

        positions = leaderboard_positions(my_attempt)

        for scope in ("subject", "category", "overall"):
            self.assertEqual(positions[scope]["rank"], 2)
            self.assertEqual(positions[scope]["participants"], 2)
            self.assertEqual(positions[scope]["label"], "2")

    def test_question_leaderboard_uses_each_users_points_for_that_question(self):
        question = self.add_questions(1)[0]
        timeout_user = get_user_model().objects.create_user(
            username="question-timeout",
            password="test-password",
        )
        unranked_user = get_user_model().objects.create_user(
            username="question-unattempted",
            password="test-password",
        )
        wrong_user = get_user_model().objects.create_user(
            username="question-wrong",
            password="test-password",
        )
        skipped_user = get_user_model().objects.create_user(
            username="question-skipped",
            password="test-password",
        )
        outcomes = (
            (
                self.user,
                AttemptQuestion.Status.ANSWERED,
                "A",
                True,
            ),
            (
                wrong_user,
                AttemptQuestion.Status.ANSWERED,
                "B",
                False,
            ),
            (
                timeout_user,
                AttemptQuestion.Status.TIMED_OUT,
                "",
                None,
            ),
            (
                skipped_user,
                AttemptQuestion.Status.SKIPPED,
                "",
                None,
            ),
        )
        for user, status, selected_option, is_correct in outcomes:
            attempt = ExamAttempt.objects.create(
                user=user,
                subject=self.subject,
                status=ExamAttempt.Status.SUBMITTED,
                total_questions=1,
                score_applied=True,
            )
            AttemptQuestion.objects.create(
                attempt=attempt,
                question=question,
                position=1,
                status=status,
                selected_option=selected_option,
                is_correct=is_correct,
            )

        rows = leaderboard_rows(question_id=question.pk)

        self.assertEqual(
            [row["total_points"] for row in rows],
            [
                Decimal("3.00"),
                Decimal("0.30"),
                Decimal("0.00"),
                Decimal("-1.00"),
            ],
        )
        self.assertEqual(
            [row["user_id"] for row in rows],
            [self.user.pk, timeout_user.pk, skipped_user.pk, wrong_user.pk],
        )
        self.assertNotIn(unranked_user.pk, {row["user_id"] for row in rows})
        response = self.client.get(
            reverse(
                "q_quix:question_leaderboard",
                kwargs={"question_id": question.pk},
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, question.text)
        self.assertEqual(response.context["participants"], 4)

    def test_mixed_attempt_leaderboards_use_each_questions_subject(self):
        self.add_questions(2)
        another_category = ExamCategory.objects.create(
            name="Another category",
            slug="another-category",
        )
        another_subject = Subject.objects.create(
            category=another_category,
            name="Science",
            slug="science",
        )
        self.add_questions(2, subject=another_subject)
        self.start_exam()
        attempt = ExamAttempt.objects.get()
        take_url = reverse("q_quix:exam_take", kwargs={"attempt_id": attempt.pk})

        first_answer = self.client.post(
            take_url,
            {
                "position": "1",
                "action": "answer",
                "selected_option": "A",
            },
        )
        self.assertEqual(first_answer.status_code, 302)
        self.start_exam(another_category, another_subject)
        for position, selected_option in ((2, "A"), (3, "B")):
            response = self.client.post(
                take_url,
                {
                    "position": str(position),
                    "action": "answer",
                    "selected_option": selected_option,
                },
            )
            self.assertEqual(response.status_code, 302)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, ExamAttempt.Status.SUBMITTED)
        self.assertEqual(attempt.subject, another_subject)

        other_user = get_user_model().objects.create_user(
            username="higher-scoring-science-student",
            password="test-password",
        )
        self.complete_attempt(other_user, another_subject, 2)

        positions = leaderboard_positions(attempt)

        for scope in ("subject", "category", "overall"):
            self.assertEqual(positions[scope]["rank"], 2)
            self.assertEqual(positions[scope]["participants"], 2)

    def complete_attempt(self, user, subject, correct_count):
        attempt = create_attempt(user, subject)
        answers = list(
            AttemptQuestion.objects.filter(attempt=attempt).order_by("position")
        )
        for index, answer in enumerate(answers):
            answer.selected_option = (
                answer.question.correct_option
                if index < correct_count
                else (
                    "B"
                    if answer.question.correct_option != "B"
                    else "A"
                )
            )
            answer.status = AttemptQuestion.Status.ANSWERED
            answer.answered_at = timezone.now()
            answer.save(
                update_fields=("selected_option", "status", "answered_at")
            )
        return finalize_attempt(attempt)


class QQuixPointScoringTests(TestCase):
    def test_timeout_questions_are_worth_three_tenths_of_a_point(self):
        self.assertEqual(
            calculate_attempt_score(1, 1, 1, 1),
            Decimal("2.30"),
        )

    def test_competition_ranking_ties(self):
        records = [
            {"user_id": 1, "correct_count": 0, "wrong_count": 0, "unanswered_count": 0, "skipped_count": 0, "completed_examinations": 1, "total_points": Decimal("100")},
            {"user_id": 2, "correct_count": 0, "wrong_count": 0, "unanswered_count": 0, "skipped_count": 0, "completed_examinations": 1, "total_points": Decimal("150")},
            {"user_id": 3, "correct_count": 0, "wrong_count": 0, "unanswered_count": 0, "skipped_count": 0, "completed_examinations": 1, "total_points": Decimal("75")},
        ]
        rows = __import__("q_quix.rankings", fromlist=["_rank_users"])._rank_users(records)
        self.assertEqual([row["rank"] for row in rows], [1, 2, 3])

        records[0]["total_points"] = Decimal("150")
        tie_rows = __import__("q_quix.rankings", fromlist=["_rank_users"])._rank_users(records)
        self.assertEqual([row["rank"] for row in tie_rows], [1, 2, 3])
        self.assertTrue(tie_rows[0]["has_similar_performance"])
        self.assertTrue(tie_rows[1]["has_similar_performance"])


class QQuixRankingTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user_a = user_model.objects.create_user(
            username="ranking-a",
            first_name="Ranking",
            last_name="A",
            email="private@example.com",
            password="test-password",
        )
        self.user_b = user_model.objects.create_user(
            username="ranking-b",
            first_name="Ranking",
            last_name="B",
            password="test-password",
        )
        self.category = ExamCategory.objects.create(
            name="BECE Ranking",
            slug="ranking-bece",
        )
        self.subject = Subject.objects.create(
            category=self.category,
            name="Mathematics",
            slug="mathematics",
        )

    def test_leaderboard_includes_collegebox_social_preview(self):
        response = self.client.get(reverse("q_quix:leaderboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "og:image")
        self.assertContains(response, "imagery/collegebox-preview.png")
        self.assertContains(response, 'content="1200"')
        self.assertContains(response, 'content="630"')

    def test_user_a_and_user_b_are_ranked_by_cumulative_points(self):
        self.create_completed_attempt(self.user_a, 100, 80, 20)
        self.create_completed_attempt(self.user_b, 60, 24, 16)

        rows = leaderboard_rows()

        self.assertEqual([row["user"] for row in rows], [self.user_a, self.user_b])
        self.assertEqual(rows[0]["attempted_count"], 180)
        self.assertEqual(rows[0]["unanswered_count"], 20)
        self.assertEqual(rows[0]["accuracy"], Decimal("55.56"))
        self.assertEqual(rows[0]["performance_score"], Decimal("226.00"))
        self.assertEqual(rows[1]["attempted_count"], 84)
        self.assertEqual(rows[1]["unanswered_count"], 16)
        self.assertEqual(rows[1]["accuracy"], Decimal("71.43"))
        self.assertEqual(rows[1]["performance_score"], Decimal("160.80"))

    def test_timeout_questions_are_ranked_and_accuracy_ignores_them(self):
        self.create_completed_attempt(self.user_a, 2, 1, 7)
        self.create_completed_attempt(self.user_b, 0, 0, 5)

        rows = leaderboard_rows()
        summary = user_ranking_summary(self.user_b.pk)

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["accuracy"], Decimal("66.67"))
        self.assertEqual(rows[0]["attempted_count"], 3)
        self.assertEqual(rows[1]["user"], self.user_b)
        self.assertEqual(rows[1]["accuracy"], Decimal("0.00"))
        self.assertEqual(rows[1]["total_points"], Decimal("1.50"))
        self.assertEqual(summary["overall"]["rank"], 2)
        self.assertEqual(summary["overall"]["accuracy"], Decimal("0.00"))

    def test_users_with_equal_performance_use_user_id_for_unique_ranks(self):
        self.create_completed_attempt(self.user_a, 2, 1, 0)
        self.create_completed_attempt(self.user_b, 2, 1, 0)
        third_user = get_user_model().objects.create_user(
            username="ranking-c",
            password="test-password",
        )
        self.create_completed_attempt(third_user, 1, 0, 0)

        rows = {row["user"].username: row for row in leaderboard_rows()}

        self.assertEqual(rows["ranking-a"]["rank"], 1)
        self.assertEqual(rows["ranking-b"]["rank"], 2)
        self.assertEqual(rows["ranking-c"]["rank"], 3)
        self.assertTrue(rows["ranking-a"]["has_similar_performance"])
        self.assertTrue(rows["ranking-b"]["has_similar_performance"])
        self.assertFalse(rows["ranking-c"]["has_similar_performance"])

    def test_tied_points_use_scoped_question_volume_before_time(self):
        self.create_completed_attempt(self.user_a, 1, 0, 0)
        self.create_completed_attempt(self.user_b, 1, 0, 0)
        self.set_question_time(
            ExamAttempt.objects.get(user=self.user_a),
            50,
        )
        self.set_question_time(
            ExamAttempt.objects.get(user=self.user_b),
            5,
        )
        other_category = ExamCategory.objects.create(
            name="Other Ranking",
            slug="other-ranking",
        )
        other_subject = Subject.objects.create(
            category=other_category,
            name="Science",
            slug="science",
        )
        self.create_completed_attempt(
            self.user_a,
            0,
            0,
            1,
            subject=other_subject,
        )

        rows = leaderboard_rows(subject_id=self.subject.pk)

        self.assertEqual(
            [row["user"] for row in rows],
            [self.user_b, self.user_a],
        )
        self.assertEqual(rows[0]["total_points"], rows[1]["total_points"])
        self.assertEqual(rows[0]["total_questions_seen"], 1)
        self.assertEqual(rows[1]["total_questions_seen"], 1)
        self.assertEqual(rows[0]["total_time_seconds"], Decimal("5"))
        self.assertEqual(rows[1]["total_time_seconds"], Decimal("50"))

    def test_tied_points_and_question_volume_use_shorter_total_time(self):
        first_attempt = self.create_completed_attempt(self.user_a, 1, 0, 0)
        second_attempt = self.create_completed_attempt(self.user_b, 1, 0, 0)
        self.set_question_time(first_attempt, 20)
        self.set_question_time(second_attempt, 10)

        rows = leaderboard_rows()

        self.assertEqual([row["user"] for row in rows], [self.user_b, self.user_a])
        self.assertEqual(rows[0]["total_time_seconds"], Decimal("10"))
        self.assertEqual(rows[1]["total_time_seconds"], Decimal("20"))

    def test_legacy_skips_use_attempt_end_when_no_left_time_was_saved(self):
        first_attempt = self.create_completed_attempt(self.user_a, 1, 0, 0)
        second_attempt = self.create_completed_attempt(self.user_b, 1, 0, 0)
        self.add_legacy_skipped_question(first_attempt, 30)
        self.add_legacy_skipped_question(second_attempt, 10)

        rows = leaderboard_rows()

        self.assertEqual([row["user"] for row in rows], [self.user_b, self.user_a])
        self.assertEqual(rows[0]["total_questions_seen"], 2)
        self.assertEqual(rows[0]["total_time_seconds"], Decimal("20"))
        self.assertEqual(rows[1]["total_time_seconds"], Decimal("40"))

    def test_exact_performance_ties_are_ordered_by_id_and_noted_on_leaderboard(self):
        first_attempt = self.create_completed_attempt(self.user_a, 1, 0, 0)
        second_attempt = self.create_completed_attempt(self.user_b, 1, 0, 0)
        ended_at = timezone.now()
        self.set_question_time(first_attempt, 10, ended_at=ended_at)
        self.set_question_time(second_attempt, 10, ended_at=ended_at)

        rows = leaderboard_rows()

        self.assertEqual(
            [row["user_id"] for row in rows],
            sorted((self.user_a.pk, self.user_b.pk)),
        )
        self.assertEqual([row["rank"] for row in rows], [1, 2])
        self.assertTrue(all(row["has_similar_performance"] for row in rows))

        self.client.force_login(self.user_a)
        response = self.client.get(reverse("q_quix:leaderboard"))

        self.assertContains(response, "You are not in this position alone")
        self.assertContains(response, "Questions in scope")
        self.assertContains(response, "Time in scope")
        self.assertContains(response, f"ID: {self.user_a.pk}")

    def test_more_cumulative_points_rank_higher(self):
        self.create_completed_attempt(self.user_a, 100, 100, 0)
        self.create_completed_attempt(self.user_b, 120, 120, 0)

        rows = leaderboard_rows()

        self.assertEqual(rows[0]["user"], self.user_b)
        self.assertEqual(rows[0]["performance_score"], Decimal("240.00"))
        self.assertEqual(rows[1]["performance_score"], Decimal("200.00"))

    def test_dashboard_aggregates_multiple_subjects_under_one_category(self):
        science = Subject.objects.create(
            category=self.category,
            name="Science",
            slug="science",
        )
        self.create_completed_attempt(self.user_a, 2, 0, 0, subject=self.subject)
        self.create_completed_attempt(self.user_a, 1, 0, 0, subject=science)

        summary = user_ranking_summary(self.user_a.pk)

        self.assertEqual(len(summary["categories"]), 1)
        category_row = summary["categories"][0]
        self.assertEqual(category_row["category"], self.category)
        self.assertEqual(category_row["correct_count"], 3)
        self.assertEqual(category_row["total_points"], Decimal("9.00"))
        self.assertEqual(len(summary["subjects"]), 2)

        self.client.force_login(self.user_a)
        dashboard = self.client.get(reverse("q_quix:dashboard"))

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(len(dashboard.context["rankings"]["categories"]), 1)
        self.assertEqual(
            dashboard.context["rankings"]["categories"][0]["category"],
            self.category,
        )

    def test_leaderboards_are_scoped_to_category_and_subject(self):
        other_category = ExamCategory.objects.create(
            name="WASSCE Ranking",
            slug="ranking-wassce",
        )
        other_subject = Subject.objects.create(
            category=other_category,
            name="Biology",
            slug="biology",
        )
        user_a_math = self.create_completed_attempt(
            self.user_a,
            2,
            0,
            0,
            subject=self.subject,
        )
        user_b_math = self.create_completed_attempt(
            self.user_b,
            1,
            1,
            0,
            subject=self.subject,
        )
        user_b_biology = self.create_completed_attempt(
            self.user_b,
            3,
            0,
            0,
            subject=other_subject,
        )
        self.set_attempt_question_times(user_a_math, [5, 10])
        self.set_attempt_question_times(user_b_math, [8, 7])
        self.set_attempt_question_times(user_b_biology, [2, 3, 4])

        bece_rows = leaderboard_rows(category_id=self.category.pk)
        maths_rows = leaderboard_rows(subject_id=self.subject.pk)
        biology_rows = leaderboard_rows(subject_id=other_subject.pk)
        overall_rows = leaderboard_rows()
        summary = user_ranking_summary(self.user_b.pk)

        self.assertEqual([row["user"] for row in bece_rows], [self.user_a, self.user_b])
        self.assertEqual([row["user"] for row in maths_rows], [self.user_a, self.user_b])
        self.assertEqual([row["user"] for row in biology_rows], [self.user_b])
        scoped_bece = {row["user_id"]: row for row in bece_rows}
        scoped_maths = {row["user_id"]: row for row in maths_rows}
        scoped_biology = {row["user_id"]: row for row in biology_rows}
        scoped_overall = {row["user_id"]: row for row in overall_rows}
        for rows in (scoped_bece, scoped_maths):
            self.assertEqual(rows[self.user_a.pk]["total_questions_seen"], 2)
            self.assertEqual(rows[self.user_a.pk]["total_time_seconds"], Decimal("15"))
            self.assertEqual(rows[self.user_b.pk]["total_questions_seen"], 2)
            self.assertEqual(rows[self.user_b.pk]["total_time_seconds"], Decimal("15"))
        self.assertEqual(scoped_biology[self.user_b.pk]["total_questions_seen"], 3)
        self.assertEqual(scoped_biology[self.user_b.pk]["total_time_seconds"], Decimal("9"))
        self.assertEqual(scoped_overall[self.user_a.pk]["total_questions_seen"], 2)
        self.assertEqual(scoped_overall[self.user_a.pk]["total_time_seconds"], Decimal("15"))
        self.assertEqual(scoped_overall[self.user_b.pk]["total_questions_seen"], 5)
        self.assertEqual(scoped_overall[self.user_b.pk]["total_time_seconds"], Decimal("24"))
        self.assertEqual(scoped_biology[self.user_b.pk]["completed_examinations"], 1)
        self.assertEqual(scoped_overall[self.user_b.pk]["completed_examinations"], 2)
        self.assertEqual(scoped_biology[self.user_b.pk]["correct_count"], 3)
        self.assertEqual(scoped_biology[self.user_b.pk]["attempted_count"], 3)
        self.assertEqual(
            {(row["category"].slug, row["subject"].slug) for row in summary["subjects"]},
            {("ranking-bece", "mathematics"), ("ranking-wassce", "biology")},
        )
        category_positions = {
            row["category"].slug: row
            for row in summary["categories"]
        }
        self.assertEqual(category_positions["ranking-bece"]["rank"], 2)
        self.assertEqual(category_positions["ranking-wassce"]["rank"], 1)
        self.client.force_login(self.user_b)
        dashboard = self.client.get(reverse("q_quix:dashboard"))
        category_page = self.client.get(
            reverse(
                "q_quix:category_leaderboard",
                kwargs={"category_slug": self.category.slug},
            )
        )
        subject_page = self.client.get(
            reverse(
                "q_quix:subject_leaderboard",
                kwargs={
                    "category_slug": other_category.slug,
                    "subject_slug": other_subject.slug,
                },
            )
        )

        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "Overall position")
        visible_dashboard_text = " ".join(
            strip_tags(dashboard.content.decode()).split()
        )
        self.assertEqual(visible_dashboard_text.count("BECE"), 1)
        self.assertContains(dashboard, "Category rank 2")
        self.assertContains(dashboard, "Category rank 1")
        self.assertContains(dashboard, "Subject and paper positions")
        self.assertEqual(category_page.status_code, 200)
        self.assertContains(category_page, self.user_a.username)
        self.assertEqual(subject_page.status_code, 200)
        self.assertContains(subject_page, self.user_b.username)

    def test_answer_in_unfinished_exam_immediately_updates_all_leaderboards(self):
        rival = get_user_model().objects.create_user(
            username="ranking-rival",
            password="test-password",
        )
        self.create_completed_attempt(rival, 1, 0, 0)
        question = Question.objects.create(
            subject=self.subject,
            text="Live ranking question",
            option_a="Correct",
            option_b="Wrong",
            option_c="Other",
            option_d="Other",
            correct_option="A",
            is_active=True,
        )
        attempt = ExamAttempt.objects.create(
            user=self.user_a,
            subject=self.subject,
            total_questions=1,
        )
        AttemptQuestion.objects.create(
            attempt=attempt,
            question=question,
            position=1,
            status=AttemptQuestion.Status.ANSWERED,
            selected_option="A",
            is_correct=True,
        )

        overall = leaderboard_rows()
        category = leaderboard_rows(category_id=self.category.pk)
        subject = leaderboard_rows(subject_id=self.subject.pk)
        for rows in (overall, category, subject):
            self.assertEqual(rows[0]["user"], self.user_a)
            self.assertEqual(rows[0]["total_points"], Decimal("3.00"))

        self.client.force_login(self.user_a)
        response = self.client.get(reverse("q_quix:leaderboard"))
        self.assertContains(response, "ranking-a")
        self.assertContains(response, "3.00")

    def test_skip_and_timeout_are_ranked_before_exam_completion(self):
        timeout_question, skipped_question = Question.objects.bulk_create(
            [
                Question(
                    subject=self.subject,
                    text="Unanswered live ranking question",
                    option_a="Correct",
                    option_b="Wrong",
                    option_c="Other",
                    option_d="Other",
                    correct_option="A",
                    is_active=True,
                ),
                Question(
                    subject=self.subject,
                    text="Skipped live ranking question",
                    option_a="Correct",
                    option_b="Wrong",
                    option_c="Other",
                    option_d="Other",
                    correct_option="A",
                    is_active=True,
                ),
            ]
        )
        attempt = ExamAttempt.objects.create(
            user=self.user_a,
            subject=self.subject,
            total_questions=2,
        )
        AttemptQuestion.objects.create(
            attempt=attempt,
            question=timeout_question,
            position=1,
            status=AttemptQuestion.Status.TIMED_OUT,
        )
        AttemptQuestion.objects.create(
            attempt=attempt,
            question=skipped_question,
            position=2,
            status=AttemptQuestion.Status.SKIPPED,
        )

        for rows in (
            leaderboard_rows(),
            leaderboard_rows(category_id=self.category.pk),
            leaderboard_rows(subject_id=self.subject.pk),
        ):
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["total_points"], Decimal("0.30"))
            self.assertEqual(rows[0]["unanswered_count"], 1)
            self.assertEqual(rows[0]["skipped_count"], 1)

    def test_performance_score_uses_the_point_formula(self):
        score = calculate_performance_score(75, 25)

        self.assertEqual(score["performance_score"], Decimal("200.00"))

    def test_uploaded_profile_picture_is_shown_on_public_q_quix_pages(self):
        self.create_completed_attempt(self.user_a, 1, 0, 0)
        image_buffer = BytesIO()
        Image.new("RGB", (2, 2), color="indigo").save(image_buffer, format="PNG")

        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            self.client.force_login(self.user_a)
            dashboard = self.client.get(reverse("q_quix:dashboard"))
            self.assertContains(dashboard, "This picture is public")
            response = self.client.post(
                reverse("q_quix:dashboard"),
                {
                    "profile_picture": SimpleUploadedFile(
                        "avatar.png",
                        image_buffer.getvalue(),
                        content_type="image/png",
                    )
                },
            )
            profile = QQuixProfile.objects.get(user=self.user_a)
            image_url = profile.profile_picture.url

            self.assertEqual(response.status_code, 302)
            leaderboard = self.client.get(reverse("q_quix:leaderboard"))
            public_profile = self.client.get(
                reverse("q_quix:public_profile", kwargs={"user_id": self.user_a.pk})
            )

        self.assertContains(leaderboard, image_url)
        self.assertContains(public_profile, image_url)
        self.assertNotContains(public_profile, self.user_a.email)

    def test_resubmitting_a_completed_attempt_does_not_count_it_twice(self):
        attempt = self.create_completed_attempt(self.user_a, 2, 1, 1)
        submitted_at = attempt.submitted_at

        duplicate = finalize_attempt(attempt)

        self.assertEqual(ExamAttempt.objects.filter(user=self.user_a).count(), 1)
        self.assertEqual(AttemptQuestion.objects.filter(attempt=attempt).count(), 4)
        self.assertEqual(duplicate.submitted_at, submitted_at)
        self.assertEqual(
            leaderboard_rows()[0]["attempted_count"],
            3,
        )

    def create_completed_attempt(self, user, correct, wrong, unanswered, *, subject=None):
        subject = subject or self.subject
        attempt = ExamAttempt.objects.create(
            user=user,
            subject=subject,
            total_questions=correct + wrong + unanswered,
        )
        questions = Question.objects.bulk_create(
            [
                Question(
                    subject=subject,
                    text=f"Ranking question {index}",
                    option_a="Correct",
                    option_b="Wrong",
                    option_c="Other",
                    option_d="Other",
                    correct_option="A",
                    is_active=True,
                )
                for index in range(correct + wrong + unanswered)
            ]
        )
        answers = []
        for position, question in enumerate(questions, start=1):
            if position <= correct:
                status = AttemptQuestion.Status.ANSWERED
                selected_option = "A"
            elif position <= correct + wrong:
                status = AttemptQuestion.Status.ANSWERED
                selected_option = "B"
            else:
                status = AttemptQuestion.Status.PENDING
                selected_option = ""
            answers.append(
                AttemptQuestion(
                    attempt=attempt,
                    question=question,
                    position=position,
                    status=status,
                    selected_option=selected_option,
                )
            )
        AttemptQuestion.objects.bulk_create(answers)
        return finalize_attempt(attempt)

    def set_question_time(self, attempt, seconds, *, ended_at=None):
        self.set_attempt_question_times(
            attempt,
            [seconds],
            ended_at=ended_at,
        )

    def set_attempt_question_times(self, attempt, seconds_list, *, ended_at=None):
        ended_at = ended_at or timezone.now()
        question_attempts = AttemptQuestion.objects.filter(
            attempt=attempt,
        ).order_by("position")
        for question_attempt, seconds in zip(question_attempts, seconds_list):
            question_attempt.question_started_at = ended_at - timedelta(
                seconds=seconds,
            )
            question_attempt.question_expires_at = ended_at + timedelta(
                seconds=question_attempt.time_limit_seconds - seconds,
            )
            question_attempt.left_at = ended_at
            question_attempt.answered_at = (
                ended_at
                if question_attempt.status == AttemptQuestion.Status.ANSWERED
                else None
            )
            question_attempt.save(
                update_fields=(
                    "question_started_at",
                    "question_expires_at",
                    "left_at",
                    "answered_at",
                )
            )

    def add_legacy_skipped_question(self, attempt, seconds):
        ended_at = timezone.now()
        answered_question = AttemptQuestion.objects.get(
            attempt=attempt,
            position=1,
        )
        answered_question.question_started_at = ended_at - timedelta(
            seconds=seconds + 10,
        )
        answered_question.question_expires_at = (
            answered_question.question_started_at
            + timedelta(seconds=answered_question.time_limit_seconds)
        )
        answered_question.answered_at = ended_at - timedelta(seconds=seconds)
        answered_question.save(
            update_fields=(
                "question_started_at",
                "question_expires_at",
                "answered_at",
            )
        )

        skipped_question = Question.objects.create(
            subject=attempt.subject,
            text=f"Legacy skipped question for {attempt.user_id}",
            option_a="Correct",
            option_b="Wrong",
            option_c="Other",
            option_d="Other",
            correct_option="A",
            is_active=True,
        )
        skipped_started_at = ended_at - timedelta(seconds=seconds)
        AttemptQuestion.objects.create(
            attempt=attempt,
            question=skipped_question,
            position=2,
            status=AttemptQuestion.Status.SKIPPED,
            question_started_at=skipped_started_at,
            question_expires_at=skipped_started_at + timedelta(seconds=60),
        )
        attempt.submitted_at = ended_at
        attempt.total_questions = 2
        attempt.save(update_fields=("submitted_at", "total_questions"))


class QQuixQuestionHistoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="history-student",
            password="test-password",
        )
        self.category = ExamCategory.objects.create(
            name="History Practice",
            slug="history-practice",
        )
        self.subject = Subject.objects.create(
            category=self.category,
            name="Science",
            slug="science",
        )
        self.client.force_login(self.user)

    def test_history_is_newest_first_and_loads_twenty_then_remaining_items(self):
        self.create_history(self.user, 25)
        other_user = get_user_model().objects.create_user(
            username="another-history-student",
            password="test-password",
        )
        self.create_history(other_user, 1, prefix="Private history")

        url = reverse("q_quix:question_history")
        first_page = self.client.get(url)
        first_items = first_page.context["question_items"]

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(len(first_items), 20)
        self.assertEqual(first_items[0].question.text, "History question 24")
        self.assertEqual(first_items[-1].question.text, "History question 5")
        self.assertEqual(first_items[0].question_number, 25)
        self.assertEqual(first_items[-1].question_number, 6)
        self.assertContains(first_page, "Question 25")
        self.assertContains(first_page, "Question 6")
        self.assertNotContains(first_page, "Private history")

        second_page = self.client.get(url, {"page": 2, "partial": "1"})
        second_data = second_page.json()

        self.assertEqual(second_page.status_code, 200)
        self.assertEqual(second_data["item_count"], 5)
        self.assertFalse(second_data["has_next"])
        self.assertIn("History question 4", second_data["html"])
        self.assertIn("History question 0", second_data["html"])
        self.assertIn("Question 5", second_data["html"])
        self.assertIn("Question 1", second_data["html"])
        self.assertNotIn("Private history", second_data["html"])

    def test_history_question_numbers_continue_from_previous_attempts(self):
        self.create_history(self.user, 3, prefix="First exam question")
        self.create_history(self.user, 2, prefix="Second exam question")

        response = self.client.get(reverse("q_quix:question_history"))
        question_numbers = {
            item.question.text: item.question_number
            for item in response.context["question_items"]
        }

        self.assertEqual(question_numbers["First exam question 0"], 1)
        self.assertEqual(question_numbers["First exam question 2"], 3)
        self.assertEqual(question_numbers["Second exam question 0"], 4)
        self.assertEqual(question_numbers["Second exam question 1"], 5)

    def test_history_shows_only_the_latest_attempt_for_each_question(self):
        question = Question.objects.create(
            subject=self.subject,
            text="A question answered more than once",
            option_a="Correct",
            option_b="Incorrect",
            option_c="Other",
            option_d="Last",
            correct_option="A",
            is_active=True,
        )
        older_time = timezone.now() - timedelta(days=1)
        latest_time = timezone.now()
        older_attempt = ExamAttempt.objects.create(
            user=self.user,
            subject=self.subject,
            status=ExamAttempt.Status.SUBMITTED,
            total_questions=1,
        )
        latest_attempt = ExamAttempt.objects.create(
            user=self.user,
            subject=self.subject,
            status=ExamAttempt.Status.SUBMITTED,
            total_questions=1,
        )
        AttemptQuestion.objects.create(
            attempt=older_attempt,
            question=question,
            position=1,
            status=AttemptQuestion.Status.ANSWERED,
            question_started_at=older_time,
            answered_at=older_time + timedelta(seconds=1),
            selected_option="A",
            is_correct=True,
        )
        AttemptQuestion.objects.create(
            attempt=latest_attempt,
            question=question,
            position=1,
            status=AttemptQuestion.Status.ANSWERED,
            question_started_at=latest_time,
            answered_at=latest_time + timedelta(seconds=1),
            selected_option="B",
            is_correct=False,
        )

        response = self.client.get(reverse("q_quix:question_history"))
        item = response.context["question_items"][0]

        self.assertEqual(response.context["page_obj"].paginator.count, 1)
        self.assertEqual(len(response.context["question_items"]), 1)
        self.assertEqual(item.selected_option, "B")
        self.assertFalse(item.is_correct)

    def test_history_displays_the_saved_option_order_for_that_attempt(self):
        question = Question.objects.create(
            subject=self.subject,
            text="A question with shuffled choices",
            option_a="Original A",
            option_b="Original B",
            option_c="Original C",
            option_d="Original D",
            correct_option="B",
            is_active=True,
        )
        attempt = ExamAttempt.objects.create(
            user=self.user,
            subject=self.subject,
            status=ExamAttempt.Status.SUBMITTED,
            total_questions=1,
        )
        AttemptQuestion.objects.create(
            attempt=attempt,
            question=question,
            position=1,
            option_order="DCBA",
            status=AttemptQuestion.Status.ANSWERED,
            selected_option="B",
            is_correct=True,
            question_started_at=timezone.now(),
            answered_at=timezone.now(),
        )

        response = self.client.get(reverse("q_quix:question_history"))
        item = response.context["question_items"][0]

        self.assertEqual(
            [
                (option["letter"], option["text"])
                for option in item.option_rows
            ],
            [
                ("A", "Original D"),
                ("B", "Original C"),
                ("C", "Original B"),
                ("D", "Original A"),
            ],
        )
        self.assertTrue(item.option_rows[2]["is_correct"])
        self.assertTrue(item.option_rows[2]["is_selected"])

    def test_learning_resource_uses_valid_url_or_safe_google_search(self):
        question = Question.objects.create(
            subject=self.subject,
            text="Which organelle produces energy in a cell?",
            option_a="Mitochondrion",
            option_b="Nucleus",
            option_c="Ribosome",
            option_d="Cell wall",
            correct_option="A",
            learning_url="https://learn.example.org/cellular-energy",
        )

        self.assertEqual(
            question.learning_resource_url,
            "https://learn.example.org/cellular-energy",
        )

        question.learning_url = ""
        question.save(update_fields=("learning_url",))
        fallback_url = question.learning_resource_url
        parsed_url = urlparse(fallback_url)
        search_query = parse_qs(parsed_url.query)["q"][0]

        self.assertEqual(parsed_url.scheme, "https")
        self.assertEqual(parsed_url.netloc, "www.google.com")
        self.assertIn(question.text, search_query)
        self.assertIn(self.subject.name, search_query)
        self.assertIn(self.category.name, search_query)
        self.assertIn("concept explanation educational resource", search_query)

        question.learning_url = "javascript:alert(1)"
        self.assertTrue(
            question.learning_resource_url.startswith(
                "https://www.google.com/search?"
            )
        )
        question.text = " \n "
        self.assertEqual(question.learning_resource_url, "")

    def test_history_shows_a_learning_link_for_each_question(self):
        questions = self.create_history(self.user, 2)
        questions[0].learning_url = "https://learn.example.org/first-question"
        questions[0].save(update_fields=("learning_url",))

        response = self.client.get(reverse("q_quix:question_history"))
        rendered = response.content.decode()

        self.assertEqual(
            rendered.count('aria-label="Explore this question further'),
            2,
        )
        self.assertIn(
            'href="https://learn.example.org/first-question"',
            rendered,
        )
        fallback_url = questions[1].learning_resource_url
        self.assertIn(f'href="{fallback_url}"', rendered)
        self.assertEqual(rendered.count('target="_blank"'), 2)
        self.assertEqual(
            rendered.count('rel="noopener noreferrer"'),
            2,
        )

    def test_learning_links_work_for_all_shared_exam_categories(self):
        categories = (
            ("bece", "BECE"),
            ("wassce", "WASSCE"),
            ("teacher-licensure", "Teacher Licensure Examination"),
            ("current-affairs", "Current Affairs"),
        )
        for slug, name in categories:
            category, _ = ExamCategory.objects.get_or_create(
                slug=slug,
                defaults={"name": name},
            )
            subject = Subject.objects.create(
                category=category,
                name="Learning Link Science",
                slug="learning-link-science",
            )
            self.create_history(
                self.user,
                1,
                prefix=f"{slug} learning question",
                subject=subject,
            )

        response = self.client.get(reverse("q_quix:question_history"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.content.decode().count(
                'aria-label="Explore this question further'
            ),
            len(categories),
        )
        for slug, _ in categories:
            category = ExamCategory.objects.get(slug=slug)
            self.assertContains(response, category.name)

    def test_seen_questions_are_not_selected_for_another_attempt(self):
        seen_questions = self.create_history(self.user, 3)
        unused_question = Question.objects.create(
            subject=self.subject,
            text="A question not yet seen",
            option_a="Correct",
            option_b="Wrong",
            option_c="Other",
            option_d="Other",
            correct_option="A",
            is_active=True,
        )

        next_attempt = create_attempt(self.user, self.subject)
        selected_ids = set(
            AttemptQuestion.objects.filter(
                attempt=next_attempt,
            ).values_list("question_id", flat=True)
        )

        self.assertEqual(selected_ids, {unused_question.pk})
        self.assertTrue(
            set(question.pk for question in seen_questions).isdisjoint(selected_ids)
        )

    def test_history_requires_login_and_includes_skipped_and_timed_out_questions(self):
        self.create_history(self.user, 3)
        url = reverse("q_quix:question_history")
        page = self.client.get(url)

        self.assertContains(page, "You skipped this question")
        self.assertContains(page, "You did not answer before time expired")
        self.assertContains(page, "Correct answer")
        self.assertContains(
            page,
            reverse(
                "q_quix:question_leaderboard",
                args=(page.context["question_items"][0].question.pk,),
            ),
        )

        self.client.logout()
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)

    def test_history_can_be_filtered_by_categories_in_the_users_history(self):
        other_category = ExamCategory.objects.create(
            name="Other Practice",
            slug="other-practice",
        )
        other_subject = Subject.objects.create(
            category=other_category,
            name="Biology",
            slug="biology",
        )
        unattempted_category = ExamCategory.objects.create(
            name="Unattempted Practice",
            slug="unattempted-practice",
        )
        self.create_history(self.user, 2)
        self.create_history(
            self.user,
            2,
            prefix="Other history question",
            subject=other_subject,
        )

        url = reverse("q_quix:question_history")
        response = self.client.get(url, {"category": other_category.slug})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].paginator.count, 2)
        self.assertEqual(response.context["selected_category"], other_category.slug)
        self.assertContains(response, "Other Practice")
        self.assertNotContains(response, "History question")
        self.assertNotContains(response, unattempted_category.name)
        self.assertContains(response, 'data-category="history-practice"')
        self.assertContains(response, 'data-category="other-practice"')
        self.assertEqual(
            set(response.context["categories"]),
            {self.category, other_category},
        )

        partial_response = self.client.get(
            url,
            {"category": other_category.slug, "partial": "1"},
        )
        partial_data = partial_response.json()
        self.assertEqual(partial_data["total_count"], 2)
        self.assertIn("Biology", partial_data["html"])
        self.assertNotIn("Science", partial_data["html"])

    def test_history_can_be_filtered_by_subject_with_or_without_category(self):
        math_subject = Subject.objects.create(
            category=self.category,
            name="Mathematics",
            slug="mathematics",
        )
        unattempted_subject = Subject.objects.create(
            category=self.category,
            name="Unattempted",
            slug="unattempted",
        )
        self.create_history(self.user, 1)
        self.create_history(
            self.user,
            21,
            prefix="Math history question",
            subject=math_subject,
        )
        url = reverse("q_quix:question_history")

        response = self.client.get(
            url,
            {
                "category": self.category.slug,
                "subject": str(math_subject.pk),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].paginator.count, 21)
        self.assertEqual(response.context["selected_category"], self.category.slug)
        self.assertEqual(response.context["selected_subject"], math_subject.pk)
        self.assertContains(response, "Math history question")
        self.assertNotContains(response, "History question 0")
        self.assertContains(
            response,
            f"category={self.category.slug}&amp;subject={math_subject.pk}&amp;page=2",
        )
        self.assertEqual(
            set(response.context["subjects"]),
            {self.subject, math_subject},
        )
        self.assertNotIn(unattempted_subject, response.context["subjects"])

        subject_only_response = self.client.get(
            url,
            {"subject": str(math_subject.pk)},
        )
        self.assertEqual(
            subject_only_response.context["page_obj"].paginator.count,
            21,
        )

        partial_response = self.client.get(
            url,
            {
                "category": self.category.slug,
                "subject": str(math_subject.pk),
                "partial": "1",
            },
        )
        self.assertEqual(partial_response.json()["total_count"], 21)
        second_page = self.client.get(
            url,
            {
                "category": self.category.slug,
                "subject": str(math_subject.pk),
                "page": "2",
                "partial": "1",
            },
        )
        self.assertEqual(second_page.json()["item_count"], 1)
        self.assertIn("Math history question 0", second_page.json()["html"])

    def create_history(
        self,
        user,
        count,
        *,
        prefix="History question",
        subject=None,
    ):
        subject = subject or self.subject
        now = timezone.now()
        attempt = ExamAttempt.objects.create(
            user=user,
            subject=subject,
            status=ExamAttempt.Status.SUBMITTED,
            total_questions=count,
            submitted_at=now,
        )
        questions = Question.objects.bulk_create(
            [
                Question(
                    subject=subject,
                    text=f"{prefix} {index}",
                    option_a="Correct choice",
                    option_b="Incorrect choice",
                    option_c="Another choice",
                    option_d="Last choice",
                    correct_option="A",
                    is_active=True,
                )
                for index in range(count)
            ]
        )
        answers = []
        for index, question in enumerate(questions):
            event_time = now - timedelta(minutes=count - index)
            if index == 0:
                status = AttemptQuestion.Status.SKIPPED
            elif index == 1:
                status = AttemptQuestion.Status.TIMED_OUT
            else:
                status = AttemptQuestion.Status.ANSWERED
            answers.append(
                AttemptQuestion(
                    attempt=attempt,
                    question=question,
                    position=index + 1,
                    question_started_at=event_time,
                    answered_at=(
                        event_time + timedelta(seconds=1)
                        if status == AttemptQuestion.Status.ANSWERED
                        else None
                    ),
                    status=status,
                    selected_option=(
                        "B" if status == AttemptQuestion.Status.ANSWERED else ""
                    ),
                    is_correct=(
                        False if status == AttemptQuestion.Status.ANSWERED else None
                    ),
                )
            )
        AttemptQuestion.objects.bulk_create(answers)
        return questions
