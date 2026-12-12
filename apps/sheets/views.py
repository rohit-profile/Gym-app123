from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.core.permissions import requires
from apps.core.utils import log

from . import services
from .models import SyncJob


@requires("sheets.manage")
def status(request):
    problems = SyncJob.objects.exclude(status="done").order_by("-updated_at")
    return render(request, "settings/sheets.html", {
        "status": services.config_status(), "page": Paginator(problems, 25).get_page(request.GET.get("page"))})


@requires("sheets.manage")
@require_POST
def action(request, name):
    if name == "test":
        ok, detail = services.test_connection()
        (messages.success if ok else messages.error)(request, detail)
    elif not services.is_configured():
        messages.error(request, "Google Sheets is not configured. Records stay queued until it is.")
    else:
        if name == "retry":
            services.retry_failed()
        elif name == "full":
            services.enqueue_everything()
        synced = services.flush(limit=2000, force=True)
        state = services.config_status()
        if state["last_error"] and not synced:
            messages.error(request, state["last_error"])
        else:
            messages.success(request, f"{synced} record(s) synced. {state['pending']} still pending.")
        log(request.user, "Manual Sheets sync", name)
    return redirect("sheets")
