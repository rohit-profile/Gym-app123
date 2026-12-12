from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="membership"),
    path("plans/", views.plans, name="plans"),
    path("plans/<int:pk>/", views.plans, name="plan_edit"),
    path("member/<int:member_pk>/", views.renewal, name="renewal"),
    path("subscription/<int:pk>/<str:name>/", views.action, name="subscription_action"),
]
