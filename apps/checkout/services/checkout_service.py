from __future__ import annotations

from django.db import transaction

from apps.carts.models import Cart, CartItem
from apps.carts.services.cart_service import CartService
from apps.checkout.errors import (
    CartUserMismatchError,
    EmptyCartError,
    IdempotencyKeyRequiredError,
    InsufficientStockError,
)
from apps.checkout.services.idempotency_service import IdempotencyService
from apps.coupons.models import Coupon
from apps.coupons.services.coupon_service import CouponService
from apps.orders.models import Order
from apps.orders.services.order_service import OrderService
from apps.products.models import Product
from apps.products.services.product_service import ProductService
from apps.users.models import User
from apps.users.services.user_service import UserService


class CheckoutService:
    """
    Checkout orchestrator: owns one atomic() and coordinates other services.
    """

    def __init__(
        self,
        user_service: UserService | None = None,
        cart_service: CartService | None = None,
        product_service: ProductService | None = None,
        order_service: OrderService | None = None,
        coupon_service: CouponService | None = None,
        idempotency_service: IdempotencyService | None = None,
    ):
        self.user_service = user_service or UserService()
        self.cart_service = cart_service or CartService()
        self.product_service = product_service or ProductService()
        self.order_service = order_service or OrderService()
        self.coupon_service = coupon_service or CouponService()
        self.idempotency_service = idempotency_service or IdempotencyService()

    def checkout(
        self,
        user_id: int,
        cart_id: int,
        *,
        idempotency_key: str,
        coupon_code: str | None = None,
    ) -> dict:
        """
        Place an order from the user's cart.

        Pipeline:
        1. Validate user / cart ownership (outside the write transaction).
        2. atomic: claim idempotency key → (replay or) lock cart + products →
           stock → coupon → order → redeem → clear cart → fulfill key.
        """
        key = (idempotency_key or "").strip()
        if not key:
            raise IdempotencyKeyRequiredError(
                "Idempotency-Key header is required"
            )

        user = self._validate_user_and_cart(user_id, cart_id)
        req_hash = self.idempotency_service.request_hash(
            user_id=user.user_id,
            cart_id=cart_id,
            coupon_code=coupon_code,
        )

        with transaction.atomic():
            record, should_replay = self.idempotency_service.claim(
                user=user,
                key=key,
                request_hash=req_hash,
            )
            if should_replay:
                return record.response_body

            locked_cart, items = self._lock_cart_and_load_items(cart_id)
            locked_products = self._lock_products_for_items(items)
            self._validate_and_decrement_stock(items, locked_products)
            coupon = self._resolve_coupon(user.user_id, coupon_code)
            order = self._create_order_and_clear_cart(
                user=user,
                locked_cart=locked_cart,
                items=items,
                locked_products=locked_products,
                coupon=coupon,
            )
            result = {
                "user_id": user.user_id,
                "cart_id": locked_cart.pk,
                "order": self.order_service.serialize_order(order),
            }
            self.idempotency_service.fulfill(
                record,
                response_body=result,
                order=order,
            )
            return result

    def _validate_user_and_cart(self, user_id: int, cart_id: int) -> User:
        user = self.user_service.get_user(user_id)
        cart = self.cart_service.get_cart_by_id(cart_id)
        if cart.user_id != user.user_id:
            raise CartUserMismatchError(
                f"Cart id={cart_id} does not belong to user_id={user_id}"
            )
        return user

    def _lock_cart_and_load_items(
        self, cart_id: int
    ) -> tuple[Cart, list[CartItem]]:
        """Must run inside transaction.atomic()."""
        locked_cart = self.cart_service.lock_cart_by_id(cart_id)
        items = list(locked_cart.items.all())
        if not items:
            raise EmptyCartError("Cart is empty; nothing to checkout")
        return locked_cart, items

    def _lock_products_for_items(
        self, items: list[CartItem]
    ) -> dict[int, Product]:
        """
        Lock product rows in ascending product_id order (deadlock avoidance).
        Must run inside transaction.atomic().
        """
        product_ids = sorted({item.product_id for item in items})
        return {
            product_id: self.product_service.get_product_for_update(product_id)
            for product_id in product_ids
        }

    def _validate_and_decrement_stock(
        self,
        items: list[CartItem],
        locked_products: dict[int, Product],
    ) -> None:
        """
        Fail all short lines together (no partial decrement).
        Must run inside transaction.atomic() while product rows are locked.
        """
        stock_errors = []
        for item in items:
            product = locked_products[item.product_id]
            if item.quantity > product.inventory:
                stock_errors.append(
                    {
                        "product_id": item.product_id,
                        "name": product.name,
                        "requested": item.quantity,
                        "available": product.inventory,
                    }
                )

        if stock_errors:
            raise InsufficientStockError(stock_errors)

        for item in items:
            product = locked_products[item.product_id]
            self.product_service.decrement_inventory(product, item.quantity)

    def _resolve_coupon(
        self, user_id: int, coupon_code: str | None
    ) -> Coupon | None:
        """Lock + validate optional coupon. Must run inside transaction.atomic()."""
        if not coupon_code:
            return None
        return self.coupon_service.get_available_for_update(
            code=coupon_code,
            user_id=user_id,
        )

    def _create_order_and_clear_cart(
        self,
        *,
        user: User,
        locked_cart: Cart,
        items: list[CartItem],
        locked_products: dict[int, Product],
        coupon: Coupon | None,
    ) -> Order:
        """Must run inside transaction.atomic() after stock decrement."""
        order = self.order_service.create_order_from_cart(
            user=user,
            items=items,
            locked_products=locked_products,
            coupon=coupon,
        )
        if coupon is not None:
            self.coupon_service.mark_redeemed(coupon)
        self.cart_service.clear_cart(locked_cart)
        return order
