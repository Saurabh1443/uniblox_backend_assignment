from django.contrib import admin

from apps.coupons.models import Coupon


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "code",
        "user",
        "milestone",
        "percent_off",
        "status",
        "created_at",
    )
    list_filter = ("status", "percent_off", "milestone")
    search_fields = ("code", "user__email", "user__name")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)
