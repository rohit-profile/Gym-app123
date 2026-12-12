from django.db.models import Sum

from apps.core.utils import today
from apps.invoices.models import Invoice
from apps.payments.models import Payment

from .models import Expense


def _sum(queryset, field="amount"):
    return queryset.aggregate(t=Sum(field))["t"] or 0


def finance_summary():
    """Revenue is money actually received (cash basis), not invoiced amounts."""
    t = today()
    payments = Payment.objects.filter(is_void=False)
    expenses = Expense.objects.filter(is_deleted=False)
    open_invoices = Invoice.objects.filter(status__in=["pending", "partial"])
    revenue, spent = _sum(payments), _sum(expenses)
    month_revenue = _sum(payments.filter(paid_on__year=t.year, paid_on__month=t.month))
    month_spent = _sum(expenses.filter(payment_date__year=t.year, payment_date__month=t.month))
    return {
        "total_revenue": revenue, "monthly_revenue": month_revenue,
        "daily_revenue": _sum(payments.filter(paid_on=t)),
        "total_expenses": spent, "monthly_expenses": month_spent,
        "net_profit": revenue - spent, "monthly_profit": month_revenue - month_spent,
        "pending_revenue": _sum(open_invoices, "total") - _sum(open_invoices, "amount_paid"),
    }
