from django.core.validators import MinValueValidator
from django.db import models


class Product(models.Model):
    name = models.CharField(max_length=100)
    price = models.IntegerField(
        validators=[MinValueValidator(0)],
        help_text="Unit price in the smallest currency unit (e.g. cents).",
    )
    description = models.TextField()
    inventory = models.IntegerField(validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name
