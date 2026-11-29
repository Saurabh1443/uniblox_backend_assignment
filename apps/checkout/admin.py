from django.contrib import admin

from apps.checkout.models import IdempotencyRecord


@admin.register(IdempotencyRecord)
class IdempotencyRecordAdmin(admin.ModelAdmin):
    list_display = (
        "key",
        "user",
        "domain",
        "status",
        "order",
        "created_at",
        "expires_at",
    )
    list_filter = ("status", "domain")
    search_fields = ("key", "request_hash", "user__email")
    readonly_fields = ("created_at", "updated_at")
