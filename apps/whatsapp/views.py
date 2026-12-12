import json

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.core.permissions import requires
from apps.core.utils import log

from apps.settings_app.integrations import cfg

from . import services
from .forms import TemplateFormSet
from .models import MessageLog, MessageTemplate


@requires("whatsapp.manage")
def logs(request):
    services.ensure_templates()
    formset = TemplateFormSet(request.POST or None, queryset=MessageTemplate.objects.all())
    if request.method == "POST" and formset.is_valid():
        formset.save()
        log(request.user, "Updated WhatsApp templates")
        messages.success(request, "Reminder settings saved.")
        return redirect("whatsapp")
    entries = MessageLog.objects.select_related("member")
    if request.GET.get("status"):
        entries = entries.filter(status=request.GET["status"])
    if request.GET.get("q"):
        q = request.GET["q"]
        entries = entries.filter(Q(member__full_name__icontains=q) | Q(member__member_id__icontains=q) |
                                 Q(to__icontains=q))
    return render(request, "whatsapp/whatsapp_logs.html", {
        "page": Paginator(entries, 25).get_page(request.GET.get("page")), "formset": formset,
        "status": services.config_status(), "statuses": MessageLog.STATUSES,
        "counts": dict(MessageLog.objects.values_list("status").annotate(Count("id")).order_by())})


@requires("whatsapp.manage")
@require_POST
def action(request, name):
    if name == "test":
        ok, detail = services.test_connection()
        (messages.success if ok else messages.error)(request, detail)
    elif name == "run":
        queued = services.queue_daily_reminders()
        sent = services.process_queue()
        note = "" if services.config_status()["configured"] else " Nothing is sent until credentials are added."
        messages.success(request, f"{queued} reminder(s) queued, {sent} message(s) sent.{note}")
    elif name == "retry-all":
        count = sum(services.retry(m) for m in MessageLog.objects.filter(status="failed"))
        messages.success(request, f"{count} message(s) queued again.")
    return redirect("whatsapp")


@requires("whatsapp.manage")
@require_POST
def retry(request, pk):
    if services.retry(get_object_or_404(MessageLog, pk=pk)):
        messages.success(request, "Message queued again.")
    return redirect("whatsapp")


@csrf_exempt
def webhook(request):
    """Meta calls this. GET verifies the subscription; POST is authenticated by HMAC signature."""
    if request.method == "GET":
        token = cfg().wa_verify_token
        if (token and request.GET.get("hub.mode") == "subscribe"
                and constant_time_compare(request.GET.get("hub.verify_token", ""), token)):
            return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponseForbidden()
    if not services.valid_signature(request.body, request.headers.get("X-Hub-Signature-256", "")):
        return HttpResponseForbidden()
    try:
        services.apply_status_updates(json.loads(request.body))
    except (ValueError, AttributeError, TypeError):
        return HttpResponse(status=400)
    return HttpResponse("ok")
