from django.urls import path

from apps.carts import views

urlpatterns = [
    path("", views.get_cart, name="cart-get"),
    path("items/", views.add_to_cart, name="cart-add-item"),
    path(
        "items/<int:product_id>/",
        views.remove_from_cart,
        name="cart-remove-item",
    ),
]
