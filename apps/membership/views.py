from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.permissions import requires
from apps.core.utils import log, today
from apps.members.models import Member
from apps.settings_app.models import GymSettings

from . import services
from .forms import PlanForm, SubscriptionForm
from .models import Plan, Subscription, SubscriptionEvent


@requires("membership.manage")
def index(request):
    t = today()
    base = Subscription.objects.select_related("member").filter(member__is_deleted=False)
    soon = base.filter(status="active", end_date__gte=t,
                       end_date__lte=t + timedelta(days=GymSettings.load().expiring_soon_days))
    return render(request, "membership/membership.html", {
        "expiring": [s for s in soon.order_by("end_date") if s.member.expiry_date == s.end_date],
        "frozen": base.filter(status="frozen"),
        "recent": base.order_by("-created_at")[:30],
        "events": SubscriptionEvent.objects.select_related("subscription__member", "user")[:20]})


@requires("plans.manage")
def plans(request, pk=None):
    instance = get_object_or_404(Plan, pk=pk) if pk else None
    form = PlanForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        plan = form.save()
        log(request.user, "Saved plan", plan.name)
        messages.success(request, "Plan saved.")
        return redirect("plans")
    return render(request, "membership/membership_plans.html",
                  {"plans": Plan.objects.all(), "form": form, "editing": instance})


@requires("membership.manage")
def renewal(request, member_pk):
    member = get_object_or_404(Member.objects.live(), pk=member_pk)
    first = not member.subscriptions.exists()
    current = member.current_subscription
    initial = {"start_date": services.next_start_for(member), "plan": current.plan_id if current else None}
    form = SubscriptionForm(request.POST or None, user=request.user, first=first, initial=initial)
    form.fields["start_date"].initial = initial["start_date"]
    if request.method == "POST" and form.is_valid():
        try:
            if first:
                sub = services.create_subscription(member, actor=request.user, **form.service_data())
            else:
                sub = services.renew(member, request.user, **form.service_data())
        except ValueError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"{sub.plan_name} booked until {sub.end_date:%d %b %Y}.")
            return redirect("invoice_detail", sub.invoice.pk)
    return render(request, "membership/renewal.html", {"member": member, "form": form, "current": current,
                                                       "subscriptions": member.subscriptions.all()})


@requires("membership.manage")
@require_POST
def action(request, pk, name):
    subscription = get_object_or_404(Subscription.objects.select_related("member"), pk=pk)
    reason = request.POST.get("reason", "").strip()
    try:
        with transaction.atomic():
            if name == "extend":
                services.extend(subscription, int(request.POST.get("days") or 0), reason, request.user)
            elif name == "freeze":
                services.freeze(subscription, reason, request.user)
            elif name == "unfreeze":
                services.unfreeze(subscription, request.user)
            elif name == "cancel":
                services.cancel(subscription, reason, request.user)
            else:
                raise ValueError("Unknown action.")
        messages.success(request, "Membership updated.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("renewal", subscription.member_id)
