from __future__ import annotations

from decimal import Decimal

from apps.coupons.services.coupon_service import CouponService
from apps.orders.repositories.order_repository import OrderRepository


class AdminReportService:
    """Read-only admin store summary (orders + coupons)."""

    def __init__(
        self,
        order_repository: OrderRepository | None = None,
        coupon_service: CouponService | None = None,
    ):
        self.order_repository = order_repository or OrderRepository()
        self.coupon_service = coupon_service or CouponService()

    def get_report(self) -> dict:
        stats = self.order_repository.aggregate_order_stats()
        units = self.order_repository.units_sold_by_product()
        coupons = self.coupon_service.status_counts()

        return {
            "total_orders": stats["total_orders"] or 0,
            "gross_revenue": self._money(stats["gross_revenue"]),
            "total_discounts": self._money(stats["total_discounts"]),
            "net_revenue": self._money(stats["net_revenue"]),
            "coupons": {
                "generated": coupons["generated"],
                "available": coupons["available"],
                "redeemed": coupons["redeemed"],
            },
            "units_by_product": [
                {
                    "product_id": row["product_id"],
                    "product_name": row["product_name"],
                    "quantity_sold": row["quantity_sold"] or 0,
                }
                for row in units
            ],
        }

    @staticmethod
    def _money(value) -> str:
        if value is None:
            value = Decimal("0.00")
        return str(Decimal(value).quantize(Decimal("0.01")))
