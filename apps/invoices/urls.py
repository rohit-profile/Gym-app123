from django.urls import path

from . import views

urlpatterns = [
    path("", views.invoice_list, name="invoices"),
    path("<int:pk>/", views.invoice_detail, name="invoice_detail"),
    path("<int:pk>/print/", views.invoice_print, name="invoice_print"),
    path("shared/<str:token>/", views.shared_invoice, name="shared_invoice"),
]
