from django import forms

from .models import ActionResearchModel, LessonPlanModel


class CompleteProfileForm(forms.Form):
    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            "class": "w-full px-4 py-3 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 dark:text-white focus:ring-2 focus:ring-purple-500 outline-none",
            "placeholder": "Enter your first name",
        })
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            "class": "w-full px-4 py-3 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 dark:text-white focus:ring-2 focus:ring-purple-500 outline-none",
            "placeholder": "Enter your last name",
        })
    )


class ActionResearchUploadForm(forms.ModelForm):
    file = forms.FileField(required=True)

    class Meta:
        model = ActionResearchModel
        fields = (
            "topic",
            "subject",
            "researcher",
            "file",
            "price",
            "chapter",
        )


class ActionResearchEditForm(forms.ModelForm):
    class Meta:
        model = ActionResearchModel
        fields = (
            "topic",
            "subject",
            "researcher",
            "file",
            "price",
            "chapter",
            "is_approved",
        )


class LessonPlanUploadForm(forms.ModelForm):
    class Meta:
        model = LessonPlanModel
        fields = (
            "subject",
            "class_level",
            "term",
            "week",
            "strand",
            "sub_strand",
            "indicator",
            "file",
            "price",
        )


class LessonPlanEditForm(forms.ModelForm):
    file = forms.FileField(required=False)

    class Meta:
        model = LessonPlanModel
        fields = (
            "subject",
            "class_level",
            "term",
            "week",
            "strand",
            "sub_strand",
            "indicator",
            "file",
            "price",
            "uploaded_by",
            "is_approved",
        )