from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_POST

from apps.core.exports import export
from apps.core.permissions import has_perm, requires
from apps.core.qr import qr_response
from apps.core.templatetags.gym import duration
from apps.core.utils import log, parse_date, rate_limit, today
from apps.members.models import Member
from apps.settings_app.models import GymSettings, new_token

from . import services
from .forms import AttendanceEditForm
from .models import Attendance

INVALID = "Invalid Member ID. Please Try Again."


# ---------------------------------------------------------------- public entrance kiosk
def _check_gym_token(token):
    gym = GymSettings.load()
    if not constant_time_compare(token, gym.gym_qr_token):
        raise Http404("This entrance QR code is no longer valid.")
    return gym


def normalise_member_id(raw):
    """Accept 'RG-00012', 'rg00012' or just '12'."""
    value = (raw or "").strip().upper().replace(" ", "")
    digits = value.removeprefix("RG").lstrip("-")
    return f"RG-{int(digits):05d}" if digits.isdigit() and len(digits) <= 9 else value


def _sheet_verification(member_id):
    from apps.sheets.services import member_in_sheet

    if not GymSettings.load().verify_with_sheet:
        return "Database verified"
    found = member_in_sheet(member_id)
    if found is None:
        return "Database verified"
    return "Sheet verified" if found else "Not yet in sheet"


@rate_limit("kiosk", 60, 60)
def kiosk(request, token, mode="checkin"):
    gym = _check_gym_token(token)
    context = {"token": token, "mode": mode, "need_digits": gym.require_mobile_digits}
    if request.method == "POST":
        member = Member.objects.live().filter(member_id=normalise_member_id(request.POST.get("member_id"))).first()
        digits_ok = member and (not gym.require_mobile_digits
                                or member.mobile[-4:] == request.POST.get("digits", "").strip())
        if not member or not digits_ok:
            context["error"] = INVALID if not gym.require_mobile_digits else "Member ID or mobile digits do not match."
        else:
            context["member"] = member
            try:
                if mode == "checkout":
                    visit = services.check_out(member)
                    if visit is None:
                        raise services.AttendanceError("You do not have an active check-in.")
                else:
                    visit = services.check_in(member, "Entrance QR", _sheet_verification(member.member_id))
                context["visit"] = visit
            except services.AttendanceError as exc:
                context["error"] = str(exc)
                if str(exc) == "You are already checked in.":
                    context["offer_checkout"] = True
    template = "attendance/checkout.html" if mode == "checkout" else "attendance/checkin.html"
    return render(request, template, context)


# ---------------------------------------------------------------- personal QR (staff scanner only)
def _member_for_token(token):
    if not token or len(token) > 64:
        return None
    return Member.objects.live().filter(qr_token=token).first()


def scan(request, token):
    """The URL inside a member's QR. Only signed-in scanner staff can act on it; GET never records."""
    if not (request.user.is_authenticated and has_perm(request.user, "attendance.scan")):
        return render(request, "attendance/scan_public.html")
    member = _member_for_token(token)
    context = {"token": token, "member": member}
    if member:
        context["visit"] = services.open_visit(member)
        context["problem"] = services.membership_problem(member)
        context["sub"] = member.current_subscription
    return render(request, "attendance/scan_confirm.html", context)


@requires("attendance.scan")
@require_POST
def scan_confirm(request, token):
    member = _member_for_token(token)
    if not member:
        messages.error(request, "This QR code is not valid or has been replaced.")
        return redirect("scanner")
    try:
        if request.POST.get("action") == "checkout":
            if not services.check_out(member, "manual", request.user):
                raise services.AttendanceError("No active check-in.")
            messages.success(request, f"{member.full_name} checked out.")
        else:
            services.check_in(member, "Member QR (staff scan)", _sheet_verification(member.member_id), request.user)
            messages.success(request, f"{member.full_name} marked PRESENT.")
    except services.AttendanceError as exc:
        messages.error(request, str(exc))
    return redirect("scanner")


