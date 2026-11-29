from django.urls import path

from apps.coupons import views

urlpatterns = [
    path(
        "generate/",
        views.generate_coupon,
        name="admin-coupon-generate",
    ),
]
