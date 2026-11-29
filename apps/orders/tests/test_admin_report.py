from __future__ import annotations

import uuid
from decimal import Decimal

from django.test import TestCase

from apps.coupons.models import Coupon, CouponStatus
from apps.orders.models import Order, OrderItem, OrderStatus
from apps.orders.services.report_service import AdminReportService
from apps.products.models import Product
from apps.users.models import Role, User


class AdminReportReconcileTests(TestCase):
    """Admin report numbers must match known orders and coupons."""

    def setUp(self):
        self.user = User.objects.create(
            email=f"report-{uuid.uuid4().hex[:8]}@example.com",
            name="Report User",
            role=Role.USER,
        )
        self.product_a = Product.objects.create(
            name=f"Report Mug {uuid.uuid4().hex[:6]}",
            price=1000,
            description="Report test A",
            inventory=50,
        )
        self.product_b = Product.objects.create(
            name=f"Report Tee {uuid.uuid4().hex[:6]}",
            price=2000,
            description="Report test B",
            inventory=50,
        )

    def _placed_order(
        self,
        *,
        order_num: str,
        gross: str,
        discount: str,
        total: str,
    ) -> Order:
        return Order.objects.create(
            user=self.user,
            order_num=order_num,
            status=OrderStatus.PLACED,
            gross_total=Decimal(gross),
            discount_total=Decimal(discount),
            total=Decimal(total),
        )

    def test_empty_store_report_is_zeros(self):
        Order.objects.all().delete()
        Coupon.objects.all().delete()

        report = AdminReportService().get_report()

        self.assertEqual(report["total_orders"], 0)
        self.assertEqual(report["gross_revenue"], "0.00")
        self.assertEqual(report["total_discounts"], "0.00")
        self.assertEqual(report["net_revenue"], "0.00")
        self.assertEqual(report["units_by_product"], [])
        self.assertEqual(
            report["coupons"],
            {"generated": 0, "available": 0, "redeemed": 0},
        )

    def test_report_reconciles_with_known_orders_and_coupons(self):
        Order.objects.all().delete()
        Coupon.objects.all().delete()

        order1 = self._placed_order(
            order_num="ORD-RPT0000001",
            gross="30.00",
            discount="3.00",
            total="27.00",
        )
        OrderItem.objects.create(
            order=order1,
            product=self.product_a,
            product_name=self.product_a.name,
            unit_price=Decimal("10.00"),
            quantity=2,
            line_total=Decimal("20.00"),
        )
        OrderItem.objects.create(
            order=order1,
            product=self.product_b,
            product_name=self.product_b.name,
            unit_price=Decimal("10.00"),
            quantity=1,
            line_total=Decimal("10.00"),
        )

        order2 = self._placed_order(
            order_num="ORD-RPT0000002",
            gross="20.00",
            discount="0.00",
            total="20.00",
        )
        OrderItem.objects.create(
            order=order2,
            product=self.product_a,
            product_name=self.product_a.name,
            unit_price=Decimal("10.00"),
            quantity=2,
            line_total=Decimal("20.00"),
        )

        Coupon.objects.create(
            user=self.user,
            code=f"SAVE-AVL{uuid.uuid4().hex[:6].upper()}",
            percent_off=10,
            milestone=8001,
            status=CouponStatus.AVAILABLE,
        )
        Coupon.objects.create(
            user=self.user,
            code=f"SAVE-RED{uuid.uuid4().hex[:6].upper()}",
            percent_off=10,
            milestone=8002,
            status=CouponStatus.REDEEMED,
        )
        Coupon.objects.create(
            user=self.user,
            code=f"SAVE-EXP{uuid.uuid4().hex[:6].upper()}",
            percent_off=10,
            milestone=8003,
            status=CouponStatus.EXPIRED,
        )

        report = AdminReportService().get_report()

        self.assertEqual(report["total_orders"], 2)
        self.assertEqual(report["gross_revenue"], "50.00")
        self.assertEqual(report["total_discounts"], "3.00")
        self.assertEqual(report["net_revenue"], "47.00")
        self.assertEqual(
            Decimal(report["gross_revenue"]) - Decimal(report["total_discounts"]),
            Decimal(report["net_revenue"]),
        )

        units = {
            (row["product_id"], row["product_name"]): row["quantity_sold"]
            for row in report["units_by_product"]
        }
        self.assertEqual(units[(self.product_a.pk, self.product_a.name)], 4)
        self.assertEqual(units[(self.product_b.pk, self.product_b.name)], 1)

        self.assertEqual(report["coupons"]["generated"], 3)
        self.assertEqual(report["coupons"]["available"], 1)
        self.assertEqual(report["coupons"]["redeemed"], 1)

    def test_report_includes_only_placed_orders(self):
        Order.objects.all().delete()
        Coupon.objects.all().delete()

        placed = self._placed_order(
            order_num="ORD-RPTPLACED01",
            gross="15.00",
            discount="0.00",
            total="15.00",
        )
        OrderItem.objects.create(
            order=placed,
            product=self.product_a,
            product_name=self.product_a.name,
            unit_price=Decimal("15.00"),
            quantity=1,
            line_total=Decimal("15.00"),
        )

        # Status not in TextChoices but allowed by CharField — excluded by report filter.
        cancelled = Order.objects.create(
            user=self.user,
            order_num="ORD-RPTCANCEL01",
            status="CANCELLED",
            gross_total=Decimal("99.00"),
            discount_total=Decimal("0.00"),
            total=Decimal("99.00"),
        )
        OrderItem.objects.create(
            order=cancelled,
            product=self.product_a,
            product_name=self.product_a.name,
            unit_price=Decimal("99.00"),
            quantity=9,
            line_total=Decimal("99.00"),
        )

        report = AdminReportService().get_report()

        self.assertEqual(report["total_orders"], 1)
        self.assertEqual(report["gross_revenue"], "15.00")
        self.assertEqual(report["net_revenue"], "15.00")
        self.assertEqual(len(report["units_by_product"]), 1)
        self.assertEqual(report["units_by_product"][0]["quantity_sold"], 1)
