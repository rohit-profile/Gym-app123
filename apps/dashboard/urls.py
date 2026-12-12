from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="dashboard"),
    path("dashboard/stats.json", views.stats_json, name="dashboard_stats"),
]
