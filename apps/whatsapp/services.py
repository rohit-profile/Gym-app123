"""WhatsApp Business Cloud API. Only pre-approved templates are sent.

BODIES must match the templates submitted in Meta Business Manager (docs/INTEGRATIONS.md).
"""
import hashlib
import hmac
import logging
from datetime import timedelta

import requests
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.utils import fmt, money, today
from apps.settings_app.integrations import cfg
from apps.settings_app.models import GymSettings

from .models import KINDS, MessageLog, MessageTemplate

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 4
MAX_AGE_DAYS = 2

BODIES = {
    "welcome": "Hello {{1}}! 👋\n\nWelcome to {{2}}. Your Member ID is {{3}}.\nYour {{4}} membership is valid until {{5}}.\n\nSee you at the gym!",
    "payment": "Hello {{1}},\n\nWe have received your payment of ₹{{2}} at {{3}}.\nPending balance: ₹{{4}}.\n\nThank you!",
    "receipt": "Hello {{1}},\n\nReceipt {{2}} for ₹{{3}} (invoice {{4}}) has been issued by {{5}}.\n\nThank you!",
    "expiry": "Hello {{1}}! 👋\n\nYour gym membership at {{2}} is going to expire on {{3}}.\n\nPlease renew your membership on time.\n\nMembership Fee: ₹{{4}}\n\nMember ID: {{5}}\n\nThank you!",
    "pending": "Hello {{1}},\n\nA fee of ₹{{2}} is pending at {{3}} for invoice {{4}}.\n\nPlease pay at reception. Thank you!",
    "expired": "Hello {{1}},\n\nYour membership at {{2}} expired on {{3}}.\n\nRenew to continue your training. Member ID: {{4}}",
    "renewal": "Hello {{1}},\n\nYour membership at {{2}} has been renewed.\nPlan: {{3}}\nValid until: {{4}}\n\nStay strong!",
}


def ensure_templates():
    for kind, _ in KINDS:
        MessageTemplate.objects.get_or_create(kind=kind, defaults={
            "template_name": f"gym_{kind}",
            # Confirmation already covers a payment, so the separate receipt notice starts off.
            "enabled": kind != "receipt"})


def config_status():
    c = cfg()
    missing = [label for label, value in [("Access token", c.wa_token), ("Phone number ID", c.wa_phone_id)] if not value]
    webhook = [] if c.wa_app_secret else ["App secret"]
    return {"configured": not missing, "missing": missing, "webhook_missing": webhook,
            "last_sent": MessageLog.objects.exclude(sent_at=None).order_by("-sent_at").first()}


def _graph(path):
    return f"https://graph.facebook.com/{cfg().wa_version}/{path}"


def test_connection():
    """A read-only call: proves the token and phone number ID work. Sends nothing."""
    if not config_status()["configured"]:
        return False, "Enter the Access token and Phone number ID in Settings > Integrations."
    c = cfg()
    try:
        response = requests.get(_graph(c.wa_phone_id), timeout=10,
                                headers={"Authorization": f"Bearer {c.wa_token}"},
                                params={"fields": "display_phone_number,verified_name"})
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        return False, f"Could not reach WhatsApp: {type(exc).__name__}"
    if response.ok:
        return True, f"Connected to {data.get('verified_name', '')} {data.get('display_phone_number', '')}".strip()
    return False, data.get("error", {}).get("message", f"HTTP {response.status_code}")


def international(number):
    """WhatsApp wants country code + number, no plus sign. The gym's own code is added for local numbers."""
    from apps.members.validators import default_country

    return number[1:] if number.startswith("+") else default_country() + number


def render_body(kind, parameters):
    text = BODIES[kind]
    for index, value in enumerate(parameters, 1):
        text = text.replace("{{%d}}" % index, value)
    return text


def queue(member, kind, parameters, dedupe_key):
    """Queue once per dedupe_key. Returns the new log, or None if disabled or already queued."""
    if not GymSettings.load().reminders_enabled or not member.whatsapp_opt_in or member.is_deleted:
        return None
    template = MessageTemplate.objects.filter(kind=kind).first()
    if template is None:
        ensure_templates()
        template = MessageTemplate.objects.get(kind=kind)
    if not template.enabled:
        return None
    # Template parameters may not contain newlines or be empty.
    parameters = [" ".join(str(p).split()) or "-" for p in parameters]
    try:
        with transaction.atomic():
            return MessageLog.objects.create(
                member=member, kind=kind, dedupe_key=dedupe_key, to=international(member.whatsapp or member.mobile),
                parameters=parameters, preview=render_body(kind, parameters))
    except IntegrityError:
        return None


def queue_welcome(member, sub):
    return queue(member, "welcome", [member.full_name, GymSettings.load().title, member.member_id, sub.plan_name,
                                     fmt(sub.end_date)], f"welcome:{member.pk}")


def queue_payment(payment):
    gym = GymSettings.load().title
    member, invoice = payment.member, payment.invoice
    invoice.refresh_from_db()
    queue(member, "payment", [member.full_name, money(payment.amount), gym, money(invoice.pending_amount)],
          f"payment:{payment.receipt_number}")
    queue(member, "receipt", [member.full_name, payment.receipt_number, money(payment.amount),
                              invoice.invoice_number, gym], f"receipt:{payment.receipt_number}")


def queue_renewal(member, sub):
    return queue(member, "renewal", [member.full_name, GymSettings.load().title, sub.plan_name, fmt(sub.end_date)],
                 f"renewal:{sub.subscription_id}")


