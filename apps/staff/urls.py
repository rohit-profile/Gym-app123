from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="staff"),
    path("<int:pk>/", views.index, name="staff_edit"),
]
