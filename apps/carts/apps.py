from django.apps import AppConfig


class CartsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.carts"
    label = "carts"

    def ready(self):
        # Register User → Cart post_save handler.
        from apps.carts import signals  # noqa: F401
