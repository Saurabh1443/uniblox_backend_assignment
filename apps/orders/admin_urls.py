from django.urls import path

from apps.orders import views

urlpatterns = [
    path("report/", views.admin_report, name="admin-report"),
]
