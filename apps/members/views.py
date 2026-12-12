from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Max, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.exports import export
from apps.core.permissions import has_perm, requires
from apps.core.qr import qr_response
from apps.core.utils import parse_date, today
from apps.membership.forms import SubscriptionForm

from . import services
from .forms import MemberForm
from .models import Member


def get_member(pk):
    return get_object_or_404(Member.objects.live(), pk=pk)


def filtered_members(request):
    members = Member.objects.live().prefetch_related("subscriptions", "invoices")
    q = request.GET.get("q", "").strip()
    if q:
        members = members.filter(Q(full_name__icontains=q) | Q(member_id__icontains=q) |
                                 Q(mobile__icontains=q) | Q(email__icontains=q))
    gender = request.GET.get("gender")
    if gender:
        members = members.filter(gender=gender)
    state = request.GET.get("state")
    t = today()
    live_subs = Q(subscriptions__status="active")
    if state == "inactive":
        members = members.filter(status="inactive")
    elif state == "active":
        members = members.filter(live_subs, status="active", subscriptions__start_date__lte=t,
                                 subscriptions__end_date__gte=t).distinct()
    elif state == "expired":
        members = members.annotate(last_end=Max("subscriptions__end_date",
                                   filter=~Q(subscriptions__status="cancelled"))).filter(last_end__lt=t)
    plan = request.GET.get("plan")
    if plan and plan.isdigit():
        members = members.filter(subscriptions__plan_id=plan).distinct()
    return members


@requires("members.view")
def member_list(request):
    from apps.membership.models import Plan

    page = Paginator(filtered_members(request), 25).get_page(request.GET.get("page"))
    return render(request, "members/members.html", {"page": page, "plans": Plan.objects.all()})


@requires("members.export")
def member_export(request):
    rows = [[m.member_id, m.full_name, m.mobile, m.email, m.get_gender_display(), m.joining_date,
             (m.current_subscription.plan_name if m.current_subscription else ""), m.expiry_date,
             m.membership_status.title(), m.pending_amount] for m in filtered_members(request)]
    return export(request, "Member data", [{
        "title": "Members", "rows": rows, "summary": [("Members", len(rows))],
        "columns": ["Member ID", "Name", "Mobile", "Email", "Gender", "Joined", "Plan", "Expiry", "Status",
                    "Pending (Rs)"]}], "members")


@requires("members.edit")
def member_add(request):
    form = MemberForm(request.POST or None, request.FILES or None)
    sub_form = SubscriptionForm(request.POST or None, user=request.user, first=True)
    if request.method == "POST":
        valid = form.is_valid()
        if sub_form.is_valid() and valid:
            try:
                member, _ = services.register_member(form, sub_form.service_data(), request.user)
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, f"{member.full_name} registered as {member.member_id}.")
                if form.cleaned_data.get("create_login"):
                    request.session["new_password"] = services.issue_portal_password(member, request.user)
                return redirect("member_detail", member.pk)
    return render(request, "members/add_member.html", {"form": form, "sub_form": sub_form})


@requires("members.edit")
def member_edit(request, pk):
    member = get_member(pk)
    form = MemberForm(request.POST or None, request.FILES or None, instance=member)
    if request.method == "POST" and form.is_valid():
        form.save()
        from apps.core.utils import log
        log(request.user, "Edited member", member.member_id, ", ".join(form.changed_data))
        messages.success(request, "Member updated.")
        return redirect("member_detail", pk)
    return render(request, "members/add_member.html", {"form": form, "member": member})


@requires("members.view")
def member_detail(request, pk):
    member = get_member(pk)
    return render(request, "members/member_detail.html", {
        "member": member, "sub": member.current_subscription,
        "payments": member.payments.select_related("invoice")[:50],
        "invoices": member.invoices.select_related("subscription"),
        "visits": member.attendance.all()[:50], "visit_count": member.attendance.count(),
        "new_password": request.session.pop("new_password", None),
    })


@requires("members.delete")
def member_delete(request, pk):
    member = get_member(pk)
    if request.method == "POST":
        services.delete_member(member, request.user)
        messages.success(request, f"{member.full_name} deleted. Invoices and payments are retained.")
        return redirect("members")
    return render(request, "members/delete_member.html", {"member": member})


@requires("members.view")
def member_report(request, pk, which):
    member = get_member(pk)
    if which not in {"all", "profile", "payments", "attendance", "membership"}:
        which = "profile"
    if which == "all" and not has_perm(request.user, "members.export"):
        raise PermissionDenied
    if which == "payments" and not has_perm(request.user, "payments.view"):
        raise PermissionDenied
    start, end = parse_date(request.GET.get("from")), parse_date(request.GET.get("to"))
    titles = {"all": "Complete member record", "profile": "Member profile", "payments": "Payment history",
              "attendance": "Attendance report", "membership": "Membership details"}
    subtitle = f"{member.full_name} ({member.member_id})"
    if start or end:
        subtitle += f" | {start or 'beginning'} to {end or 'today'}"
    return export(request, titles[which], services.member_sections(member, which, start, end),
                  f"{member.member_id}-{which}", subtitle)


@requires("members.view")
def member_qr(request, pk):
    member = get_member(pk)
    return qr_response(services.personal_qr_url(member), f"{member.member_id}-qr.png", "download" in request.GET)


@requires("members.edit")
@require_POST
def member_regenerate_qr(request, pk):
    services.regenerate_qr(get_member(pk), request.user)
    messages.success(request, "New QR code issued. The old one no longer works.")
    return redirect("member_detail", pk)


@requires("members.edit")
@require_POST
def member_portal_password(request, pk):
    request.session["new_password"] = services.issue_portal_password(get_member(pk), request.user)
    return redirect("member_detail", pk)


def card_response(member, kind):
    if kind == "pdf":
        response = HttpResponse(services.membership_card_pdf(member), content_type="application/pdf")
    else:
        response = HttpResponse(services.membership_card_png(member), content_type="image/png")
    disposition = "attachment" if kind != "view" else "inline"
    ext = "pdf" if kind == "pdf" else "png"
    response["Content-Disposition"] = f'{disposition}; filename="{member.member_id}-card.{ext}"'
    response["Cache-Control"] = "private, no-store"
    return response


@requires("members.view")
def member_card(request, pk):
    member = get_member(pk)
    kind = request.GET.get("format")
    if kind in {"png", "pdf", "view"}:
        return card_response(member, kind)
    return render(request, "members/member_digital_card.html", {
        "member": member, "image_url": f"{request.path}?format=view",
        "png_url": f"{request.path}?format=png", "pdf_url": f"{request.path}?format=pdf",
        "back_url": f"/members/{member.pk}/"})
