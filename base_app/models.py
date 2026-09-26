from django.db import models
from django.urls import reverse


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