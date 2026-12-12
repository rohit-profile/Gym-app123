from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="expenses"),
    path("<int:pk>/", views.index, name="expense_edit"),
    path("<int:pk>/delete/", views.delete, name="expense_delete"),
    path("report/", views.report, name="expense_report"),
]