def queue_daily_reminders(on=None):
    from apps.invoices.models import Invoice
    from apps.membership.models import Subscription

    on = on or today()
    gym = GymSettings.load()
    count = 0
    base = Subscription.objects.filter(status="active", member__is_deleted=False).select_related(
        "member", "plan", "invoice")

    def is_last_period(sub):
        return not sub.member.subscriptions.exclude(status="cancelled").filter(end_date__gt=sub.end_date).exists()

    for sub in base.filter(end_date=on + timedelta(days=gym.reminder_days)):
        if is_last_period(sub):
            invoice = getattr(sub, "invoice", None)
            fee = sub.plan.fee - sub.plan.discount if sub.plan.fee else (invoice.membership_fee if invoice else 0)
            count += bool(queue(sub.member, "expiry",
                                [sub.member.full_name, gym.title, fmt(sub.end_date), money(fee), sub.member.member_id],
                                f"expiry:{sub.member_id}:{sub.end_date}"))
    # A three-day window catches up after downtime without messaging long-lapsed members.
    for sub in base.filter(end_date__lt=on, end_date__gte=on - timedelta(days=3)):
        if is_last_period(sub):
            count += bool(queue(sub.member, "expired",
                                [sub.member.full_name, gym.title, fmt(sub.end_date), sub.member.member_id],
                                f"expired:{sub.member_id}:{sub.end_date}"))
    open_invoices = Invoice.objects.filter(status__in=["pending", "partial"], due_date__lt=on,
                                           member__is_deleted=False).select_related("member")
    for invoice in open_invoices:
        cycle = (on - invoice.due_date).days // gym.pending_reminder_every_days
        count += bool(queue(invoice.member, "pending",
                            [invoice.member.full_name, money(invoice.pending_amount), gym.title,
                             invoice.invoice_number], f"pending:{invoice.invoice_number}:{cycle}"))
    return count


def _still_relevant(log):
    """Do not send a reminder that has been overtaken by a renewal or a payment."""
    if log.member.is_deleted or not log.member.whatsapp_opt_in:
        return False
    parts = log.dedupe_key.split(":")
    if log.kind in {"expiry", "expired"}:
        return not log.member.subscriptions.exclude(status="cancelled").filter(end_date__gt=parts[2]).exists()
    if log.kind == "pending":
        return log.member.invoices.filter(invoice_number=parts[1], status__in=["pending", "partial"]).exists()
    return True


def _deliver(log):
    template = MessageTemplate.objects.get(kind=log.kind)
    payload = {"messaging_product": "whatsapp", "to": log.to, "type": "template", "template": {
        "name": template.template_name, "language": {"code": template.language},
        "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in log.parameters]}]}}
    try:
        c = cfg()
        response = requests.post(_graph(f"{c.wa_phone_id}/messages"), json=payload, timeout=15,
                                 headers={"Authorization": f"Bearer {c.wa_token}"})
    except requests.ConnectTimeout:
        return None, "Connection timed out", True
    except requests.ConnectionError:
        return None, "Could not connect to WhatsApp", True
    except requests.RequestException as exc:
        # The request may have reached Meta, so an automatic retry could send twice.
        return None, f"No confirmation ({type(exc).__name__}). Check before retrying.", False
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.ok and data.get("messages"):
        return data["messages"][0]["id"], "", False
    error = data.get("error", {}).get("message", f"HTTP {response.status_code}")
    return None, error, response.status_code == 429 or response.status_code >= 500


def process_queue(limit=50):
    if not config_status()["configured"]:
        return 0
    now = timezone.now()
    MessageLog.objects.filter(status="sending", updated_at__lt=now - timedelta(minutes=10)).update(
        status="failed", error="Interrupted while sending. Check before retrying.")
    sent = 0
    due = MessageLog.objects.filter(status="queued", scheduled_at__lte=now).order_by("scheduled_at")
    for pk in list(due.values_list("pk", flat=True)[:limit]):
        # Atomic claim, so two workers can never send the same message.
        if not MessageLog.objects.filter(pk=pk, status="queued").update(status="sending", updated_at=now):
            continue
        log = MessageLog.objects.select_related("member").get(pk=pk)
        if log.scheduled_at - log.created_at < timedelta(hours=1) and now - log.created_at > timedelta(days=MAX_AGE_DAYS):
            # E.g. queued before credentials were added: do not send a stale backlog.
            log.status, log.error = "skipped", f"Older than {MAX_AGE_DAYS} days."
            log.save()
            continue
        if not _still_relevant(log):
            log.status, log.error = "skipped", "No longer needed (renewed, paid or opted out)."
            log.save()
            continue
        message_id, error, retryable = _deliver(log)
        log.attempts += 1
        log.error = error[:500]
        if message_id:
            log.status, log.wa_message_id, log.sent_at = "sent", message_id, timezone.now()
            sent += 1
        elif retryable and log.attempts < MAX_ATTEMPTS:
            log.status = "queued"
            log.scheduled_at = timezone.now() + timedelta(minutes=2 ** log.attempts)
        else:
            log.status = "failed"
        log.save()
    return sent


def retry(log):
    if log.status != "failed":
        return False
    log.status, log.attempts, log.error, log.scheduled_at = "queued", 0, "", timezone.now()
    log.save()
    return True


def valid_signature(body, header):
    secret = cfg().wa_app_secret
    if not secret or not header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.encode())


def apply_status_updates(payload):
    rank = {"sent": 1, "delivered": 2, "read": 3}
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for status in change.get("value", {}).get("statuses", []):
                log = MessageLog.objects.filter(wa_message_id=status.get("id") or "-").first()
                new = status.get("status")
                if not log:
                    continue
                if new == "failed":
                    errors = status.get("errors") or [{}]
                    log.status, log.error = "failed", str(errors[0].get("title", "Delivery failed"))
                    log.save()
                elif new in rank and rank[new] > rank.get(log.status, 0):
                    log.status = new
                    log.save()
