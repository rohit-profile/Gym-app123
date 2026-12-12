from django.urls import path

from . import portal_views as views

urlpatterns = [
    path("login/", views.portal_login, name="portal_login"),
    path("qr-code/", views.portal, name="member_portal"),
    path("qr-code/image.png", views.qr_png, name="portal_qr"),
    path("qr-code/refresh/", views.refresh_qr, name="portal_refresh_qr"),
    path("card/", views.card, name="portal_card"),
    path("invoice/<int:pk>/", views.invoice, name="portal_invoice"),
    path("receipt/<int:pk>/", views.receipt, name="portal_receipt"),
]
