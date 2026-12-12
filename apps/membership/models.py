from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import Sequence
from apps.core.utils import today

MONEY = {"max_digits": 10, "decimal_places": 2, "default": 0, "validators": [MinValueValidator(0)]}


class Plan(models.Model):
    UNITS = [("months", "Months"), ("days", "Days")]

    name = models.CharField("Plan name", max_length=60, unique=True)
    membership_type = models.CharField(max_length=40, default="General")
    duration = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    duration_unit = models.CharField(max_length=6, choices=UNITS, default="months")
    fee = models.DecimalField("Membership fee", **MONEY)
    discount = models.DecimalField(**MONEY)
    description = models.TextField(blank=True)
    access_type = models.CharField("Gym access type", max_length=60, default="Full access")
    personal_training = models.BooleanField(default=False)
    pt_charge = models.DecimalField("Personal training charges", **MONEY)
    locker = models.BooleanField("Locker facility", default=False)
    additional_services = models.CharField(max_length=200, blank=True)
    services_charge = models.DecimalField("Additional services charges", **MONEY)
    is_active = models.BooleanField("Active", default=True)

    class Meta:
        ordering = ["duration_unit", "duration", "name"]

    def __str__(self):
        return self.name

    @property
    def cycle(self):
        if self.duration_unit == "months":
            return {1: "Monthly", 3: "Quarterly", 6: "Half-Yearly", 12: "Yearly"}.get(self.duration, "Custom")
        return "Custom"

    @property
    def duration_label(self):
        unit = self.duration_unit if self.duration != 1 else self.duration_unit[:-1]
        return f"{self.duration} {unit}"


class Subscription(models.Model):
    STATUSES = [("active", "Active"), ("frozen", "Frozen"), ("cancelled", "Cancelled")]

    subscription_id = models.CharField(max_length=20, unique=True, editable=False)
    member = models.ForeignKey("members.Member", on_delete=models.PROTECT, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    # Snapshots, so editing a plan never rewrites history.
    plan_name = models.CharField(max_length=60)
    membership_type = models.CharField(max_length=40)
    cycle = models.CharField(max_length=12)
    duration_label = models.CharField(max_length=20)
    access_type = models.CharField(max_length=60)
    personal_training = models.BooleanField(default=False)
    locker = models.BooleanField(default=False)
    additional_services = models.CharField(max_length=200, blank=True)

    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUSES, default="active")
    frozen_on = models.DateField(null=True, blank=True)
    kind = models.CharField(max_length=10, choices=[("new", "New"), ("renewal", "Renewal")], default="new")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-start_date", "-id"]

    def __str__(self):
        return f"{self.subscription_id} {self.plan_name}"

    def save(self, *args, **kwargs):
        if not self.subscription_id:
            self.subscription_id = Sequence.next("subscription", "SUB-", 6)
        super().save(*args, **kwargs)

    @property
    def state(self):
        if self.status != "active":
            return self.status
        t = today()
        if self.start_date > t:
            return "upcoming"
        return "expired" if self.end_date < t else "active"

    @property
    def next_renewal_date(self):
        from datetime import timedelta
        return self.end_date + timedelta(days=1)


class SubscriptionEvent(models.Model):
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name="events")
    event = models.CharField(max_length=20)
    details = models.CharField(max_length=200, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
