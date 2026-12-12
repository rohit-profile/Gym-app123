from django.urls import path

from . import views

urlpatterns = [
    path("", views.member_list, name="members"),
    path("export/", views.member_export, name="member_export"),
    path("add/", views.member_add, name="member_add"),
    path("<int:pk>/", views.member_detail, name="member_detail"),
    path("<int:pk>/edit/", views.member_edit, name="member_edit"),
    path("<int:pk>/delete/", views.member_delete, name="member_delete"),
    path("<int:pk>/report/<str:which>/", views.member_report, name="member_report"),
    path("<int:pk>/qr.png", views.member_qr, name="member_qr"),
    path("<int:pk>/qr/regenerate/", views.member_regenerate_qr, name="member_regenerate_qr"),
    path("<int:pk>/portal-password/", views.member_portal_password, name="member_portal_password"),
    path("<int:pk>/card/", views.member_card, name="member_card"),
]
