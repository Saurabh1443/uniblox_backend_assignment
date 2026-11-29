from django.db import models


class Role(models.TextChoices):
    USER = "user", "User"
    ADMIN = "admin", "Admin"


class User(models.Model):
    user_id = models.BigAutoField(primary_key=True)
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=100)
    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.USER,
    )

    class Meta:
        ordering = ["user_id"]

    def __str__(self):
        return f"{self.name} <{self.email}>"
