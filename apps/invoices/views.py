from django.core import signing
from django.core.paginator import Paginator
from django.db.models import Count, F, Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.conf import settings

from apps.core.permissions import requires
from apps.core.utils import parse_date, rate_limited, today
from apps.membership.models import Plan
from apps.settings_app.models import GymSettings

from .models import Invoice
from .pdf import invoice_pdf

SHARE_SALT = "invoice-share"
SHARE_DAYS = 7


def queryset():
    return Invoice.objects.select_related("member", "subscription").prefetch_related("payments")


@requires("invoices.view")
def invoice_list(request):
    invoices = queryset()
    g = request.GET
    if g.get("number"):
        invoices = invoices.filter(invoice_number__icontains=g["number"].strip())
    if g.get("name"):
        invoices = invoices.filter(member__full_name__icontains=g["name"].strip())
    if g.get("member_id"):
        invoices = invoices.filter(member__member_id__icontains=g["member_id"].strip())
    if g.get("status"):
        invoices = invoices.filter(status=g["status"])
    if g.get("plan", "").isdigit():
        invoices = invoices.filter(subscription__plan_id=g["plan"])
    if parse_date(g.get("from")):
        invoices = invoices.filter(issued_at__date__gte=parse_date(g["from"]))
    if parse_date(g.get("to")):
        invoices = invoices.filter(issued_at__date__lte=parse_date(g["to"]))
    t = today()
    live = Invoice.objects.exclude(status="cancelled")
    stats = live.aggregate(
        count=Count("id"), paid=Count("id", filter=Q(status="paid")), pending=Count("id", filter=Q(status="pending")),
        partial=Count("id", filter=Q(status="partial")), amount=Sum("total"), received=Sum("amount_paid"),
        due=Sum(F("total") - F("amount_paid")), today=Count("id", filter=Q(issued_at__date=t)),
        month=Count("id", filter=Q(issued_at__year=t.year, issued_at__month=t.month)))
    return render(request, "invoices/invoice_list.html", {
        "page": Paginator(invoices, 25).get_page(g.get("page")), "stats": stats, "plans": Plan.objects.all()})


def share_url(invoice):
    token = signing.dumps(invoice.pk, salt=SHARE_SALT)
    return f"{settings.SITE_URL}/invoices/shared/{token}/"


def invoice_response(request, invoice, portal=False):
    """Preview, print or PDF for a staff member or the invoice's own member."""
    template = request.GET.get("template")
    gym = GymSettings.load()
    if template not in dict(GymSettings.TEMPLATES):
        template = gym.invoice_template
    if request.GET.get("format") == "pdf":
        response = HttpResponse(invoice_pdf(invoice, template), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{invoice.invoice_number}.pdf"'
        return response
    return render(request, "invoices/invoice_print.html", {
        "invoice": invoice, "member": invoice.member, "sub": invoice.subscription, "theme": template,
        "portal": portal, "half_rate": invoice.gst_rate / 2,
        "modes": ", ".join(sorted({p.get_method_display() for p in invoice.active_payments})),
        "refs": ", ".join(p.transaction_id for p in invoice.active_payments if p.transaction_id)})


@requires("invoices.view")
def invoice_detail(request, pk):
    invoice = get_object_or_404(queryset(), pk=pk)
    url = share_url(invoice)
    return render(request, "invoices/invoice_detail.html", {
        "invoice": invoice, "share_url": url, "share_days": SHARE_DAYS,
        "templates": GymSettings.TEMPLATES, "payments": invoice.payments.all()})


@requires("invoices.view")
def invoice_print(request, pk):
    return invoice_response(request, get_object_or_404(queryset(), pk=pk))


def shared_invoice(request, token):
    if rate_limited(request, "share", 30, 60):
        return HttpResponse("Too many requests.", status=429)
    try:
        pk = signing.loads(token, salt=SHARE_SALT, max_age=SHARE_DAYS * 86400)
    except signing.BadSignature:
        raise Http404("This link is invalid or has expired.")
    invoice = get_object_or_404(queryset(), pk=pk)
    response = HttpResponse(invoice_pdf(invoice), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{invoice.invoice_number}.pdf"'
    return response
