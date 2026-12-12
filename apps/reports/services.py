from collections import defaultdict

from django.db.models import Max, Q
from django.utils import timezone

from apps.attendance.models import Attendance
from apps.core.templatetags.gym import duration
from apps.core.utils import today
from apps.expenses.models import Expense
from apps.invoices.models import Invoice
from apps.members.models import Member
from apps.membership.models import Subscription
from apps.payments.models import Payment


def _between(queryset, field, start, end):
    if start:
        queryset = queryset.filter(**{f"{field}__gte": start})
    if end:
        queryset = queryset.filter(**{f"{field}__lte": end})
    return queryset


def _revenue(start, end, pattern, label):
    totals, counts = defaultdict(int), defaultdict(int)
    for p in _between(Payment.objects.filter(is_void=False), "paid_on", start, end).order_by("paid_on"):
        key = p.paid_on.strftime(pattern)
        totals[key] += p.amount
        counts[key] += 1
    return ([label, "Payments", "Revenue (Rs)"], [[k, counts[k], v] for k, v in totals.items()],
            [("Total revenue (Rs)", sum(totals.values()))])


def daily_revenue(start, end):
    return _revenue(start, end, "%d %b %Y", "Date")


def monthly_revenue(start, end):
    return _revenue(start, end, "%b %Y", "Month")


def yearly_revenue(start, end):
    return _revenue(start, end, "%Y", "Year")


def fees_paid(start, end):
    rows = _between(Payment.objects.filter(is_void=False), "paid_on", start, end).select_related("member", "invoice")
    return (["Receipt", "Date", "Member ID", "Name", "Mobile", "Invoice", "Method", "Amount (Rs)"],
            [[p.receipt_number, p.paid_on, p.member.member_id, p.member.full_name, p.member.mobile,
              p.invoice.invoice_number, p.get_method_display(), p.amount] for p in rows],
            [("Total (Rs)", sum(p.amount for p in rows))])


def fees_pending(start, end):
    rows = _between(Invoice.objects.filter(status__in=["pending", "partial"]), "due_date", start, end)
    rows = rows.select_related("member").order_by("due_date")
    return (["Invoice", "Member ID", "Name", "Mobile", "Due date", "Days overdue", "Pending (Rs)"],
            [[i.invoice_number, i.member.member_id, i.member.full_name, i.member.mobile, i.due_date,
              i.days_overdue, i.pending_amount] for i in rows],
            [("Total pending (Rs)", sum(i.pending_amount for i in rows))])


def _members(queryset):
    queryset = queryset.prefetch_related("subscriptions")
    rows = [[m.member_id, m.full_name, m.mobile, m.joining_date,
             m.current_subscription.plan_name if m.current_subscription else "", m.expiry_date] for m in queryset]
    return ["Member ID", "Name", "Mobile", "Joined", "Plan", "Expiry"], rows, [("Members", len(rows))]


def active_members(start, end):
    t = today()
    return _members(Member.objects.live().filter(
        status="active", subscriptions__status="active", subscriptions__start_date__lte=t,
        subscriptions__end_date__gte=t).distinct())


def expired_members(start, end):
    members = Member.objects.live().annotate(last_end=Max(
        "subscriptions__end_date", filter=~Q(subscriptions__status="cancelled"))).filter(last_end__lt=today())
    return _members(_between(members, "last_end", start, end))


def registrations(start, end):
    return _members(_between(Member.objects.live(), "joining_date", start, end))


def attendance(start, end):
    rows = _between(Attendance.objects.select_related("member"), "date", start, end)
    return (["Date", "Member ID", "Name", "Check-in", "Check-out", "Duration", "Type"],
            [[a.date, a.member.member_id, a.member.full_name, a.check_in, a.check_out,
              duration(a.duration_minutes), a.get_checkout_type_display()] for a in rows],
            [("Visits", rows.count())])


def expenses(start, end):
    rows = _between(Expense.objects.filter(is_deleted=False), "payment_date", start, end)
    return (["Expense ID", "Date", "Name", "Category", "Method", "Amount (Rs)"],
            [[e.expense_id, e.payment_date, e.name, e.get_category_display(), e.get_method_display(), e.amount]
             for e in rows], [("Total (Rs)", sum(e.amount for e in rows))])


def profit_loss(start, end):
    months = defaultdict(lambda: [0, 0])
    for p in _between(Payment.objects.filter(is_void=False), "paid_on", start, end):
        months[(p.paid_on.year, p.paid_on.month)][0] += p.amount
    for e in _between(Expense.objects.filter(is_deleted=False), "payment_date", start, end):
        months[(e.payment_date.year, e.payment_date.month)][1] += e.amount
    rows = [[f"{m:02d}/{y}", r, x, r - x] for (y, m), (r, x) in sorted(months.items())]
    return (["Month", "Revenue (Rs)", "Expenses (Rs)", "Profit / Loss (Rs)"], rows,
            [("Revenue (Rs)", sum(r[1] for r in rows)), ("Expenses (Rs)", sum(r[2] for r in rows)),
             ("Net profit (Rs)", sum(r[3] for r in rows))])


def invoices(start, end):
    rows = _between(Invoice.objects.select_related("member", "subscription"), "issued_at__date", start, end)
    live = [i for i in rows if i.status != "cancelled"]
    return (["Invoice", "Date", "Member ID", "Name", "Plan", "GST (Rs)", "Total (Rs)", "Paid (Rs)", "Status"],
            [[i.invoice_number, timezone.localtime(i.issued_at).date(), i.member.member_id, i.member.full_name,
              i.subscription.plan_name, i.gst_amount, i.total, i.amount_paid, i.get_status_display()] for i in rows],
            [("Invoiced (Rs)", sum(i.total for i in live)), ("GST (Rs)", sum(i.gst_amount for i in live)),
             ("Received (Rs)", sum(i.amount_paid for i in live))])


def subscriptions(start, end):
    rows = _between(Subscription.objects.select_related("member"), "start_date", start, end)
    return (["Subscription", "Member ID", "Name", "Plan", "Start", "End", "Kind", "Status"],
            [[s.subscription_id, s.member.member_id, s.member.full_name, s.plan_name, s.start_date, s.end_date,
              s.kind.title(), s.state.title()] for s in rows], [("Subscriptions", rows.count())])


REPORTS = {
    "daily-revenue": ("Daily revenue", daily_revenue), "monthly-revenue": ("Monthly revenue", monthly_revenue),
    "yearly-revenue": ("Yearly revenue", yearly_revenue), "fees-paid": ("Fees paid", fees_paid),
    "fees-pending": ("Fees pending", fees_pending), "active-members": ("Active members", active_members),
    "expired-members": ("Expired members", expired_members), "registrations": ("New registrations", registrations),
    "attendance": ("Attendance", attendance), "expenses": ("Expenses", expenses),
    "profit-loss": ("Profit and loss", profit_loss), "invoices": ("Invoice report", invoices),
    "subscriptions": ("Subscription report", subscriptions),
}


def build(slug, start=None, end=None, search=""):
    title, builder = REPORTS[slug]
    columns, rows, summary = builder(start, end)
    if search:
        needle = search.lower()
        rows = [r for r in rows if any(needle in str(c).lower() for c in r)]
        summary = [("Matching rows", len(rows))]
    return title, {"title": title, "columns": columns, "rows": rows, "summary": summary}
