from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="attendance"),
    path("report/", views.report, name="attendance_report"),
    path("stats.json", views.stats_json, name="attendance_stats"),
    path("<int:pk>/edit/", views.edit, name="attendance_edit"),
    path("<int:pk>/checkout/", views.staff_checkout, name="staff_checkout"),
    path("gym-qr/", views.gym_qr, name="gym_qr"),
    path("gym-qr.png", views.gym_qr_png, name="gym_qr_png"),
    path("gate/<str:token>/", views.kiosk, name="kiosk"),
    path("gate/<str:token>/checkout/", views.kiosk, {"mode": "checkout"}, name="kiosk_checkout"),
    path("scanner/", views.scanner, name="scanner"),
    path("scan/<str:token>/", views.scan, name="scan"),
    path("scan/<str:token>/confirm/", views.scan_confirm, name="scan_confirm"),
]
