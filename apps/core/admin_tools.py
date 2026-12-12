"""Create the first owner account. Used by admin_create.py (interactive) and bootstrap_admin (Render, from env vars)."""
import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


def check_username(username):
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,30}", username or ""):
        raise ValueError("Login ID: 3 to 30 characters, only letters, numbers, dot, dash or underscore.")


def create_admin(username, password, *, reset=False):
    """Returns 'created', 'reset' or 'exists'. Never changes an existing password unless reset=True."""
    User = get_user_model()
    username = (username or "").strip()
    check_username(username)
    try:
        validate_password(password)
    except ValidationError as exc:
        raise ValueError(" ".join(exc.messages)) from exc
    user = User.objects.filter(username__iexact=username).first()
    if user and not reset:
        return "exists"
    created = user is None
    user = user or User(username=username)
    user.is_staff = user.is_superuser = user.is_active = True
    user.set_password(password)
    user.save()
    from apps.core.models import UserFlag

    UserFlag.objects.update_or_create(user=user, defaults={"must_change_password": False})
    from apps.settings_app.models import GymSettings

    GymSettings.load()
    return "created" if created else "reset"
