from __future__ import annotations

from django.db import IntegrityError

from apps.carts.models import Cart, CartItem


class CartRepository:
    def get_cart_for_update(self, user_id: int) -> Cart:
        """Lock the user's cart row for the duration of the surrounding atomic block."""
        return Cart.objects.select_for_update().get(user_id=user_id)

    def get_by_id(self, cart_id: int) -> Cart:
        return Cart.objects.get(pk=cart_id)

    def get_by_id_for_update_with_items(self, cart_id: int) -> Cart:
        """Lock cart row and load items (for checkout)."""
        return (
            Cart.objects.select_for_update()
            .prefetch_related("items")
            .get(pk=cart_id)
        )

    def get_cart_with_items(self, cart_id: int) -> Cart:
        return (
            Cart.objects.select_related("user")
            .prefetch_related("items__product")
            .get(pk=cart_id)
        )

    def get_cart_by_user_with_items(self, user_id: int) -> Cart:
        return (
            Cart.objects.select_related("user")
            .prefetch_related("items__product")
            .get(user_id=user_id)
        )

    def delete_item(self, cart: Cart, product_id: int) -> None:
        item = (
            CartItem.objects.select_for_update()
            .get(cart=cart, product_id=product_id)
        )
        item.delete()

    def clear_items(self, cart: Cart) -> int:
        """Delete all lines for a cart (checkout success). Returns rows removed."""
        deleted, _ = CartItem.objects.filter(cart=cart).delete()
        return deleted

    def set_item_quantity(
        self, cart: Cart, product_id: int, quantity: int
    ) -> CartItem:
        """
        Set absolute line quantity under row lock (create if missing).

        Cart should already be locked via get_cart_for_update so concurrent
        device updates (e.g. mobile + Chrome) serialize per user cart.
        """
        try:
            item = (
                CartItem.objects.select_for_update()
                .get(cart=cart, product_id=product_id)
            )
            item.quantity = quantity
            item.save(update_fields=["quantity"])
            return item
        except CartItem.DoesNotExist:
            try:
                return CartItem.objects.create(
                    cart=cart, product_id=product_id, quantity=quantity
                )
            except IntegrityError:
                item = (
                    CartItem.objects.select_for_update()
                    .get(cart=cart, product_id=product_id)
                )
                item.quantity = quantity
                item.save(update_fields=["quantity"])
                return item
