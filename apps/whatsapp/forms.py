from django import forms

from .models import MessageTemplate

TemplateFormSet = forms.modelformset_factory(MessageTemplate, fields=["template_name", "language", "enabled"], extra=0)
