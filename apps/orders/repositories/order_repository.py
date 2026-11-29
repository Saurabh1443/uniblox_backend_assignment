from __future__ import annotations

from decimal import Decimal

from django.db.models import Count, Sum

from apps.orders.models import Order, OrderItem, OrderStatus
from apps.users.models import User


class OrderRepository:
    def count_placed_for_user(self, user_id: int) -> int:
        return Order.objects.filter(
            user_id=user_id, status=OrderStatus.PLACED
        ).count()

    def aggregate_order_stats(self) -> dict:
        return Order.objects.filter(status=OrderStatus.PLACED).aggregate(
            total_orders=Count("id"),
            gross_revenue=Sum("gross_total"),
            total_discounts=Sum("discount_total"),
            net_revenue=Sum("total"),
        )

    def units_sold_by_product(self) -> list[dict]:
        return list(
            OrderItem.objects.filter(order__status=OrderStatus.PLACED)
            .values("product_id", "product_name")
            .annotate(quantity_sold=Sum("quantity"))
            .order_by("product_id")
        )

    def get_by_id_with_items(self, order_id: int) -> Order:
        return (
            Order.objects.select_related("coupon")
            .prefetch_related("items")
            .get(pk=order_id)
        )

    def list_for_user_with_items(self, user_id: int) -> list[Order]:
        return list(
            Order.objects.filter(user_id=user_id)
            .select_related("coupon")
            .prefetch_related("items")
            .order_by("-created_at")
        )

    def list_all_with_items(self) -> list[Order]:
        return list(
            Order.objects.select_related("coupon")
            .prefetch_related("items")
            .order_by("-created_at")
        )

    def create_order(
        self,
        *,
        user: User,
        order_num: str,
        gross_total: Decimal,
        discount_total: Decimal,
        total: Decimal,
        coupon=None,
    ) -> Order:
        return Order.objects.create(
            user=user,
            order_num=order_num,
            status=OrderStatus.PLACED,
            gross_total=gross_total,
            discount_total=discount_total,
            total=total,
            coupon=coupon,
        )

    def create_order_item(
        self,
        *,
        order: Order,
        product_id: int,
        product_name: str,
        unit_price: Decimal,
        quantity: int,
        line_total: Decimal,
    ) -> OrderItem:
        return OrderItem.objects.create(
            order=order,
            product_id=product_id,
            product_name=product_name,
            unit_price=unit_price,
            quantity=quantity,
            line_total=line_total,
        )
