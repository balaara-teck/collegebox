from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .exam_engine import (
    InsufficientQuestions,
    create_attempt,
    finalize_attempt,
)
from .forms import ExamSelectionForm, QuestionForm
from .models import (
    AttemptQuestion,
    ExamAttempt,
    ExamCategory,
    Question,
    Subject,
)


class QQuixCatalogueMigrationTests(TestCase):
    def test_legacy_seeded_categories_and_subjects_are_not_present(self):
        self.assertFalse(ExamCategory.objects.exists())
        self.assertFalse(Subject.objects.exists())
        self.assertFalse(Question.objects.exists())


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

    def test_questions_require_a_subject(self):
        form = QuestionForm(
            data={
                "text": "Which option is correct?",
                "option_a": "A",
                "option_b": "B",
                "option_c": "C",
                "option_d": "D",
                "correct_option": "A",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("subject", form.errors)

    def test_option_e_is_optional_unless_it_is_the_answer(self):
        question = Question(
            subject=self.subject,
            text="Which option is correct?",
            option_a="A",
            option_b="B",
            option_c="C",
            option_d="D",
            correct_option="D",
        )
        question.full_clean()

        question.correct_option = "E"
        with self.assertRaises(ValidationError) as raised:
            question.full_clean()
        self.assertIn("option_e", raised.exception.message_dict)

    def test_exam_selection_rejects_subject_from_another_category(self):
        other_category = ExamCategory.objects.create(
            name="Other category",
            slug="other-category",
        )
        other_subject = Subject.objects.create(
            category=other_category,
            name="Other subject",
            slug="other-subject",
        )
        form = ExamSelectionForm(
            data={
                "category": self.category.pk,
                "subject": other_subject.pk,
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("subject", form.errors)

    def test_q_quix_home_lists_staff_created_categories_and_subjects(self):
        response = self.client.get(reverse("q_quix:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.category.name)
        subject_rows = response.context["selection_data"]["subjects"]
        self.assertEqual(
            subject_rows,
            [{"id": self.subject.pk, "category_id": self.category.pk}],
        )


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
            },
        )
        self.assertEqual(question_response.status_code, 302)
        question = Question.objects.get()
        self.assertEqual(question.subject, subject)
        self.assertEqual(question.created_by, self.staff)
        self.assertFalse(question.is_active)

    def test_staff_share_dashboard_and_can_see_content_creators(self):
        other_staff = get_user_model().objects.create_user(
            username="another-staff",
            password="test-password",
            is_staff=True,
        )
        self.category.created_by = other_staff
        self.category.save(update_fields=("created_by",))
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

    def test_staff_pages_render_and_preview_answer_is_protected(self):
        for url in (
            reverse("q_quix:staff_dashboard"),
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

    def add_questions(self, count=10, *, active=True):
        return [
            Question.objects.create(
                subject=self.subject,
                text=f"What is {index} + 1?",
                option_a="Correct",
                option_b="Wrong",
                option_c="Wrong",
                option_d="Wrong",
                correct_option="A",
                is_active=active,
            )
            for index in range(count)
        ]

    def test_exam_is_blocked_until_subject_has_ten_active_questions(self):
        self.add_questions(9)
        response = self.client.post(
            reverse("q_quix:exam_start"),
            {
                "category": self.category.pk,
                "subject": self.subject.pk,
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(ExamAttempt.objects.exists())
        self.assertContains(
            response,
            "At least 10 are needed",
            status_code=400,
        )

    def test_user_can_start_and_complete_ten_question_exam(self):
        self.add_questions()
        response = self.client.post(
            reverse("q_quix:exam_start"),
            {
                "category": self.category.pk,
                "subject": self.subject.pk,
            },
        )

        attempt = ExamAttempt.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(attempt.subject, self.subject)
        self.assertEqual(attempt.attempt_questions.count(), 10)

        take_url = reverse(
            "q_quix:exam_take",
            kwargs={"attempt_id": attempt.pk},
        )
        exam_page = self.client.get(take_url)
        self.assertEqual(exam_page.status_code, 200)
        self.assertContains(exam_page, "Question 1 of 10")

        first_question = attempt.attempt_questions.get(position=1)
        answer_response = self.client.post(
            f"{take_url}?q=1",
            {"selected_option": "A", "action": "next"},
        )
        first_question.refresh_from_db()
        self.assertEqual(answer_response.status_code, 302)
        self.assertEqual(first_question.selected_option, "A")

        submit_response = self.client.post(
            f"{take_url}?q=10",
            {"action": "submit", "selected_option": "B"},
        )
        attempt.refresh_from_db()
        self.assertEqual(submit_response.status_code, 302)
        self.assertEqual(attempt.status, ExamAttempt.Status.SUBMITTED)
        self.assertEqual(attempt.correct_answers, 1)
        self.assertEqual(attempt.wrong_answers, 1)
        self.assertEqual(attempt.unanswered_questions, 8)
        result_response = self.client.get(
            reverse(
                "q_quix:exam_result",
                kwargs={"attempt_id": attempt.pk},
            )
        )
        self.assertEqual(result_response.status_code, 200)
        self.assertContains(result_response, "Review answers")

    def test_exam_engine_uses_only_active_questions(self):
        self.add_questions(10, active=False)

        with self.assertRaises(InsufficientQuestions) as raised:
            create_attempt(self.user, self.subject)
        self.assertEqual(raised.exception.available, 0)
        self.assertFalse(ExamAttempt.objects.exists())

    def test_finalizing_an_attempt_scores_each_answer(self):
        self.add_questions()
        attempt = create_attempt(self.user, self.subject)
        answers = list(
            AttemptQuestion.objects.filter(attempt=attempt).order_by("position")
        )
        answers[0].selected_option = "A"
        answers[0].save(update_fields=("selected_option",))
        answers[1].selected_option = "B"
        answers[1].save(update_fields=("selected_option",))

        result = finalize_attempt(attempt)

        self.assertEqual(result.status, ExamAttempt.Status.SUBMITTED)
        self.assertEqual(result.correct_answers, 1)
        self.assertEqual(result.wrong_answers, 1)
        self.assertEqual(result.unanswered_questions, 8)
