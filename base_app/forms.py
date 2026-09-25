# forms.py
from django import forms
from .models import ActionResearchModel

class DocumentForm(forms.ModelForm):
    class Meta:
        model = ActionResearchModel
        fields = ['topic', 'researcher', 'subject' 'file']
