import secrets

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import Sequence
from apps.core.utils import today


def new_token():
    return secrets.token_urlsafe(24)


class MemberQuerySet(models.QuerySet):
    def live(self):
        return self.filter(is_deleted=False)


class Member(models.Model):
    GENDERS = [("male", "Male"), ("female", "Female"), ("other", "Other")]
    STATUSES = [("active", "Active"), ("inactive", "Inactive")]

    member_id = models.CharField(max_length=20, unique=True, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="member_profile")
    full_name = models.CharField(max_length=100)
    photo = models.ImageField("Profile photo", upload_to="member_photos/", blank=True)
    mobile = models.CharField("Mobile number", max_length=16)
    whatsapp = models.CharField("WhatsApp number", max_length=16, blank=True)
    whatsapp_opt_in = models.BooleanField("Member agreed to receive WhatsApp messages", default=True)
    email = models.EmailField("Email ID", blank=True)
    gender = models.CharField(max_length=10, choices=GENDERS, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    age_entered = models.PositiveSmallIntegerField("Age (if no date of birth)", null=True, blank=True)
    address = models.TextField(blank=True)
    joining_date = models.DateField()
    emergency_contact = models.CharField(max_length=100, blank=True)
    health_notes = models.TextField(blank=True)
    status = models.CharField("Member status", max_length=10, choices=STATUSES, default="active")
    qr_token = models.CharField(max_length=64, unique=True, default=new_token, editable=False)
    is_deleted = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = MemberQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["mobile"], condition=Q(is_deleted=False),
                                               name="unique_live_member_mobile")]

    def __str__(self):
        return f"{self.full_name} ({self.member_id})"

    def save(self, *args, **kwargs):
        if not self.member_id:
            self.member_id = Sequence.next("member", "RG-", 5)
        super().save(*args, **kwargs)

    @property
    def age(self):
        if self.date_of_birth:
            t = today()
            return t.year - self.date_of_birth.year - ((t.month, t.day) < (self.date_of_birth.month, self.date_of_birth.day))
        return self.age_entered

    @property
    def current_subscription(self):
        """The subscription covering today, else the next upcoming one, else the latest."""
        subs = [s for s in self.subscriptions.all() if s.status != "cancelled"]
        if not subs:
            return None
        t = today()
        covering = [s for s in subs if s.start_date <= t <= s.end_date]
        if covering:
            return max(covering, key=lambda s: s.end_date)
        upcoming = [s for s in subs if s.start_date > t]
        if upcoming:
            return min(upcoming, key=lambda s: s.start_date)
        return max(subs, key=lambda s: s.end_date)

    @property
    def expiry_date(self):
        """End of the last paid-for or booked period, including advance renewals."""
        ends = [s.end_date for s in self.subscriptions.all() if s.status != "cancelled"]
        return max(ends) if ends else None

    @property
    def membership_status(self):
        sub = self.current_subscription
        if self.status != "active":
            return "inactive"
        return sub.state if sub else "none"

    @property
    def pending_amount(self):
        return sum((i.pending_amount for i in self.invoices.all() if i.status != "cancelled"), 0)

    @property
    def payment_status(self):
        invoices = [i for i in self.invoices.all() if i.status != "cancelled"]
        if not invoices:
            return "none"
        if not self.pending_amount:
            return "paid"
        return "partial" if any(i.amount_paid for i in invoices) else "pending"
