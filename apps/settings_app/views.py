from django.conf import settings as django_settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.core.models import ActivityLog
from apps.core.permissions import ROLE_PERMISSIONS, requires
from apps.core.utils import log
from apps.sheets import services as sheets
from apps.whatsapp import services as whatsapp

from .forms import GROUPS, GoogleForm, GymSettingsForm, WhatsAppForm
from .integrations import cfg
from .models import GymSettings, Integration
from .services import build_backup


@requires("settings.manage")
def index(request):
    tab = request.GET.get("tab", "profile")
    gym = GymSettings.load()
    form = None
    if tab in GROUPS:
        form = GymSettingsForm(request.POST or None, request.FILES or None,
                               instance=GymSettings.load(), group=tab)
        if request.method == "POST" and form.is_valid():
            form.save()
            log(request.user, "Updated settings", GROUPS[tab][0], ", ".join(form.changed_data))
            messages.success(request, "Settings saved.")
            return redirect(f"{request.path}?tab={tab}")
    context = {"tab": tab, "form": form, "tabs": [(k, v[0]) for k, v in GROUPS.items()], "current": gym}
    if tab == "integrations":
        row = Integration.load()
        wa_form, g_form = WhatsAppForm(instance=row), GoogleForm(instance=row)
        if request.method == "POST":
            which = request.POST.get("which")
            if request.POST.get("disconnect"):
                _disconnect(request, row, which)
                return redirect(f"{request.path}?tab=integrations")
            bound = (WhatsAppForm if which == "whatsapp" else GoogleForm)(request.POST, instance=row)
            if bound.is_valid():
                bound.save()
                log(request.user, "Updated integration", which)
                messages.success(request, "Saved.")
                if request.POST.get("test"):
                    ok, detail = (whatsapp if which == "whatsapp" else sheets).test_connection()
                    (messages.success if ok else messages.error)(request, detail)
                    if ok and which == "google":
                        sheets.enqueue_everything()
                return redirect(f"{request.path}?tab=integrations#{which}")
            wa_form, g_form = (bound, g_form) if which == "whatsapp" else (wa_form, bound)
        c = cfg()
        context.update(
            wa_form=wa_form, g_form=g_form, c=c, row=row,
            sheets_status=sheets.config_status(), whatsapp_status=whatsapp.config_status(),
            webhook_url=django_settings.SITE_URL + "/whatsapp/webhook/",
            script_code=connector_script(c.script_secret, gym.title))
    if tab == "permissions":
        roles = ["manager", "receptionist", "trainer"]
        context["matrix"] = [(perm, [role in allowed for role in roles]) for perm, allowed in ROLE_PERMISSIONS.items()]
    if tab == "activity":
        context["page"] = Paginator(ActivityLog.objects.select_related("user"), 40).get_page(request.GET.get("page"))
    return render(request, "settings/settings.html", context)


@requires("backup.manage")
@require_POST
def backup(request):
    name, content = build_backup()
    log(request.user, "Downloaded backup", name)
    response = HttpResponse(content, content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def connector_script(secret, gym_title):
    from pathlib import Path

    source = (Path(__file__).resolve().parent.parent / "sheets" / "connector.gs").read_text(encoding="utf-8")
    return source.replace("__SECRET__", secret).replace("__GYM__", gym_title)


def _disconnect(request, row, which):
    if which == "whatsapp":
        row.whatsapp_token = row.whatsapp_phone_id = row.whatsapp_app_secret = ""
    else:
        row.google_script_url = row.google_sheet_url = row.google_service_account = ""
    row.save()
    log(request.user, "Disconnected integration", which)
    messages.success(request, "Disconnect ho gaya.")
