from decimal import Decimal

from django.db import transaction

from apps.core.utils import log, today
from apps.invoices.models import Invoice
from apps.invoices.services import recalculate

from .models import Payment, PaymentAudit


def _check_reference(method, reference, exclude=None):
    if reference and Payment.objects.filter(method=method, transaction_id=reference, is_void=False).exclude(
            pk=exclude).exists():
        raise ValueError("A payment with this transaction ID is already recorded.")


@transaction.atomic
def record_payment(invoice, amount, method, actor, transaction_id="", paid_on=None, notes=""):
    from apps.whatsapp.services import queue_payment

    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    amount = Decimal(amount).quantize(Decimal("0.01"))
    paid_on = paid_on or today()
    transaction_id = (transaction_id or "").strip()
    if invoice.status == "cancelled":
        raise ValueError("This invoice is cancelled.")
    if amount <= 0:
        raise ValueError("Amount must be more than zero.")
    if amount > invoice.pending_amount:
        raise ValueError(f"Amount is more than the pending ₹{invoice.pending_amount}.")
    if paid_on > today():
        raise ValueError("Payment date cannot be in the future.")
    _check_reference(method, transaction_id)
    payment = Payment.objects.create(invoice=invoice, member=invoice.member, amount=amount, method=method,
                                     transaction_id=transaction_id, paid_on=paid_on, notes=notes, recorded_by=actor)
    recalculate(invoice)
    log(actor, "Recorded payment", payment.receipt_number, f"Rs {amount} for {invoice.invoice_number}")
    queue_payment(payment)
    return payment


def _snapshot(payment):
    return {"amount": str(payment.amount), "method": payment.method, "transaction_id": payment.transaction_id,
            "paid_on": payment.paid_on.isoformat(), "notes": payment.notes, "void": payment.is_void}


@transaction.atomic
def edit_payment(payment_pk, actor, reason, **changes):
    """Corrections and voids keep the old values in the audit trail. Payments are never deleted."""
    payment = Payment.objects.select_for_update().get(pk=payment_pk)
    invoice = Invoice.objects.select_for_update().get(pk=payment.invoice_id)
    if not (reason or "").strip():
        raise ValueError("A reason is required.")
    if payment.is_void:
        raise ValueError("A voided payment cannot be changed.")
    before = _snapshot(payment)
    for name in ["amount", "method", "transaction_id", "paid_on", "notes", "is_void"]:
        if name in changes:
            setattr(payment, name, changes[name])
    payment.transaction_id = (payment.transaction_id or "").strip()
    if not payment.is_void:
        others = invoice.amount_paid - Decimal(before["amount"])
        if payment.amount <= 0 or others + payment.amount > invoice.total:
            raise ValueError("Amount must be above zero and not exceed the invoice total.")
        if payment.paid_on > today():
            raise ValueError("Payment date cannot be in the future.")
        _check_reference(payment.method, payment.transaction_id, payment.pk)
    payment.save()
    PaymentAudit.objects.create(payment=payment, changed_by=actor, before=before, after=_snapshot(payment),
                                reason=reason.strip()[:200])
    recalculate(invoice)
    log(actor, "Voided payment" if payment.is_void else "Edited payment", payment.receipt_number, reason)
    return payment
