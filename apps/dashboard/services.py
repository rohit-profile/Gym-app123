from datetime import timedelta

from dateutil.relativedelta import relativedelta
from django.db.models import Count, F, Max, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.attendance.models import Attendance
from apps.attendance.services import stats as attendance_stats
from apps.core.models import ActivityLog
from apps.core.utils import today
from apps.expenses.models import Expense
from apps.expenses.services import finance_summary
from apps.invoices.models import Invoice
from apps.members.models import Member
from apps.payments.models import Payment
from apps.settings_app.models import GymSettings


def member_stats():
    t = today()
    soon = t + timedelta(days=GymSettings.load().expiring_soon_days)
    live = Member.objects.live()
    ends = live.annotate(last_end=Max("subscriptions__end_date", filter=~Q(subscriptions__status="cancelled")))
    active = live.filter(status="active", subscriptions__status="active", subscriptions__start_date__lte=t,
                         subscriptions__end_date__gte=t).distinct().count()
    total = live.count()
    return {
        "total": total, "active": active, "inactive": total - active,
        "new_month": live.filter(joining_date__year=t.year, joining_date__month=t.month).count(),
        "expiring": ends.filter(status="active", last_end__gte=t, last_end__lte=soon).count(),
        "expired": ends.filter(last_end__lt=t).count(),
    }


def fee_stats():
    t = today()
    payments = Payment.objects.filter(is_void=False)
    open_invoices = Invoice.objects.filter(status__in=["pending", "partial"], member__is_deleted=False)
    pending_members = open_invoices.values("member").distinct().count()
    billed = Invoice.objects.exclude(status="cancelled").filter(member__is_deleted=False)
    paid_members = billed.exclude(member__in=open_invoices.values("member")).values("member").distinct().count()
    return {
        "paid_members": paid_members, "pending_members": pending_members,
        "today": payments.filter(paid_on=t).aggregate(s=Sum("amount"))["s"] or 0,
        "month": payments.filter(paid_on__year=t.year, paid_on__month=t.month).aggregate(s=Sum("amount"))["s"] or 0,
        "pending_total": Invoice.objects.filter(status__in=["pending", "partial"]).aggregate(
            s=Sum(F("total") - F("amount_paid")))["s"] or 0,
    }


def invoice_stats():
    live = Invoice.objects.exclude(status="cancelled")
    return live.aggregate(total=Count("id"), paid=Count("id", filter=Q(status="paid")),
                          pending=Count("id", filter=Q(status="pending")),
                          partial=Count("id", filter=Q(status="partial")),
                          today=Count("id", filter=Q(issued_at__date=today())))


def snapshot(include_finance):
    data = {"members": member_stats(), "attendance": attendance_stats()}
    if include_finance:
        data.update({"fees": fee_stats(), "finance": finance_summary(), "invoices": invoice_stats()})
    return data


def _monthly(queryset, field, value, months):
    rows = queryset.annotate(m=TruncMonth(field)).values("m").annotate(v=value).order_by()
    found = {}
    for row in rows:
        if row["m"] is None:
            continue
        found[(row["m"].year, row["m"].month)] = float(row["v"] or 0)
    return [found.get((m.year, m.month), 0) for m in months]


def charts(include_finance):
    t = today()
    months = [t.replace(day=1) - relativedelta(months=i) for i in range(11, -1, -1)]
    days = [t - timedelta(days=i) for i in range(13, -1, -1)]
    visits = dict(Attendance.objects.filter(date__gte=days[0]).values_list("date").annotate(Count("id")).order_by())
    data = {
        "months": [m.strftime("%b %y") for m in months],
        "days": [d.strftime("%d %b") for d in days],
        "attendance": [visits.get(d, 0) for d in days],
        "registrations": _monthly(Member.objects.live().filter(joining_date__gte=months[0]), "joining_date",
                                  Count("id"), months),
    }
    if include_finance:
        revenue = _monthly(Payment.objects.filter(is_void=False, paid_on__gte=months[0]), "paid_on",
                           Sum("amount"), months)
        expenses = _monthly(Expense.objects.filter(is_deleted=False, payment_date__gte=months[0]), "payment_date",
                            Sum("amount"), months)
        billed = _monthly(Invoice.objects.exclude(status="cancelled").filter(
            issued_at__gte=timezone.make_aware(timezone.datetime(months[0].year, months[0].month, 1))),
            "issued_at", Sum("total"), months)
        data.update({"revenue": revenue, "expenses": expenses, "billed": billed,
                     "profit": [r - e for r, e in zip(revenue, expenses)]})
    return data


def recent(include_finance):
    data = {"registrations": Member.objects.live()[:6],
            "visits": Attendance.objects.select_related("member")[:6]}
    if include_finance:
        data["payments"] = Payment.objects.filter(is_void=False).select_related("member")[:6]
        data["activities"] = ActivityLog.objects.select_related("user")[:8]
    return data
