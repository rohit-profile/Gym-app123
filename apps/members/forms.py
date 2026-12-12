from django import forms

from apps.core.forms import DateInput
from apps.core.utils import today, validate_image

from .models import Member
from .validators import clean_mobile


class MemberForm(forms.ModelForm):
    class Meta:
        model = Member
        fields = ["full_name", "photo", "mobile", "whatsapp", "whatsapp_opt_in", "email", "gender",
                  "date_of_birth", "age_entered", "address", "joining_date", "emergency_contact",
                  "health_notes", "status"]
        widgets = {"date_of_birth": DateInput(), "joining_date": DateInput(),
                   "address": forms.Textarea(attrs={"rows": 2}), "health_notes": forms.Textarea(attrs={"rows": 2}),
                   "photo": forms.FileInput(attrs={"accept": "image/*"}),
                   "mobile": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off",
                                                    "placeholder": "10 digit number, e.g. 9876543210"}),
                   "whatsapp": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off",
                                                      "placeholder": "Leave empty if same as mobile"})}

    create_login = forms.BooleanField(
        required=False, initial=True, label="Create member login now",
        help_text="The member opens their QR code and card with their mobile number and an easy password, shown after saving.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["joining_date"].initial = today()
        self.fields["mobile"].help_text = "Only the 10 digit number. No +91 or country code needed."
        if self.instance.pk:
            del self.fields["create_login"]

    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_mobile(self):
        mobile = clean_mobile(self.cleaned_data["mobile"])
        clash = Member.objects.live().filter(mobile=mobile).exclude(pk=self.instance.pk).first()
        if clash:
            raise forms.ValidationError(f"{clash.full_name} ({clash.member_id}) already uses this number.")
        return mobile

    def clean_whatsapp(self):
        value = self.cleaned_data.get("whatsapp")
        return clean_mobile(value) if value else ""

    def clean_date_of_birth(self):
        value = self.cleaned_data.get("date_of_birth")
        if value and value >= today():
            raise forms.ValidationError("Date of birth must be in the past.")
        return value

    def clean_photo(self):
        return validate_image(self.cleaned_data.get("photo"))
