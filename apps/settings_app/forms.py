import json
import re

from django import forms

from apps.core.utils import validate_image

from .integrations import SCRIPT_URL_RE, sheet_id_from, whatsapp_number_from
from .models import GymSettings, Integration

GROUPS = {
    "profile": ("Gym profile", ["name", "logo", "background_image", "backgrounds_on", "address", "phone", "country_code", "email", "gstin", "website", "instagram",
                                "facebook", "support_number", "authorized_person", "manager_name", "stamp", "signature"]),
    "invoice": ("Invoice & GST", ["invoice_template", "footer_message", "gst_enabled", "gst_rate", "gst_interstate"]),
    "terms": ("Terms & conditions", ["terms_validity", "terms_renewal", "terms_cancellation", "terms_refund",
                                     "terms_transfer", "terms_freeze"]),
    "automation": ("Attendance, membership & reminders", ["auto_checkout_minutes", "require_mobile_digits",
                   "verify_with_sheet", "expiring_soon_days", "reminders_enabled", "reminder_days",
                   "pending_reminder_every_days"]),
}


class GymSettingsForm(forms.ModelForm):
    class Meta:
        model = GymSettings
        fields = [f for _, fields in GROUPS.values() for f in fields]
        widgets = {name: forms.Textarea(attrs={"rows": 2}) for name in
                   ["address"] + GROUPS["terms"][1]}

    def __init__(self, *args, group, **kwargs):
        super().__init__(*args, **kwargs)
        for name in list(self.fields):
            if name not in GROUPS[group][1]:
                del self.fields[name]
        if "country_code" in self.fields:
            self.fields["country_code"].required = False

    def clean_logo(self):
        return validate_image(self.cleaned_data.get("logo"))

    def clean_background_image(self):
        from apps.core.utils import validate_background
        return validate_background(self.cleaned_data.get("background_image"))

    def clean_stamp(self):
        return validate_image(self.cleaned_data.get("stamp"))

    def clean_signature(self):
        return validate_image(self.cleaned_data.get("signature"))

    def clean_country_code(self):
        return re.sub(r"\D", "", self.cleaned_data.get("country_code", "")) or "91"

    def clean_gstin(self):
        value = self.cleaned_data.get("gstin", "").upper().strip()
        if value and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value):
            raise forms.ValidationError("Enter a valid 15-character GSTIN.")
        return value

    def clean(self):
        data = super().clean()
        if data.get("gst_enabled") and not data.get("gst_rate"):
            self.add_error("gst_rate", "Enter the GST rate, or turn GST off.")
        return data


class _KeepSecretMixin:
    """A saved secret is never shown again; leaving its box empty keeps the old value."""
    secrets = ()

    def _keep(self, name):
        value = (self.cleaned_data.get(name) or "").strip()
        return value or getattr(self.instance, name)


class WhatsAppForm(_KeepSecretMixin, forms.ModelForm):
    secrets = ("whatsapp_token", "whatsapp_app_secret")

    class Meta:
        model = Integration
        fields = ["whatsapp_number", "whatsapp_token", "whatsapp_phone_id", "whatsapp_app_secret"]
        widgets = {
            "whatsapp_number": forms.TextInput(attrs={"placeholder": "9876543210 or https://wa.me/919876543210"}),
            "whatsapp_token": forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
            "whatsapp_app_secret": forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
            "whatsapp_phone_id": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False
        for name in self.secrets:
            self.fields[name].widget.attrs["placeholder"] = ("Saved. Leave empty to keep it"
                                                             if getattr(self.instance, name) else "Paste here")

    def clean_whatsapp_number(self):
        raw = self.cleaned_data.get("whatsapp_number", "").strip()
        if raw and not whatsapp_number_from(raw):
            raise forms.ValidationError("This does not look like a phone number or a wa.me link.")
        return whatsapp_number_from(raw)

    def clean_whatsapp_token(self):
        return self._keep("whatsapp_token")

    def clean_whatsapp_app_secret(self):
        return self._keep("whatsapp_app_secret")

    def clean_whatsapp_phone_id(self):
        value = re.sub(r"\s", "", self.cleaned_data.get("whatsapp_phone_id", ""))
        if value and not value.isdigit():
            raise forms.ValidationError("The Phone number ID is digits only (Meta: WhatsApp > API Setup).")
        return value


class GoogleForm(_KeepSecretMixin, forms.ModelForm):
    class Meta:
        model = Integration
        fields = ["google_sheet_url", "google_script_url", "google_service_account"]
        widgets = {
            "google_sheet_url": forms.URLInput(attrs={"placeholder": "https://docs.google.com/spreadsheets/d/..."}),
            "google_script_url": forms.URLInput(attrs={"placeholder": "https://script.google.com/macros/s/.../exec"}),
            "google_service_account": forms.Textarea(attrs={"rows": 3, "autocomplete": "off"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False
        self.fields["google_service_account"].widget.attrs["placeholder"] = (
            "Saved. Leave empty to keep it" if self.instance.google_service_account else "Advanced users only")

    def clean_google_sheet_url(self):
        value = self.cleaned_data.get("google_sheet_url", "").strip()
        if value and not sheet_id_from(value):
            raise forms.ValidationError("This is not a Google Sheet link. Open the sheet and paste the full address from the browser bar.")
        return value

    def clean_google_script_url(self):
        value = self.cleaned_data.get("google_script_url", "").strip()
        if value and not SCRIPT_URL_RE.match(value):
            raise forms.ValidationError("The link must look like https://script.google.com/macros/s/.../exec "
                                        "(you get it after Deploy > Web app).")
        return value

    def clean_google_service_account(self):
        value = (self.cleaned_data.get("google_service_account") or "").strip()
        if not value:
            return self.instance.google_service_account
        try:
            info = json.loads(value)
            assert info.get("type") == "service_account" and info.get("private_key") and info.get("client_email")
        except (ValueError, AssertionError, AttributeError):
            raise forms.ValidationError("This does not look like the full text of a service account JSON file.")
        return value
