import functools

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

SUPER, MANAGER, RECEPTION, TRAINER = "super_admin", "manager", "receptionist", "trainer"

ROLE_PERMISSIONS = {
    "members.view": {MANAGER, RECEPTION, TRAINER},
    "members.edit": {MANAGER, RECEPTION},
    "members.delete": {MANAGER},
    "members.export": {MANAGER},
    "membership.manage": {MANAGER, RECEPTION},
    "plans.manage": {MANAGER},
    "payments.view": {MANAGER, RECEPTION},
    "payments.record": {MANAGER, RECEPTION},
    "payments.edit": {MANAGER},
    "invoices.view": {MANAGER, RECEPTION},
    "attendance.view": {MANAGER, RECEPTION, TRAINER},
    "attendance.scan": {MANAGER, RECEPTION, TRAINER},
    "attendance.edit": {MANAGER},
    "qr.manage": {MANAGER},
    "expenses.manage": {MANAGER},
    "reports.view": {MANAGER},
    "finance.view": {MANAGER},
    "whatsapp.manage": {MANAGER},
    "sheets.manage": {MANAGER},
    "settings.manage": {MANAGER},
    "staff.manage": set(),
    "backup.manage": set(),
}


def role_of(user):
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return SUPER
    staff = getattr(user, "staff_profile", None)
    if staff and staff.status == "active":
        return staff.role
    return None


def has_perm(user, perm):
    role = role_of(user)
    return role is not None and (role == SUPER or role in ROLE_PERMISSIONS[perm])


def requires(perm=None):
    """Staff-only view. With no perm, any active staff member may enter."""
    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), "/login/")
            if role_of(request.user) is None or (perm and not has_perm(request.user, perm)):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator
