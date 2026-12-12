from decimal import Decimal

from django.db import models
from django.utils import timezone

from apps.core.models import Sequence
from apps.core.utils import today

AMOUNT = {"max_digits": 10, "decimal_places": 2, "default": 0}


class Invoice(models.Model):
    STATUSES = [("paid", "Paid"), ("partial", "Partial"), ("pending", "Pending"), ("cancelled", "Cancelled")]

    invoice_number = models.CharField(max_length=24, unique=True, editable=False)
    member = models.ForeignKey("members.Member", on_delete=models.PROTECT, related_name="invoices")
    subscription = models.OneToOneField("membership.Subscription", on_delete=models.PROTECT, related_name="invoice")
    issued_at = models.DateTimeField(default=timezone.now, db_index=True)
    due_date = models.DateField()
    membership_fee = models.DecimalField(**AMOUNT)
    registration_fee = models.DecimalField(**AMOUNT)
    pt_charge = models.DecimalField(**AMOUNT)
    services_charge = models.DecimalField(**AMOUNT)
    discount = models.DecimalField(**AMOUNT)
    coupon_discount = models.DecimalField(**AMOUNT)
    subtotal = models.DecimalField(**AMOUNT)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    cgst = models.DecimalField(**AMOUNT)
    sgst = models.DecimalField(**AMOUNT)
    igst = models.DecimalField(**AMOUNT)
    total = models.DecimalField(**AMOUNT)
    amount_paid = models.DecimalField(**AMOUNT)
    status = models.CharField(max_length=10, choices=STATUSES, default="pending", db_index=True)

    class Meta:
        ordering = ["-issued_at", "-id"]

    def __str__(self):
        return self.invoice_number

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            self.invoice_number = Sequence.next("invoice", f"INV-{today():%Y}-", 5)
        super().save(*args, **kwargs)

    @property
    def gst_amount(self):
        return self.cgst + self.sgst + self.igst

    @property
    def pending_amount(self):
        if self.status == "cancelled":
            return Decimal("0.00")
        return self.total - self.amount_paid

    @property
    def days_overdue(self):
        return max((today() - self.due_date).days, 0) if self.pending_amount > 0 else 0

    @property
    def fee_state(self):
        """Colour state for the fee screens: paid, pending, due_soon or expired."""
        if self.pending_amount <= 0:
            return "paid"
        if self.subscription.end_date < today():
            return "expired"
        if self.due_date >= today():
            return "due_soon"
        return "pending"

    @property
    def active_payments(self):
        return [p for p in self.payments.all() if not p.is_void]
