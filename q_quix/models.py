import uuid
from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    URLValidator,
)


OPTION_CHOICES = (
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("D", "D"),
)

LEARNING_URL_VALIDATOR = URLValidator()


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
    learning_url = models.URLField(blank=True, default="")
    option_a = models.TextField()
    option_b = models.TextField()
    option_c = models.TextField()
    option_d = models.TextField()
    correct_option = models.CharField(
        max_length=1,
        choices=OPTION_CHOICES,
        blank=True,
    )
    time_limit_seconds = models.PositiveSmallIntegerField(
        default=60,
        validators=(MinValueValidator(1), MaxValueValidator(3600)),
    )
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
        if self.is_active and not self.correct_option:
            raise ValidationError(
                {"correct_option": "Select a correct answer before publishing."}
            )

    @property
    def learning_resource_url(self):
        if self.learning_url:
            try:
                LEARNING_URL_VALIDATOR(self.learning_url)
            except ValidationError:
                pass
            else:
                return self.learning_url

        question_text = " ".join(self.text.split())
        if not question_text:
            return ""

        search_terms = (
            question_text,
            self.subject.name,
            self.subject.category.name,
            "concept explanation educational resource",
        )
        query = " ".join(term.strip() for term in search_terms if term.strip())
        return f"https://www.google.com/search?{urlencode({'q': query})}"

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
    option_order = models.CharField(
        max_length=4,
        blank=True,
        default="",
        help_text="Original option letters in the order shown for this attempt.",
    )
    time_limit_seconds = models.PositiveSmallIntegerField(default=60)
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


class QQuixSubscriptionSettings(models.Model):
    free_question_limit = models.PositiveIntegerField(
        default=30,
        help_text="Number of distinct questions a user may see before subscribing.",
    )
    monthly_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("31.00"),
        validators=(MinValueValidator(Decimal("0.01")),),
        help_text="Monthly subscription price in Ghana cedis (GHS).",
    )
    yearly_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("310.00"),
        validators=(MinValueValidator(Decimal("0.01")),),
        help_text="Yearly subscription price in Ghana cedis (GHS).",
    )

    class Meta:
        verbose_name = "Q-Quix subscription setting"
        verbose_name_plural = "Q-Quix subscription settings"

    @classmethod
    def get_solo(cls):
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings

    def __str__(self):
        return "Q-Quix subscription settings"


class QQuixSubscription(models.Model):
    class Plan(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        YEARLY = "yearly", "Yearly"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACTIVE = "active", "Active"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="q_quix_subscriptions",
    )
    plan = models.CharField(max_length=10, choices=Plan.choices)
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    reference = models.CharField(max_length=100, unique=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(
                fields=("user", "status", "expires_at"),
                name="q_quix_sub_user_active_idx",
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.get_plan_display()} - {self.status}"
