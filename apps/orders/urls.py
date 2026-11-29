from django.urls import path

from apps.orders import views

urlpatterns = [
    path("", views.get_orders, name="orders-get"),
]
