import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


def clear_order_coupons(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    Order.objects.update(coupon=None)


class Migration(migrations.Migration):

    dependencies = [
        ("coupons", "0001_initial"),
        ("users", "0002_seed_users"),
        ("orders", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(clear_order_coupons, migrations.RunPython.noop),
        # Recreate coupon table for per-user model (no legacy coupon data kept).
        migrations.DeleteModel(name="Coupon"),
        migrations.CreateModel(
            name="Coupon",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("code", models.CharField(max_length=32, unique=True)),
                (
                    "percent_off",
                    models.PositiveSmallIntegerField(
                        help_text="Discount percent x (e.g. 10 for 10% off).",
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(100),
                        ],
                    ),
                ),
                (
                    "milestone",
                    models.PositiveIntegerField(
                        help_text=(
                            "Order-count milestone this coupon was generated "
                            "for (e.g. 5, 10)."
                        ),
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("available", "Available"),
                            ("redeemed", "Redeemed"),
                            ("expired", "Expired"),
                        ],
                        default="available",
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="coupons",
                        to="users.user",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="coupon",
            constraint=models.UniqueConstraint(
                fields=("user", "milestone"),
                name="uniq_coupon_user_milestone",
            ),
        ),
    ]
