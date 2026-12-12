from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import Sequence
from apps.core.utils import today

METHODS = [("cash", "Cash"), ("upi", "UPI"), ("card", "Card"), ("bank", "Bank Transfer")]


class Payment(models.Model):
    receipt_number = models.CharField(max_length=24, unique=True, editable=False)
    invoice = models.ForeignKey("invoices.Invoice", on_delete=models.PROTECT, related_name="payments")
    member = models.ForeignKey("members.Member", on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=6, choices=METHODS)
    transaction_id = models.CharField(max_length=80, blank=True)
    paid_on = models.DateField(db_index=True)
    notes = models.CharField(max_length=200, blank=True)
    is_void = models.BooleanField(default=False)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_on", "-id"]
        constraints = [models.UniqueConstraint(
            fields=["method", "transaction_id"], condition=Q(is_void=False) & ~Q(transaction_id=""),
            name="unique_live_transaction_reference")]

    def __str__(self):
        return self.receipt_number

    def save(self, *args, **kwargs):
        if not self.receipt_number:
            self.receipt_number = Sequence.next("receipt", f"RCP-{today():%Y}-", 5)
        super().save(*args, **kwargs)


class PaymentAudit(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="audits")
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    before = models.JSONField()
    after = models.JSONField()
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