@requires("attendance.scan")
def scanner(request):
    return render(request, "attendance/scanner.html")


# ---------------------------------------------------------------- entrance QR management
def entrance_url():
    return f"{settings.SITE_URL}/attendance/gate/{GymSettings.load().gym_qr_token}/"


@requires("qr.manage")
def gym_qr(request):
    if request.method == "POST":
        gym = GymSettings.load()
        gym.gym_qr_token = new_token()
        gym.save(update_fields=["gym_qr_token"])
        log(request.user, "Regenerated entrance QR")
        messages.success(request, "New entrance QR generated. Print it and remove the old one.")
        return redirect("gym_qr")
    return render(request, "attendance/gym_qr.html", {"url": entrance_url(),
                                                      "local_only": "127.0.0.1" in settings.SITE_URL
                                                      or "localhost" in settings.SITE_URL})


@requires("qr.manage")
def gym_qr_png(request):
    return qr_response(entrance_url(), "gym-entrance-qr.png", "download" in request.GET)


# ---------------------------------------------------------------- staff dashboard
def filtered(request):
    visits = Attendance.objects.select_related("member")
    q = request.GET.get("q", "").strip()
    if q:
        visits = visits.filter(Q(member__full_name__icontains=q) | Q(member__member_id__icontains=q))
    start = parse_date(request.GET.get("from"))
    end = parse_date(request.GET.get("to"))
    if start:
        visits = visits.filter(date__gte=start)
    if end:
        visits = visits.filter(date__lte=end)
    if not (q or start or end):
        visits = visits.filter(Q(date=today()) | Q(status="present"))
    return visits


@requires("attendance.view")
def index(request):
    services.sweep()
    return render(request, "attendance/attendance.html", {
        "stats": services.stats(), "page": Paginator(filtered(request), 30).get_page(request.GET.get("page"))})


@requires("attendance.view")
def report(request):
    visits = filtered(request)
    return export(request, "Attendance report", [{
        "title": "Attendance",
        "columns": ["Attendance ID", "Member ID", "Name", "Date", "Check-in", "Scheduled out", "Check-out",
                    "Duration", "Status", "Check-out type"],
        "rows": [[v.attendance_id, v.member.member_id, v.member.full_name, v.date, v.check_in, v.scheduled_checkout,
                  v.check_out, duration(v.duration_minutes), v.get_status_display(), v.get_checkout_type_display()]
                 for v in visits],
        "summary": [("Total records", visits.count())]}], "attendance")


@requires("attendance.scan")
@require_POST
def staff_checkout(request, pk):
    visit = get_object_or_404(Attendance.objects.select_related("member"), pk=pk)
    if services.check_out(visit.member, "staff", request.user):
        messages.success(request, f"{visit.member.full_name} checked out.")
    return redirect("attendance")


@requires("attendance.edit")
def edit(request, pk):
    visit = get_object_or_404(Attendance.objects.select_related("member"), pk=pk)
    before = f"in {timezone.localtime(visit.check_in):%d-%m %H:%M}" + (
        f", out {timezone.localtime(visit.check_out):%d-%m %H:%M}" if visit.check_out else "")
    form = AttendanceEditForm(request.POST or None, instance=visit)
    if request.method == "POST" and form.is_valid():
        visit = form.save(commit=False)
        visit.date = timezone.localdate(visit.check_in)
        if visit.check_out:
            visit.status = "checked_out"
            visit.checkout_type = "staff"
            visit.duration_minutes = int((visit.check_out - visit.check_in).total_seconds() // 60)
        else:
            visit.scheduled_checkout = visit.check_in + timedelta(minutes=GymSettings.load().auto_checkout_minutes)
        visit.save()
        log(request.user, "Edited attendance", visit.attendance_id, f"{form.cleaned_data['reason']} (was {before})")
        messages.success(request, "Attendance corrected.")
        return redirect("attendance")
    return render(request, "attendance/edit.html", {"visit": visit, "form": form})


@requires("attendance.view")
def stats_json(request):
    services.sweep()
    return JsonResponse(services.stats())
