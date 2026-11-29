from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError

from apps.carts.models import CartItem
from apps.coupons.models import Coupon
from apps.orders.errors import OrderNotFoundError
from apps.orders.models import Order
from apps.orders.repositories.order_repository import OrderRepository
from apps.products.models import Product
from apps.users.models import Role, User
from apps.users.services.user_service import UserService


class OrderService:
    def __init__(
        self,
        repository: OrderRepository | None = None,
        user_service: UserService | None = None,
    ):
        self.repository = repository or OrderRepository()
        self.user_service = user_service or UserService()

    def count_placed_orders(self, user_id: int) -> int:
        return self.repository.count_placed_for_user(user_id)

    def get_orders(
        self,
        *,
        order_id: int | None = None,
        user_id: int | None = None,
    ) -> dict:
        """
        Caller (view) must pass exactly one of order_id or user_id.
        - order_id → that order (+ items)
        - user_id (user) → that user's orders
        - user_id (admin) → all orders
        """
        if order_id is not None:
            try:
                order = self.repository.get_by_id_with_items(order_id)
            except Order.DoesNotExist as exc:
                raise OrderNotFoundError(
                    f"Order id={order_id} not found"
                ) from exc
            return {"orders": [self.serialize_order(order)]}

        user = self.user_service.get_user(user_id)
        if user.role == Role.ADMIN:
            orders = self.repository.list_all_with_items()
        else:
            orders = self.repository.list_for_user_with_items(user.user_id)
        return {"orders": [self.serialize_order(o) for o in orders]}

    def create_order_from_cart(
        self,
        *,
        user: User,
        items: list[CartItem],
        locked_products: dict[int, Product],
        coupon: Coupon | None = None,
    ) -> Order:
        """
        Create Order + OrderItems with price/name snapshots.
        Must run inside the caller's transaction.atomic() (no separate commit).
        Order-level coupon discount when coupon is provided (lines stay full price).
        """
        line_specs = []
        gross_total = Decimal("0.00")

        for item in items:
            product = locked_products[item.product_id]
            unit_price = (Decimal(product.price) / Decimal("100")).quantize(
                Decimal("0.01")
            )
            line_total = (unit_price * item.quantity).quantize(Decimal("0.01"))
            gross_total += line_total
            line_specs.append(
                {
                    "product_id": product.pk,
                    "product_name": product.name,
                    "unit_price": unit_price,
                    "quantity": item.quantity,
                    "line_total": line_total,
                }
            )

        gross_total = gross_total.quantize(Decimal("0.01"))
        discount_total = self._discount_for_coupon(gross_total, coupon)
        total = (gross_total - discount_total).quantize(Decimal("0.01"))
        if total < 0:
            total = Decimal("0.00")

        order = self._create_order_with_unique_num(
            user=user,
            gross_total=gross_total,
            discount_total=discount_total,
            total=total,
            coupon=coupon,
        )

        for spec in line_specs:
            self.repository.create_order_item(order=order, **spec)

        return order

    @staticmethod
    def _discount_for_coupon(
        gross_total: Decimal, coupon: Coupon | None
    ) -> Decimal:
        if coupon is None:
            return Decimal("0.00")
        percent = Decimal(coupon.percent_off)
        return (gross_total * percent / Decimal("100")).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    def _create_order_with_unique_num(
        self,
        *,
        user: User,
        gross_total: Decimal,
        discount_total: Decimal,
        total: Decimal,
        coupon=None,
        attempts: int = 5,
    ) -> Order:
        last_error: IntegrityError | None = None
        for _ in range(attempts):
            try:
                return self.repository.create_order(
                    user=user,
                    order_num=Order.generate_order_num(),
                    gross_total=gross_total,
                    discount_total=discount_total,
                    total=total,
                    coupon=coupon,
                )
            except IntegrityError as exc:
                last_error = exc
        raise last_error  # type: ignore[misc]

    def serialize_order(self, order: Order) -> dict:
        items = [
            {
                "product_id": line.product_id,
                "product_name": line.product_name,
                "unit_price": str(line.unit_price),
                "quantity": line.quantity,
                "line_total": str(line.line_total),
            }
            for line in order.items.all()
        ]
        status = order.status
        return {
            "order_id": order.pk,
            "order_num": order.order_num,
            "user_id": order.user_id,
            "status": status.value if hasattr(status, "value") else status,
            "gross_total": str(order.gross_total),
            "discount_total": str(order.discount_total),
            "total": str(order.total),
            "coupon_id": order.coupon_id,
            "coupon_code": order.coupon.code if order.coupon_id else None,
            "items": items,
        }
