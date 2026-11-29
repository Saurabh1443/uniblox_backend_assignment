from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class CouponStatus(models.TextChoices):
    AVAILABLE = "available", "Available"
    REDEEMED = "redeemed", "Redeemed"
    EXPIRED = "expired", "Expired"


class Coupon(models.Model):
    """
    Per-user reward coupon. Redeemed orders point here via Order.coupon;
    this model does not FK back to Order.
    """

    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="coupons",
    )
    code = models.CharField(max_length=32, unique=True)
    percent_off = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(100)],
        help_text="Discount percent x (e.g. 10 for 10% off).",
    )
    milestone = models.PositiveIntegerField(
        help_text="Order-count milestone this coupon was generated for (e.g. 5, 10).",
    )
    status = models.CharField(
        max_length=16,
        choices=CouponStatus.choices,
        default=CouponStatus.AVAILABLE,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "milestone"],
                name="uniq_coupon_user_milestone",
            ),
        ]

    def __str__(self):
        return f"{self.code} ({self.percent_off}% off, {self.status})"
