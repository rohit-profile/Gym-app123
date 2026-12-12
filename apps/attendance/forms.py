from django import forms
from django.utils import timezone

from .models import Attendance


class AttendanceEditForm(forms.ModelForm):
    reason = forms.CharField(max_length=200, label="Reason for change")

    class Meta:
        model = Attendance
        fields = ["check_in", "check_out"]
        widgets = {f: forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
                   for f in ["check_in", "check_out"]}

    def clean(self):
        data = super().clean()
        start, end = data.get("check_in"), data.get("check_out")
        if start and start > timezone.now():
            self.add_error("check_in", "Cannot be in the future.")
        if end and (end > timezone.now() or (start and end < start)):
            self.add_error("check_out", "Must be after check-in and not in the future.")
        if start and end and (end - start).total_seconds() > 86400:
            self.add_error("check_out", "A visit cannot be longer than a day.")
        if not end and self.instance.status == "checked_out":
            self.add_error("check_out", "A completed visit needs a check-out time.")
        return data
