import re

from django.core.exceptions import ValidationError


def default_country():
    """Calling code of the gym's own country (Settings > Gym profile). India (91) unless changed."""
    try:
        from apps.settings_app.models import GymSettings

        return re.sub(r"\D", "", GymSettings.load().country_code) or "91"
    except Exception:
        return "91"


def clean_mobile(value, country=None):
    """Staff only type the local number. The country code is added automatically.

    Stored form: the gym country's local number (10 digits for India). A number typed with a
    different country's +code keeps it as +<digits>.
    """
    raw = (value or "").strip()
    digits = re.sub(r"\D", "", raw)
    code = country or default_country()
    if raw.startswith("00"):
        raw, digits = "+" + digits[2:], digits[2:]
    if raw.startswith("+"):
        if digits.startswith(code):
            digits = digits[len(code):]
        elif 8 <= len(digits) <= 15:
            return "+" + digits
    elif len(digits) > 10 and digits.startswith(code):
        digits = digits[len(code):]
    if digits.startswith("0"):
        digits = digits[1:]
    if code == "91":
        if re.fullmatch(r"[6-9]\d{9}", digits):
            return digits
        raise ValidationError("Enter the 10 digit mobile number only (no +91 needed).")
    if 6 <= len(digits) <= 14:
        return digits
    raise ValidationError("Enter the mobile number without the country code.")
