from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from apps.carts.errors import (
    CartItemNotFoundError,
    CartNotFoundError,
    InsufficientInventoryError,
)
from apps.carts.models import Cart, CartItem
from apps.carts.repositories.cart_repository import CartRepository
from apps.products.services.product_service import ProductService


class CartService:
    def __init__(
        self,
        repository: CartRepository | None = None,
        product_service: ProductService | None = None,
    ):
        self.repository = repository or CartRepository()
        self.product_service = product_service or ProductService()

    def get_cart(self, user_id: int) -> dict:
        """Return the user's cart with items and totals (read-only)."""
        try:
            cart = self.repository.get_cart_by_user_with_items(user_id)
        except Cart.DoesNotExist as exc:
            raise CartNotFoundError(
                f"Cart for user_id={user_id} not found"
            ) from exc
        return self.serialize_cart(cart)

    def get_cart_by_id(self, cart_id: int) -> Cart:
        """Return the Cart model by id (for cross-app callers like checkout)."""
        try:
            return self.repository.get_by_id(cart_id)
        except Cart.DoesNotExist as exc:
            raise CartNotFoundError(f"Cart id={cart_id} not found") from exc

    def lock_cart_by_id(self, cart_id: int) -> Cart:
        """
        Lock the cart row (select_for_update) and load its items.
        Must be called inside transaction.atomic().
        """
        try:
            return self.repository.get_by_id_for_update_with_items(cart_id)
        except Cart.DoesNotExist as exc:
            raise CartNotFoundError(f"Cart id={cart_id} not found") from exc

    def clear_cart(self, cart: Cart) -> None:
        """Remove all cart lines after successful checkout."""
        self.repository.clear_items(cart)

    def add_item(self, user_id: int, product_id: int, quantity: int) -> dict:
        """
        Set the cart line to the absolute quantity sent by the client.

        Concurrency: lock cart with select_for_update, then lock/create the
        CartItem and assign quantity. Concurrent updates from multiple devices
        serialize; last committed write wins with a consistent inventory check.

        Soft inventory check: quantity must be <= product.inventory
        (checkout will still enforce stock under concurrency).

        Returns the full cart (items + totals) for UI refresh.
        """
        product = self.product_service.get_product(product_id)

        with transaction.atomic():
            try:
                cart = self.repository.get_cart_for_update(user_id)
            except Cart.DoesNotExist as exc:
                raise CartNotFoundError(
                    f"Cart for user_id={user_id} not found"
                ) from exc

            if quantity > product.inventory:
                raise InsufficientInventoryError(
                    f"Only {product.inventory} of '{product.name}' available; "
                    f"requested {quantity}"
                )

            self.repository.set_item_quantity(cart, product.pk, quantity)
            cart_id = cart.pk

        cart = self.repository.get_cart_with_items(cart_id)
        return self.serialize_cart(cart)

    def remove_item(self, user_id: int, product_id: int) -> dict:
        """
        Remove a product line from the user's cart.

        Locks the cart (and item) so concurrent remove/update from multiple
        devices cannot race. Returns the full cart afterward.
        """
        with transaction.atomic():
            try:
                cart = self.repository.get_cart_for_update(user_id)
            except Cart.DoesNotExist as exc:
                raise CartNotFoundError(
                    f"Cart for user_id={user_id} not found"
                ) from exc

            try:
                self.repository.delete_item(cart, product_id)
            except CartItem.DoesNotExist as exc:
                raise CartItemNotFoundError(
                    f"Product id={product_id} is not in the cart"
                ) from exc

            cart_id = cart.pk

        cart = self.repository.get_cart_with_items(cart_id)
        return self.serialize_cart(cart)

    def serialize_cart(self, cart: Cart) -> dict:
        items = []
        cart_total = Decimal("0.00")
        for item in cart.items.all():
            # Product.price is integer minor units → major units for API
            unit_price = (Decimal(item.product.price) / Decimal("100")).quantize(
                Decimal("0.01")
            )
            line_total = (unit_price * item.quantity).quantize(Decimal("0.01"))
            cart_total += line_total
            items.append(
                {
                    "product_id": item.product_id,
                    "name": item.product.name,
                    "quantity": item.quantity,
                    "unit_price": str(unit_price),
                    "line_total": str(line_total),
                    "inventory": item.product.inventory,
                }
            )
        return {
            "cart_id": cart.pk,
            "user_id": cart.user_id,
            "items": items,
            "total": str(cart_total.quantize(Decimal("0.01"))),
            "is_empty": len(items) == 0,
        }
