from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("", include("apps.dashboard.urls")),
    path("members/", include("apps.members.urls")),
    path("member/", include("apps.members.portal_urls")),
    path("membership/", include("apps.membership.urls")),
    path("payments/", include("apps.payments.urls")),
    path("attendance/", include("apps.attendance.urls")),
    path("invoices/", include("apps.invoices.urls")),
    path("whatsapp/", include("apps.whatsapp.urls")),
    path("expenses/", include("apps.expenses.urls")),
    path("staff/", include("apps.staff.urls")),
    path("reports/", include("apps.reports.urls")),
    path("sheets/", include("apps.sheets.urls")),
    path("settings/", include("apps.settings_app.urls")),
]
