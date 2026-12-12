from datetime import timedelta
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from django.db import transaction

from apps.core.utils import log, today

from .models import Plan, Subscription, SubscriptionEvent


def ensure_default_plans():
    """Fees start at 0: the gym owner sets real prices before enrolling anyone."""
    defaults = [("1 Month", 1, "months"), ("3 Months", 3, "months"), ("6 Months", 6, "months"),
                ("12 Months", 12, "months"), ("Custom Plan", 15, "days")]
    for name, duration, unit in defaults:
        Plan.objects.get_or_create(name=name, defaults={"duration": duration, "duration_unit": unit,
                                                        "is_active": True})


def end_date_for(start, duration, unit):
    if unit == "months":
        end = start + relativedelta(months=duration)
        # 31 Jan + 1 month clamps to 28 Feb, which is already the last day of the period.
        return end - timedelta(days=1) if end.day == start.day else end
    return start + timedelta(days=duration - 1)


def next_start_for(member):
    latest = member.subscriptions.exclude(status="cancelled").order_by("-end_date").first()
    if latest and latest.end_date >= today():
        return latest.end_date + timedelta(days=1)
    return today()


def record(subscription, event, details, actor):
    SubscriptionEvent.objects.create(subscription=subscription, event=event, details=details[:200], user=actor)
    log(actor, f"Subscription {event}", subscription.subscription_id, details)


@transaction.atomic
def create_subscription(member, plan, start_date, actor=None, kind="new", fee=None, registration_fee=0,
                        pt_charge=None, services_charge=None, discount=None, coupon_discount=0,
                        amount_paid=0, method="cash", transaction_id=""):
    """Create subscription + invoice, and record a payment only if money was actually received."""
    from apps.invoices.services import create_invoice
    from apps.payments.services import record_payment
    from apps.members.models import Member

    Member.objects.select_for_update().get(pk=member.pk)
    end = end_date_for(start_date, plan.duration, plan.duration_unit)
    clash = member.subscriptions.exclude(status="cancelled").filter(start_date__lte=end, end_date__gte=start_date).first()
    if clash:
        raise ValueError(f"These dates overlap {clash.subscription_id} (ends {clash.end_date:%d %b %Y}).")
    if member.subscriptions.filter(status="frozen").exists():
        raise ValueError("Unfreeze the current membership before adding another.")
    subscription = Subscription.objects.create(
        member=member, plan=plan, plan_name=plan.name, membership_type=plan.membership_type, cycle=plan.cycle,
        duration_label=plan.duration_label, access_type=plan.access_type,
        personal_training=plan.personal_training, locker=plan.locker, additional_services=plan.additional_services,
        start_date=start_date, end_date=end, kind=kind, created_by=actor)
    invoice = create_invoice(
        subscription,
        membership_fee=plan.fee if fee is None else fee,
        registration_fee=registration_fee,
        pt_charge=plan.pt_charge if pt_charge is None else pt_charge,
        services_charge=plan.services_charge if services_charge is None else services_charge,
        discount=plan.discount if discount is None else discount,
        coupon_discount=coupon_discount)
    record(subscription, "created" if kind == "new" else "renewed",
           f"{plan.name}: {start_date:%d %b %Y} to {end:%d %b %Y}", actor)
    if Decimal(amount_paid or 0) > 0:
        record_payment(invoice, Decimal(amount_paid), method, actor, transaction_id=transaction_id)
    return subscription


@transaction.atomic
def renew(member, actor, **data):
    from apps.whatsapp.services import queue_renewal

    subscription = create_subscription(member, actor=actor, kind="renewal", **data)
    if member.status != "active":
        member.status = "active"
        member.save(update_fields=["status", "updated_at"])
    queue_renewal(member, subscription)
    return subscription


def _shift_later_periods(subscription, days):
    for later in subscription.member.subscriptions.exclude(pk=subscription.pk).exclude(
            status="cancelled").filter(start_date__gt=subscription.start_date).order_by("-start_date"):
        later.start_date += timedelta(days=days)
        later.end_date += timedelta(days=days)
        later.save(update_fields=["start_date", "end_date"])


@transaction.atomic
def extend(subscription, days, reason, actor):
    if subscription.status == "cancelled" or days < 1 or days > 365:
        raise ValueError("Extension must be 1-365 days on a membership that is not cancelled.")
    _shift_later_periods(subscription, days)
    subscription.end_date += timedelta(days=days)
    subscription.save(update_fields=["end_date"])
    record(subscription, "extended", f"+{days} days. {reason}", actor)


@transaction.atomic
def freeze(subscription, reason, actor):
    if subscription.state != "active":
        raise ValueError("Only a currently active membership can be frozen.")
    subscription.status = "frozen"
    subscription.frozen_on = today()
    subscription.save(update_fields=["status", "frozen_on"])
    record(subscription, "frozen", reason, actor)


@transaction.atomic
def unfreeze(subscription, actor):
    if subscription.status != "frozen":
        raise ValueError("This membership is not frozen.")
    days = (today() - subscription.frozen_on).days
    _shift_later_periods(subscription, days)
    subscription.end_date += timedelta(days=days)
    subscription.status = "active"
    subscription.frozen_on = None
    subscription.save(update_fields=["status", "frozen_on", "end_date"])
    record(subscription, "unfrozen", f"{days} days added back", actor)


@transaction.atomic
def cancel(subscription, reason, actor):
    """Unpaid invoices are cancelled. Invoices with money against them stay for settlement."""
    if subscription.status == "cancelled":
        raise ValueError("Already cancelled.")
    subscription.status = "cancelled"
    subscription.save(update_fields=["status"])
    invoice = getattr(subscription, "invoice", None)
    if invoice and not invoice.amount_paid:
        invoice.status = "cancelled"
        invoice.save()
    record(subscription, "cancelled", reason, actor)


def refresh_statuses():
    """Members whose last membership ran out are marked inactive; renewals reactivate them."""
    from apps.members.models import Member

    changed = 0
    stale = Member.objects.live().filter(status="active", subscriptions__isnull=False).distinct()
    for member in stale.prefetch_related("subscriptions"):
        live = [s for s in member.subscriptions.all() if s.status != "cancelled"]
        if live and all(s.status == "active" and s.end_date < today() - timedelta(days=30) for s in live):
            member.status = "inactive"
            member.save(update_fields=["status", "updated_at"])
            changed += 1
    return changed
