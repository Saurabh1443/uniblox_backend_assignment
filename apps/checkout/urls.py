from django.urls import path

from apps.checkout import views

urlpatterns = [
    path("", views.checkout, name="checkout"),
]
