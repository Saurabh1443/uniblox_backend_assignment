from django.db import models


class IdempotencyStatus(models.TextChoices):
    IN_PROGRESS = "in_progress", "In progress"
    FULFILLED = "fulfilled", "Fulfilled"
    FAILED = "failed", "Failed"


class IdempotencyRecord(models.Model):
    """
    Client Idempotency-Key for checkout. Claim via unique insert;
    retries lock this row and replay or conflict.
    """

    key = models.CharField(max_length=128)
    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="idempotency_records",
    )
    domain = models.CharField(max_length=64, default="checkout")
    request_hash = models.CharField(max_length=64)
    status = models.CharField(
        max_length=16,
        choices=IdempotencyStatus.choices,
        default=IdempotencyStatus.IN_PROGRESS,
    )
    response_code = models.PositiveSmallIntegerField(null=True, blank=True)
    response_body = models.JSONField(null=True, blank=True)
    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="idempotency_records",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "key"],
                name="uniq_idempotency_user_key",
            ),
        ]

    def __str__(self):
        return f"{self.domain}:{self.key} ({self.status})"
