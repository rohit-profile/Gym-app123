from django.urls import path

from . import views

urlpatterns = [
    path("", views.logs, name="whatsapp"),
    path("action/<str:name>/", views.action, name="whatsapp_action"),
    path("<int:pk>/retry/", views.retry, name="whatsapp_retry"),
    path("webhook/", views.webhook, name="whatsapp_webhook"),
]
