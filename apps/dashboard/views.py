from django.http import JsonResponse
from django.shortcuts import redirect, render

from apps.attendance.services import sweep
from apps.core.permissions import has_perm, requires, role_of

from . import followups, services


def home(request):
    if request.user.is_authenticated and role_of(request.user) is None and hasattr(request.user, "member_profile"):
        return redirect("member_portal")
    return dashboard(request)


@requires()
def dashboard(request):
    sweep()
    finance = has_perm(request.user, "finance.view")
    return render(request, "dashboard/dashboard.html", {
        "stats": services.snapshot(finance), "recent": services.recent(finance), "finance": finance,
        "chart_data": services.charts(finance), "todo": followups.followups(request.user)})


@requires()
def stats_json(request):
    sweep()
    finance = has_perm(request.user, "finance.view")
    return JsonResponse(services.snapshot(finance), json_dumps_params={"default": float})
