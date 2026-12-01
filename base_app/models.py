from django.db import models
from django.urls import reverse
from django.conf import settings
from django.core.exceptions import ValidationError


class PurchaseModel(models.Model):

    PAYMENT_STATUS = [
        ('PENDING', 'Pending'),
        ('PAID', 'Paid'),
        ('FAILED', 'Failed'),
    ]

    # The user who purchased the document
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='purchases'
    )

    # The purchased Action Research document
    action_research = models.ForeignKey(
        'ActionResearchModel',
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name='purchases'
    )

    # The purchased Lesson Plan
    lesson_plan = models.ForeignKey(
        'LessonPlanModel',
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name='purchases'
    )

    # Price at the time of purchase
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    # Paystack transaction reference
    reference = models.CharField(
        max_length=100,
        unique=True
    )

    status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS,
        default='PENDING'
    )

    purchased_at = models.DateTimeField(
        auto_now_add=True
    )

    paid_at = models.DateTimeField(
        blank=True,
        null=True
    )

    def clean(self):
        super().clean()

        # A purchase must contain exactly one item
        if bool(self.action_research_id) == bool(self.lesson_plan_id):
            raise ValidationError(
                "A purchase must contain exactly one item."
            )

    def __str__(self):
        item = self.action_research or self.lesson_plan

        return f"{self.user} - {item} - {self.status}"


SUBJECT_CHOICES = [
    ('Science', 'Science'),
    ('Computing', 'Computing'),
    ('Mathematics', 'Mathematics'),
    ('English', 'English Language'),
    ('Technical', 'Career Technology'),
    ('Social', 'Social Studies'),
    ('Creative Arts', 'Creative Arts and Design'),
    ('RME', 'Religious and Moral Education'),
    ('Native', 'Native Language'),
    ('French', 'French Language'),
    ('Physical Education', 'Physical Education and Health'),
    ('OWOP', 'Our World Our People'),
]


class ActionResearchModel(models.Model):

    topic = models.CharField(max_length=200)

    subject = models.CharField(
            max_length=100,
            choices=SUBJECT_CHOICES
        )

    researcher = models.CharField(
        max_length=200,
        blank=True,
        null=True
    )

    file = models.FileField(
        upload_to='uploads/',
        blank=True,
        null=True
    )

    price = models.DecimalField(
    max_digits=10,
    decimal_places=2,
    default=10.00,
    help_text="Enter the price in Ghana Cedis (GH₵)."
    )

    chapter = models.CharField(
        max_length=200,
        default="Loading...",
        blank=True,
        null=True
    )

    date_uploaded = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_approved = models.BooleanField(default=False)
    

    def __str__(self):
        return f"{self.topic} {'| ' + self.researcher if self.researcher else ''}"

    def get_absolute_url(self):
        return reverse('read', args=[str(self.id)])


class LessonPlanModel(models.Model):

    TERM_CHOICES = [
        ('First Term', 'First Term'),
        ('Second Term', 'Second Term'),
        ('Third Term', 'Third Term'),
    ]

    CLASS_LEVEL_CHOICES = [
        ('KG 1', 'KG 1'),
        ('KG 2', 'KG 2'),
        ('Basic 1', 'Basic 1'),
        ('Basic 2', 'Basic 2'),
        ('Basic 3', 'Basic 3'),
        ('Basic 4', 'Basic 4'),
        ('Basic 5', 'Basic 5'),
        ('Basic 6', 'Basic 6'),
        ('Basic 7', 'Basic 7'),
        ('Basic 8', 'Basic 8'),
        ('Basic 9', 'Basic 9'),
    ]

    subject = models.CharField(
        max_length=100,
        choices=SUBJECT_CHOICES
    )

    class_level = models.CharField(
        max_length=50,
        choices=CLASS_LEVEL_CHOICES
    )

    term = models.CharField(
        max_length=50,
        choices=TERM_CHOICES
    )

    week = models.PositiveIntegerField()

    strand = models.CharField(max_length=255)

    sub_strand = models.CharField(max_length=255)

    indicator = models.CharField(max_length=255)

    file = models.FileField(
        upload_to='lesson_plans/'
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=2.00,
        help_text="Enter the price in Ghana Cedis (GH₵)."
    )
    uploaded_by = models.CharField(
            max_length=200,
            blank=True,
            null=True
        )

    is_approved = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.indicator