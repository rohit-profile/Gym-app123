from django import forms

from apps.core.forms import DateInput


class ReportFilter(forms.Form):
    start = forms.DateField(required=False, widget=DateInput(), label="From")
    end = forms.DateField(required=False, widget=DateInput(), label="To")
    q = forms.CharField(required=False, label="Search")

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["start"] > data["end"]:
            raise forms.ValidationError("'From' must be before 'To'.")
        return data
