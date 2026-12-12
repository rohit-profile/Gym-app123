from django.urls import path

from . import views

urlpatterns = [
    path("", views.status, name="sheets"),
    path("<str:name>/", views.action, name="sheets_action"),
]
