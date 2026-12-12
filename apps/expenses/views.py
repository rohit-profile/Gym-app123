from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.exports import export
from apps.core.permissions import requires
from apps.core.utils import log, parse_date

from .forms import ExpenseForm
from .models import Expense
from .services import finance_summary


def filtered(request):
    expenses = Expense.objects.filter(is_deleted=False)
    g = request.GET
    if g.get("q"):
        expenses = expenses.filter(Q(name__icontains=g["q"]) | Q(description__icontains=g["q"]) |
                                   Q(expense_id__icontains=g["q"]))
    if g.get("category"):
        expenses = expenses.filter(category=g["category"])
    if parse_date(g.get("from")):
        expenses = expenses.filter(payment_date__gte=parse_date(g["from"]))
    if parse_date(g.get("to")):
        expenses = expenses.filter(payment_date__lte=parse_date(g["to"]))
    return expenses


@requires("expenses.manage")
def index(request, pk=None):
    instance = get_object_or_404(Expense, pk=pk, is_deleted=False) if pk else None
    form = ExpenseForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        expense = form.save()
        log(request.user, "Edited expense" if pk else "Added expense", expense.expense_id,
            f"{expense.name} Rs {expense.amount}")
        messages.success(request, "Expense saved.")
        return redirect("expenses")
    expenses = filtered(request)
    return render(request, "expenses/expenses.html", {
        "form": form, "editing": instance, "summary": finance_summary(),
        "page": Paginator(expenses, 20).get_page(request.GET.get("page")),
        "filtered_total": expenses.aggregate(t=Sum("amount"))["t"] or 0, "categories": Expense.CATEGORIES})


@requires("expenses.manage")
@require_POST
def delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk, is_deleted=False)
    expense.is_deleted = True
    expense.save()
    log(request.user, "Deleted expense", expense.expense_id, expense.name)
    messages.success(request, "Expense deleted.")
    return redirect("expenses")


@requires("expenses.manage")
def report(request):
    expenses = filtered(request)
    return export(request, "Expense report", [{
        "title": "Expenses",
        "columns": ["Expense ID", "Date", "Name", "Category", "Method", "Amount (Rs)"],
        "rows": [[e.expense_id, e.payment_date, e.name, e.get_category_display(), e.get_method_display(), e.amount]
                 for e in expenses],
        "summary": [("Total (Rs)", expenses.aggregate(t=Sum("amount"))["t"] or 0)]}], "expenses")
