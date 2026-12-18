from django import forms

from .exam_catalogue import (
    available_exam_categories,
    available_exam_subjects,
)
from .models import ExamCategory, QQuixProfile, Question, Subject


def _category_id(value):
    value = getattr(value, "pk", value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class StaffModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = (
                    "h-4 w-4 rounded border-gray-300 text-indigo-600 "
                    "focus:ring-indigo-500"
                )
            else:
                field.widget.attrs["class"] = (
                    "mt-1 block w-full rounded-lg border border-gray-300 "
                    "bg-white px-3 py-2 text-gray-900 shadow-sm "
                    "focus:border-indigo-500 focus:outline-none "
                    "focus:ring-2 focus:ring-indigo-200"
                )


class ExamCategoryForm(StaffModelForm):
    class Meta:
        model = ExamCategory
        fields = ("name", "slug", "description", "is_active")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"]
        duplicates = ExamCategory.objects.filter(name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError(
                "A category with this name already exists."
            )
        return name


class SubjectForm(StaffModelForm):
    class Meta:
        model = Subject
        fields = ("category", "name", "slug", "description", "is_active")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def clean(self):
        cleaned_data = super().clean()
        category = cleaned_data.get("category")
        name = cleaned_data.get("name")
        if category and name:
            duplicates = Subject.objects.filter(
                category=category,
                name__iexact=name,
            )
            if self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                self.add_error(
                    "name",
                    "A subject with this name already exists in this category.",
                )
        return cleaned_data


class QuestionForm(StaffModelForm):
    class Meta:
        model = Question
        fields = (
            "subject",
            "text",
            "learning_url",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "correct_option",
            "time_limit_seconds",
            "explanation",
            "is_active",
        )
        widgets = {
            "text": forms.Textarea(attrs={"rows": 4}),
            "option_a": forms.Textarea(attrs={"rows": 2}),
            "option_b": forms.Textarea(attrs={"rows": 2}),
            "option_c": forms.Textarea(attrs={"rows": 2}),
            "option_d": forms.Textarea(attrs={"rows": 2}),
            "explanation": forms.Textarea(attrs={"rows": 3}),
        }
        help_texts = {
            "learning_url": (
                "Optional educational website link shown when users review "
                "this question."
            ),
            "time_limit_seconds": (
                "Seconds allowed to answer this question; defaults to 60 "
                "(1 minute)."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["correct_option"].required = True
        self.fields["subject"].queryset = Subject.objects.select_related(
            "category"
        )
        self.fields["subject"].label_from_instance = (
            lambda subject: f"{subject.category.name} - {subject.name}"
        )


class QQuixProfileForm(forms.ModelForm):
    class Meta:
        model = QQuixProfile
        fields = ("profile_picture",)
        widgets = {
            "profile_picture": forms.ClearableFileInput(
                attrs={
                    "class": (
                        "mt-1 block w-full text-sm text-slate-700 "
                        "file:mr-3 file:rounded-lg file:border-0 "
                        "file:bg-indigo-50 file:px-3 file:py-2 "
                        "file:font-semibold file:text-indigo-700"
                    ),
                    "accept": "image/*",
                }
            ),
        }

    def clean_profile_picture(self):
        image = self.cleaned_data.get("profile_picture")
        if image and image.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The image must be 5 MB or smaller.")
        return image


class ExamSelectionForm(forms.Form):
    category = forms.ModelChoiceField(
        queryset=available_exam_categories(),
        empty_label="Choose an examination category",
        label="Category",
    )
    subject = forms.ModelChoiceField(
        queryset=available_exam_subjects(),
        empty_label="Choose a subject",
        label="Subject",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        category_id = _category_id(
            self.data.get("category") or self.initial.get("category")
        )
        if category_id:
            self.fields["subject"].queryset = available_exam_subjects(
                category_id
            )
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "mt-1 block w-full rounded-lg border border-gray-300 "
                "bg-white px-3 py-2 text-gray-900 shadow-sm "
                "focus:border-indigo-500 focus:outline-none "
                "focus:ring-2 focus:ring-indigo-200"
            )
        self.fields["subject"].label_from_instance = (
            lambda subject: subject.name
        )

    def clean(self):
        cleaned_data = super().clean()
        category = cleaned_data.get("category")
        subject = cleaned_data.get("subject")
        if category and subject and subject.category_id != category.pk:
            self.add_error("subject", "Choose a subject in this category.")
        return cleaned_data
