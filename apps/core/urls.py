from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.StaffLogin.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password/", views.password_change, name="password_change"),
    path("help/", views.guide, name="guide"),
    path("healthz/", views.healthz, name="healthz"),
    path("media/<path:path>", views.media, name="media"),
]
