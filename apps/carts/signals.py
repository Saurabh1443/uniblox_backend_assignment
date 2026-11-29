from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.carts.models import Cart
from apps.users.models import User


@receiver(post_save, sender=User)
def create_cart_for_new_user(sender, instance, created, **kwargs):
    """Ensure every newly created user gets one cart (Flipkart-style basket)."""
    if not created:
        return
    Cart.objects.get_or_create(user=instance)
