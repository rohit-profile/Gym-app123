from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="payments"),
    path("paid/", views.fees_paid, name="fees_paid"),
    path("pending/", views.fees_pending, name="fees_pending"),
    path("record/", views.record, name="record_payment"),
    path("<int:pk>/edit/", views.edit, name="payment_edit"),
    path("<int:pk>/receipt/", views.receipt, name="receipt"),
    path("collection/<str:period>/", views.collection_report, name="collection_report"),
]
