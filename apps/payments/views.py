import io

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.exports import export
from apps.core.permissions import requires
from apps.core.utils import parse_date, today
from apps.invoices.models import Invoice

from . import services
from .forms import PaymentEditForm, PaymentForm
from .models import Payment


def filtered_payments(request):
    payments = Payment.objects.select_related("member", "invoice", "invoice__subscription")
    q = request.GET.get("q", "").strip()
    if q:
        payments = payments.filter(
            Q(member__full_name__icontains=q) | Q(member__member_id__icontains=q) | Q(member__mobile__icontains=q) |
            Q(receipt_number__icontains=q) | Q(transaction_id__icontains=q) | Q(invoice__invoice_number__icontains=q))
    if request.GET.get("method"):
        payments = payments.filter(method=request.GET["method"])
    if parse_date(request.GET.get("from")):
        payments = payments.filter(paid_on__gte=parse_date(request.GET["from"]))
    if parse_date(request.GET.get("to")):
        payments = payments.filter(paid_on__lte=parse_date(request.GET["to"]))
    return payments


def total_of(queryset):
    return queryset.filter(is_void=False).aggregate(t=Sum("amount"))["t"] or 0


@requires("payments.view")
def index(request):
    payments = filtered_payments(request)
    t = today()
    return render(request, "payments/payments.html", {
        "page": Paginator(payments, 25).get_page(request.GET.get("page")), "filtered_total": total_of(payments),
        "today_total": total_of(Payment.objects.filter(paid_on=t)),
        "month_total": total_of(Payment.objects.filter(paid_on__year=t.year, paid_on__month=t.month)),
        "today": t.isoformat(), "month_start": t.replace(day=1).isoformat()})


@requires("payments.view")
def fees_paid(request):
    payments = filtered_payments(request).filter(is_void=False)
    return render(request, "payments/fees_paid.html", {
        "page": Paginator(payments, 25).get_page(request.GET.get("page")), "total": total_of(payments)})


def pending_invoices(request):
    invoices = Invoice.objects.filter(status__in=["pending", "partial"]).select_related("member", "subscription")
    q = request.GET.get("q", "").strip()
    if q:
        invoices = invoices.filter(Q(member__full_name__icontains=q) | Q(member__member_id__icontains=q) |
                                   Q(member__mobile__icontains=q) | Q(invoice_number__icontains=q))
    if parse_date(request.GET.get("from")):
        invoices = invoices.filter(due_date__gte=parse_date(request.GET["from"]))
    if parse_date(request.GET.get("to")):
        invoices = invoices.filter(due_date__lte=parse_date(request.GET["to"]))
    return invoices.order_by("due_date")


@requires("payments.view")
def fees_pending(request):
    invoices = pending_invoices(request)
    return render(request, "payments/fees_pending.html", {
        "page": Paginator(invoices, 25).get_page(request.GET.get("page")),
        "total": sum((i.pending_amount for i in invoices), 0)})


@requires("payments.view")
def collection_report(request, period):
    t = today()
    day = parse_date(request.GET.get("date"), t)
    payments = Payment.objects.filter(is_void=False).select_related("member", "invoice")
    if period == "monthly":
        payments = payments.filter(paid_on__year=day.year, paid_on__month=day.month)
        title, label = "Monthly collection report", day.strftime("%B %Y")
    else:
        payments = payments.filter(paid_on=day)
        title, label = "Daily collection report", day.strftime("%d %b %Y")
    by_method = payments.values("method").annotate(total=Sum("amount"))
    return export(request, title, [{
        "title": "Collections",
        "columns": ["Receipt", "Date", "Member ID", "Name", "Invoice", "Method", "Amount (Rs)"],
        "rows": [[p.receipt_number, p.paid_on, p.member.member_id, p.member.full_name, p.invoice.invoice_number,
                  p.get_method_display(), p.amount] for p in payments],
        "summary": [(dict(Payment._meta.get_field("method").choices)[m["method"]], m["total"]) for m in by_method]
                   + [("Total (Rs)", total_of(payments))]}], f"collection-{period}-{day}", label)


@requires("payments.record")
def record(request):
    initial = {}
    if request.GET.get("invoice", "").isdigit():
        invoice = Invoice.objects.filter(pk=request.GET["invoice"]).first()
        if invoice:
            initial = {"invoice": invoice.pk, "amount": invoice.pending_amount}
    form = PaymentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        invoice = data.pop("invoice")
        try:
            payment = services.record_payment(invoice, data.pop("amount"), data.pop("method"), request.user, **data)
        except ValueError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Payment saved. Receipt {payment.receipt_number}.")
            return redirect("receipt", payment.pk)
    return render(request, "payments/record_payment.html", {"form": form})


@requires("payments.edit")
def edit(request, pk):
    payment = get_object_or_404(Payment.objects.select_related("member", "invoice"), pk=pk)
    form = PaymentEditForm(request.POST or None, initial={
        f: getattr(payment, f) for f in ["amount", "method", "transaction_id", "paid_on", "notes"]})
    if request.method == "POST":
        try:
            if "void" in request.POST:
                services.edit_payment(pk, request.user, request.POST.get("reason", ""), is_void=True)
                messages.success(request, "Payment voided. The invoice balance has been restored.")
                return redirect("payments")
            if form.is_valid():
                data = dict(form.cleaned_data)
                services.edit_payment(pk, request.user, data.pop("reason"), **data)
                messages.success(request, "Payment corrected.")
                return redirect("payment_edit", pk)
        except ValueError as exc:
            messages.error(request, str(exc))
    return render(request, "payments/edit_payment.html", {"payment": payment, "form": form,
                                                          "audits": payment.audits.select_related("changed_by")})


def receipt_response(request, payment, portal=False):
    if request.GET.get("format") == "pdf":
        response = HttpResponse(receipt_pdf(payment), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{payment.receipt_number}.pdf"'
        return response
    return render(request, "payments/payment_receipt.html", {"payment": payment, "portal": portal})


def receipt_pdf(payment):
    from apps.core.pdf import report_pdf

    invoice = payment.invoice
    rows = [["Receipt number", payment.receipt_number], ["Date", payment.paid_on],
            ["Member", f"{payment.member.full_name} ({payment.member.member_id})"],
            ["Mobile", payment.member.mobile], ["Invoice", invoice.invoice_number],
            ["Plan", invoice.subscription.plan_name], ["Payment method", payment.get_method_display()],
            ["Transaction ID", payment.transaction_id], ["Amount received (Rs)", payment.amount],
            ["Invoice total (Rs)", invoice.total], ["Paid to date (Rs)", invoice.amount_paid],
            ["Balance pending (Rs)", invoice.pending_amount]]
    title = "Payment receipt (VOID)" if payment.is_void else "Payment receipt"
    return report_pdf(title, payment.receipt_number, [{"title": "Details", "columns": ["Item", "Value"], "rows": rows}])


@requires("payments.view")
def receipt(request, pk):
    return receipt_response(request, get_object_or_404(Payment.objects.select_related("member", "invoice"), pk=pk))
