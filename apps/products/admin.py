from django.contrib import admin

from apps.products.models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "price", "inventory")
    list_editable = ("inventory", "price")
    search_fields = ("name",)
    ordering = ("id",)
