import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.core.validators import MaxValueValidator, MinValueValidator


OPTION_CHOICES = (
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("D", "D"),
    ("E", "E"),
)


class ExamCategory(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="q_quix_categories",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "examination categories"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="q_quix_category_name_ci_uniq",
            ),
        ]

    def __str__(self):
        return self.name


class Subject(models.Model):
    category = models.ForeignKey(
        ExamCategory,
        on_delete=models.PROTECT,
        related_name="subjects",
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="q_quix_subjects",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("category", "slug"),
                name="q_quix_subject_cat_slug_uniq",
            ),
            models.UniqueConstraint(
                "category",
                Lower("name"),
                name="q_quix_subject_cat_name_ci_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.category.name} - {self.name}"


class Question(models.Model):
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="questions",
    )
    text = models.TextField()
    image = models.ImageField(
        upload_to="q_quix/questions/",
        blank=True,
    )
    option_a = models.TextField()
    option_b = models.TextField()
    option_c = models.TextField()
    option_d = models.TextField()
    option_e = models.TextField(blank=True)
    correct_option = models.CharField(
        max_length=1,
        choices=OPTION_CHOICES,
    )
    time_limit_seconds = models.PositiveSmallIntegerField(
        default=30,
        validators=(MinValueValidator(1), MaxValueValidator(3600)),
    )
    explanation = models.TextField(blank=True)
    is_active = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="q_quix_questions",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(
                fields=("subject", "is_active"),
                name="q_quix_q_subj_active_idx",
            ),
        ]

    def clean(self):
        super().clean()
        if self.correct_option == "E" and not self.option_e.strip():
            raise ValidationError(
                {"option_e": "Option E is required when it is the correct answer."}
            )

    def __str__(self):
        return self.text[:100]


class ExamAttempt(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In progress"
        SUBMITTED = "submitted", "Submitted"
        TIMED_OUT = "timed_out", "Timed out"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="q_quix_attempts",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="attempts",
    )
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.IN_PROGRESS,
    )
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    current_position = models.PositiveSmallIntegerField(default=1)
    total_questions = models.PositiveSmallIntegerField(default=0)
    correct_answers = models.PositiveSmallIntegerField(default=0)
    wrong_answers = models.PositiveSmallIntegerField(default=0)
    unanswered_questions = models.PositiveSmallIntegerField(default=0)
    skipped_questions = models.PositiveSmallIntegerField(default=0)
    final_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0,
    )
    score_applied = models.BooleanField(default=False)
    accuracy_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
    )

    class Meta:
        ordering = ("-started_at",)
        indexes = [
            models.Index(
                fields=("user", "status"),
                name="q_quix_attempt_user_status_idx",
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.subject} - {self.status}"


class AttemptQuestion(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ANSWERED = "answered", "Answered"
        SKIPPED = "skipped", "Skipped"
        TIMED_OUT = "timed_out", "Timed out"

    attempt = models.ForeignKey(
        ExamAttempt,
        on_delete=models.CASCADE,
        related_name="attempt_questions",
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.PROTECT,
        related_name="attempt_questions",
    )
    position = models.PositiveSmallIntegerField()
    time_limit_seconds = models.PositiveSmallIntegerField(default=30)
    question_started_at = models.DateTimeField(null=True, blank=True)
    question_expires_at = models.DateTimeField(null=True, blank=True)
    question_paused_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    selected_option = models.CharField(
        max_length=1,
        choices=OPTION_CHOICES,
        blank=True,
    )
    is_correct = models.BooleanField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("position",)
        indexes = [
            models.Index(
                fields=("attempt", "status"),
                name="q_quiz_ans_attempt_status_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("attempt", "question"),
                name="q_quix_attempt_question_uniq",
            ),
            models.UniqueConstraint(
                fields=("attempt", "position"),
                name="q_quix_attempt_position_uniq",
            ),
        ]

    def clean(self):
        super().clean()
        if self.selected_option == "E" and not self.question.option_e.strip():
            raise ValidationError(
                {"selected_option": "This question does not have option E."}
            )

    def __str__(self):
        return f"{self.attempt_id}: question {self.position}"


class QQuixProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="q_quix_profile",
    )
    profile_picture = models.ImageField(
        upload_to="q_quix/profiles/",
        blank=True,
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    cumulative_points = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    cumulative_correct_answers = models.PositiveIntegerField(default=0)
    cumulative_wrong_answers = models.PositiveIntegerField(default=0)
    cumulative_unanswered_questions = models.PositiveIntegerField(default=0)
    cumulative_skipped_questions = models.PositiveIntegerField(default=0)
    completed_examinations = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"Q-Quix profile for {self.user}"
