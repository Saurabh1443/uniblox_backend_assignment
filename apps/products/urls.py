from django.urls import path

from apps.products import views

urlpatterns = [
    path("", views.get_products, name="products-get"),
]
