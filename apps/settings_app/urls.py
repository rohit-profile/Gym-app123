from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="settings"),
    path("backup/", views.backup, name="backup"),
]
