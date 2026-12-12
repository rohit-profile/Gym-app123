from pathlib import PurePosixPath

from django.conf import settings
from django.contrib.auth import update_session_auth_hash, views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import SuspiciousOperation
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render

from .models import UserFlag
from .permissions import has_perm, requires, role_of
from .utils import log, rate_limit, rate_limited


def _member_login_name(typed):
    """Members sign in with their mobile number; their internal username is hidden from them."""
    from apps.members.models import Member
    from apps.members.validators import clean_mobile
    from django.core.exceptions import ValidationError

    typed = typed.strip()
    if not any(ch.isdigit() for ch in typed) or typed.lower().startswith("m:"):
        return typed
    try:
        member = Member.objects.live().filter(mobile=clean_mobile(typed)).select_related("user").first()
    except ValidationError:
        return typed
    return member.user.username if member and member.user_id else typed


class StaffLogin(auth_views.LoginView):
    """One sign-in page for everyone: staff type their username, members type their mobile number."""
    template_name = "registration/login.html"

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "").strip().lower()
        if rate_limited(request, "login", 20, 300) or rate_limited(request, "login-user", 8, 300, username[-12:]):
            form = self.get_form_class()(request)
            return render(request, self.template_name, {"form": form, "throttled": True}, status=429)
        data = request.POST.copy()
        data["username"] = _member_login_name(request.POST.get("username", ""))
        request.POST = data
        return super().post(request, *args, **kwargs)

    def get_default_redirect_url(self):
        user = self.request.user
        if role_of(user) is None and getattr(user, "member_profile", None):
            return "/member/qr-code/"
        return super().get_default_redirect_url()

    def form_valid(self, form):
        log(form.get_user(), "Signed in", form.get_user().username)
        return super().form_valid(form)


@requires()
def guide(request):
    return render(request, "help/guide.html")


@login_required
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        UserFlag.objects.filter(user=user).update(must_change_password=False)
        log(user, "Changed password", user.username)
        messages.success(request, "Password changed.")
        return redirect("dashboard" if role_of(user) else "member_portal")
    is_member = role_of(request.user) is None
    return render(request, "registration/password_change.html", {
        "form": form, "back_url": "/member/qr-code/" if is_member else "/",
        "forced": UserFlag.objects.filter(user=request.user, must_change_password=True).exists()})


def media(request, path):
    """Uploads are private. Only the gym logo is public."""
    parts = PurePosixPath(path).parts
    if not parts or ".." in parts:
        raise Http404
    folder = parts[0]
    user = request.user
    allowed = folder == "gym_logo"
    if not allowed and user.is_authenticated:
        member = getattr(user, "member_profile", None)
        if folder == "member_photos":
            allowed = has_perm(user, "members.view") or bool(member and member.photo and member.photo.name == path)
        elif folder in {"signatures", "gym_stamps"}:
            allowed = role_of(user) is not None or member is not None
    if not allowed:
        raise Http404
    try:
        response = FileResponse(default_storage.open(path, "rb"))
    except (OSError, ValueError, SuspiciousOperation):
        raise Http404
    response["Cache-Control"] = "private, max-age=300"
    return response


def healthz(request):
    """Used by Render (and uptime monitors) to know the site is alive."""
    from django.db import connection
    from django.http import HttpResponse

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")
