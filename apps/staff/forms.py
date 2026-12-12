from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password

from apps.core.forms import DateInput
from apps.members.validators import clean_mobile

from .models import Staff


class StaffForm(forms.ModelForm):
    username = forms.CharField(required=False, max_length=150, help_text="Fill to give this person a login.")
    password = forms.CharField(required=False, widget=forms.PasswordInput,
                               help_text="Temporary password; they must change it at first sign-in.")

    class Meta:
        model = Staff
        fields = ["name", "mobile", "email", "role", "salary", "joining_date", "status"]
        widgets = {"joining_date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.user:
            self.fields["username"].initial = self.instance.user.username

    def clean_mobile(self):
        return clean_mobile(self.cleaned_data["mobile"])

    def clean_salary(self):
        value = self.cleaned_data["salary"]
        if value < 0:
            raise forms.ValidationError("Salary cannot be negative.")
        return value

    def clean(self):
        data = super().clean()
        username, password = data.get("username", "").strip(), data.get("password")
        current = self.instance.user
        if username:
            if username.startswith("m:"):
                self.add_error("username", "Usernames starting with 'm:' are reserved for members.")
            if User.objects.filter(username__iexact=username).exclude(pk=getattr(current, "pk", None)).exists():
                self.add_error("username", "That username is taken.")
            if not current and not password:
                self.add_error("password", "Set a temporary password.")
        elif password:
            self.add_error("username", "Enter a username for this password.")
        if password:
            try:
                validate_password(password)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return data
