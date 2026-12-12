from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Sum

from apps.core.utils import today
from apps.settings_app.models import GymSettings

from .models import Invoice

PAISA = Decimal("0.01")


def calculate(membership_fee, registration_fee=0, pt_charge=0, services_charge=0, discount=0,
              coupon_discount=0, gym=None):
    gym = gym or GymSettings.load()
    values = [Decimal(v or 0).quantize(PAISA) for v in
              (membership_fee, registration_fee, pt_charge, services_charge, discount, coupon_discount)]
    if any(v < 0 for v in values):
        raise ValueError("Charges and discounts cannot be negative.")
    membership_fee, registration_fee, pt_charge, services_charge, discount, coupon_discount = values
    gross = membership_fee + registration_fee + pt_charge + services_charge
    subtotal = gross - discount - coupon_discount
    if subtotal < 0:
        raise ValueError("Discounts cannot be larger than the charges.")
    rate = gym.gst_rate if gym.gst_enabled else Decimal("0")
    cgst = sgst = igst = Decimal("0.00")
    if rate:
        if gym.gst_interstate:
            igst = (subtotal * rate / 100).quantize(PAISA, ROUND_HALF_UP)
        else:
            cgst = sgst = (subtotal * rate / 200).quantize(PAISA, ROUND_HALF_UP)
    return {"membership_fee": membership_fee, "registration_fee": registration_fee, "pt_charge": pt_charge,
            "services_charge": services_charge, "discount": discount, "coupon_discount": coupon_discount,
            "subtotal": subtotal, "gst_rate": rate, "cgst": cgst, "sgst": sgst, "igst": igst,
            "total": subtotal + cgst + sgst + igst}


def create_invoice(subscription, **charges):
    amounts = calculate(**charges)
    invoice = Invoice(member=subscription.member, subscription=subscription,
                      due_date=max(subscription.start_date, today()), **amounts)
    # A genuinely free membership has nothing outstanding.
    invoice.status = "paid" if amounts["total"] == 0 else "pending"
    invoice.save()
    return invoice


def recalculate(invoice):
    """The only place amount_paid and status are written: always from payment records."""
    paid = invoice.payments.filter(is_void=False).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    invoice.amount_paid = paid
    if invoice.status != "cancelled" or paid:
        if paid >= invoice.total:
            invoice.status = "paid"
        else:
            invoice.status = "partial" if paid else "pending"
    invoice.save()
