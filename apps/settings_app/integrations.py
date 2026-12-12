"""One place that answers "what are the WhatsApp / Google credentials?".

Values saved on the Settings screen win; .env values are only a fallback for older installs.
"""
import json
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from django.conf import settings

SCRIPT_URL_RE = re.compile(r"^https://script\.google\.com/(a/macros/[A-Za-z0-9.-]+/|macros/)s/[A-Za-z0-9_-]+/exec$")


def sheet_id_from(value):
    value = (value or "").strip()
    match = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", value)
    if match:
        return match.group(1)
    return value if re.fullmatch(r"[A-Za-z0-9_-]{20,}", value) else ""


def whatsapp_number_from(value):
    """Accepts 9876543210, +91 98765 43210, wa.me/919876543210 or an api.whatsapp.com/send?phone= link."""
    from apps.members.validators import default_country

    value = (value or "").strip()
    if not value:
        return ""
    digits = ""
    if "whatsapp" in value.lower() or "wa.me" in value.lower():
        url = urlparse(value if "//" in value else "https://" + value)
        phone = parse_qs(url.query).get("phone", [""])[0]
        digits = re.sub(r"\D", "", phone or url.path)
    else:
        digits = re.sub(r"\D", "", value)
    if len(digits) == 10:
        digits = default_country() + digits
    return digits if 8 <= len(digits) <= 15 else ""


@dataclass
class Config:
    wa_number: str
    wa_token: str
    wa_phone_id: str
    wa_app_secret: str
    wa_verify_token: str
    wa_version: str
    sheet_url: str
    sheet_id: str
    script_url: str
    script_secret: str
    sa_info: dict | None
    sa_file: str

    @property
    def wa_ready(self):
        return bool(self.wa_token and self.wa_phone_id)

    @property
    def sheets_mode(self):
        """'script' (easy connector), 'service' (service account) or '' (not connected)."""
        if self.script_url:
            return "script"
        if self.sheet_id and (self.sa_info or self.sa_file):
            return "service"
        return ""


def cfg():
    from .models import Integration

    row = Integration.load()
    info = None
    if row.google_service_account.strip():
        try:
            info = json.loads(row.google_service_account)
        except ValueError:
            info = None
    return Config(
        wa_number=whatsapp_number_from(row.whatsapp_number),
        wa_token=row.whatsapp_token.strip() or settings.WHATSAPP_ACCESS_TOKEN,
        wa_phone_id=row.whatsapp_phone_id.strip() or settings.WHATSAPP_PHONE_NUMBER_ID,
        wa_app_secret=row.whatsapp_app_secret.strip() or settings.WHATSAPP_APP_SECRET,
        wa_verify_token=row.whatsapp_verify_token or settings.WHATSAPP_VERIFY_TOKEN,
        wa_version=row.whatsapp_api_version or settings.WHATSAPP_API_VERSION,
        sheet_url=row.google_sheet_url,
        sheet_id=sheet_id_from(row.google_sheet_url) or settings.GOOGLE_SHEET_ID,
        script_url=row.google_script_url.strip(),
        script_secret=row.google_script_secret,
        sa_info=info,
        sa_file="" if info else settings.GOOGLE_SERVICE_ACCOUNT_FILE,
    )
