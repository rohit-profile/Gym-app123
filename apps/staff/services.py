from django.contrib.auth.models import User
from django.db import transaction

from apps.core.models import UserFlag
from apps.core.utils import log


@transaction.atomic
def save_staff(form, actor):
    staff = form.save(commit=False)
    username, password = form.cleaned_data.get("username", "").strip(), form.cleaned_data.get("password")
    user = staff.user
    if username:
        if user is None:
            user = User(username=username)
        user.username = username
        if password:
            user.set_password(password)
    if user:
        user.is_active = staff.status == "active"
        user.email = staff.email
        user.save()
        staff.user = user
        if password:
            UserFlag.objects.update_or_create(user=user, defaults={"must_change_password": True})
    staff.save()
    log(actor, "Saved staff", staff.staff_id, staff.get_role_display())
    return staff
