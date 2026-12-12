"""Today's to-do list for the front desk: who to call or message, and why."""
from datetime import timedelta

from apps.core.permissions import has_perm
from apps.core.utils import today
from apps.invoices.models import Invoice
from apps.members.models import Member
from apps.membership.models import Subscription
from apps.settings_app.models import GymSettings

LIMIT = 8


def followups(user):
    t, gym = today(), GymSettings.load()
    result = {"expiring": [], "expired": [], "pending": [], "birthdays": [], "inactive": []}
    if has_perm(user, "members.view"):
        subs = (Subscription.objects.filter(status="active", member__is_deleted=False,
                                            end_date__gte=t, end_date__lte=t + timedelta(days=gym.expiring_soon_days))
                .select_related("member").order_by("end_date"))
        # Skip anyone who has already renewed (their latest end date is later than this one).
        result["expiring"] = [s for s in subs[:40] if s.member.expiry_date == s.end_date][:LIMIT]
        lapsed = (Subscription.objects.filter(status="active", member__is_deleted=False, member__status="active",
                                              end_date__lt=t, end_date__gte=t - timedelta(days=14))
                  .select_related("member").order_by("-end_date"))
        result["expired"] = [s for s in lapsed[:40] if s.member.expiry_date == s.end_date][:LIMIT]
        result["birthdays"] = list(Member.objects.live().filter(
            status="active", date_of_birth__month=t.month, date_of_birth__day=t.day)[:LIMIT])
        quiet_since = t - timedelta(days=10)
        quiet = (Member.objects.live().filter(status="active", joining_date__lt=quiet_since)
                 .exclude(attendance__date__gte=quiet_since).order_by("full_name"))
        result["inactive"] = [m for m in quiet[:60] if m.membership_status == "active"][:LIMIT]
    if has_perm(user, "payments.view"):
        result["pending"] = list(Invoice.objects.filter(status__in=["pending", "partial"], member__is_deleted=False)
                                 .select_related("member").order_by("due_date")[:LIMIT])
    result["total"] = sum(len(v) for v in result.values())
    return result
