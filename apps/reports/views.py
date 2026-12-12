from django.shortcuts import render

from apps.core.exports import export
from apps.core.permissions import requires
from apps.core.utils import fmt, today

from .forms import ReportFilter
from .services import REPORTS, build


@requires("reports.view")
def index(request):
    slug = request.GET.get("report", "monthly-revenue")
    if slug not in REPORTS:
        slug = "monthly-revenue"
    form = ReportFilter(request.GET or None)
    data = form.cleaned_data if form.is_valid() else {}
    start, end, search = data.get("start"), data.get("end"), data.get("q", "")
    title, section = build(slug, start, end, search)
    if request.GET.get("format"):
        subtitle = f"{fmt(start) if start else 'Beginning'} to {fmt(end or today())}"
        return export(request, title, [section], slug, subtitle)
    return render(request, "reports/reports.html", {
        "reports": [(k, v[0]) for k, v in REPORTS.items()], "slug": slug, "form": form, "title": title,
        "columns": section["columns"], "rows": [[fmt(c) for c in r] for r in section["rows"][:300]],
        "row_count": len(section["rows"]), "summary": section["summary"]})
