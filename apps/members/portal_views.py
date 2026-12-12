"""Member self-service. Every query starts from request.user, never from a URL id alone."""
import functools

from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from apps.core.qr import qr_response
from apps.core.utils import log, rate_limited

from . import services
from .models import Member
from .validators import clean_mobile
from .views import card_response


def member_only(view):
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        member = getattr(request.user, "member_profile", None) if request.user.is_authenticated else None
        if member is None or member.is_deleted:
            return redirect_to_login(request.get_full_path(), "/member/login/")
        return view(request, member, *args, **kwargs)
    return wrapper


def portal_login(request):
    error = None
    if request.method == "POST":
        raw = request.POST.get("mobile", "")
        if rate_limited(request, "portal", 20, 300) or rate_limited(request, "portal-user", 8, 300, raw[-10:]):
            return render(request, "portal/login.html", {"error": "Too many attempts. Try again in 5 minutes."},
                          status=429)
        try:
            member = Member.objects.live().filter(mobile=clean_mobile(raw)).select_related("user").first()
        except Exception:
            member = None
        user = authenticate(request, username=member.user.username if member and member.user else "m:-",
                            password=request.POST.get("password", ""))
        if user:
            login(request, user)
            return redirect("member_portal")
        error = "Mobile number or password is incorrect."
    return render(request, "portal/login.html", {"error": error})


@member_only
def portal(request, member):
    return render(request, "members/member_qr_portal.html", {
        "member": member, "sub": member.current_subscription,
        "payments": member.payments.filter(is_void=False).select_related("invoice")[:30],
        "invoices": member.invoices.select_related("subscription")[:30],
        "visits": member.attendance.all()[:30]})


@member_only
def qr_png(request, member):
    return qr_response(services.personal_qr_url(member), f"{member.member_id}-qr.png", "download" in request.GET)


@member_only
def refresh_qr(request, member):
    if request.method == "POST":
        if rate_limited(request, "qr-refresh", 5, 600, str(member.pk)):
            return HttpResponse("Too many attempts. Try later.", status=429)
        if request.user.check_password(request.POST.get("password", "")):
            services.regenerate_qr(member, request.user)
            messages.success(request, "Your QR code was refreshed. Download the new card.")
        else:
            messages.error(request, "Password incorrect. QR code was not changed.")
    return redirect("member_portal")


@member_only
def card(request, member):
    kind = request.GET.get("format")
    if kind in {"png", "pdf", "view"}:
        return card_response(member, kind)
    return render(request, "members/member_digital_card.html", {
        "member": member, "image_url": "?format=view", "png_url": "?format=png", "pdf_url": "?format=pdf",
        "back_url": "/member/qr-code/", "portal": True})


@member_only
def invoice(request, member, pk):
    from apps.invoices.views import invoice_response

    return invoice_response(request, get_object_or_404(member.invoices, pk=pk), portal=True)


@member_only
def receipt(request, member, pk):
    from apps.payments.views import receipt_response

    return receipt_response(request, get_object_or_404(member.payments, pk=pk, is_void=False), portal=True)
