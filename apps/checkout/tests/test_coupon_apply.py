from __future__ import annotations

import threading
import uuid
from decimal import Decimal

from django.db import OperationalError, connections
from django.test import TestCase, TransactionTestCase

from apps.carts.models import Cart
from apps.carts.services.cart_service import CartService
from apps.checkout.errors import EmptyCartError
from apps.checkout.services.checkout_service import CheckoutService
from apps.coupons.errors import CouponNotAvailableError
from apps.coupons.models import Coupon, CouponStatus
from apps.orders.models import Order
from apps.products.models import Product
from apps.users.models import Role, User


class CheckoutCouponApplyTests(TestCase):
    """Coupon applied at checkout is consumed once."""

    def setUp(self):
        self.user = User.objects.filter(role=Role.USER).first()
        self.cart = Cart.objects.get(user=self.user)
        self.product = (
            Product.objects.filter(inventory__gte=5).order_by("id").first()
        )
        self.coupon = Coupon.objects.create(
            user=self.user,
            code=f"SAVE-TEST{uuid.uuid4().hex[:6].upper()}",
            percent_off=10,
            milestone=9001,
            status=CouponStatus.AVAILABLE,
        )
        CartService().add_item(
            user_id=self.user.user_id,
            product_id=self.product.pk,
            quantity=1,
        )
        self.svc = CheckoutService()

    def test_coupon_applies_discount_and_marks_redeemed(self):
        result = self.svc.checkout(
            self.user.user_id,
            self.cart.pk,
            idempotency_key=str(uuid.uuid4()),
            coupon_code=self.coupon.code,
        )
        order = result["order"]
        self.assertEqual(order["coupon_code"], self.coupon.code)
        self.assertGreater(Decimal(order["discount_total"]), Decimal("0"))
        self.assertEqual(
            Decimal(order["total"]),
            Decimal(order["gross_total"]) - Decimal(order["discount_total"]),
        )

        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.status, CouponStatus.REDEEMED)

    def test_second_use_of_same_coupon_fails(self):
        self.svc.checkout(
            self.user.user_id,
            self.cart.pk,
            idempotency_key=str(uuid.uuid4()),
            coupon_code=self.coupon.code,
        )
        CartService().add_item(
            user_id=self.user.user_id,
            product_id=self.product.pk,
            quantity=1,
        )
        with self.assertRaises(CouponNotAvailableError):
            self.svc.checkout(
                self.user.user_id,
                self.cart.pk,
                idempotency_key=str(uuid.uuid4()),
                coupon_code=self.coupon.code,
            )


class CheckoutCouponApplyConcurrencyTests(TransactionTestCase):
    """
    Two overlapping checkouts must not both redeem the same coupon.
    Same user/cart (one cart per user); cart lock serializes, coupon still
    ends redeemed exactly once.
    """

    def test_same_coupon_not_applied_twice_concurrently(self):
        # TransactionTestCase flushes seed data; create what this test needs.
        user = User.objects.create(
            email=f"coupon-conc-{uuid.uuid4().hex[:8]}@example.com",
            name="Coupon Conc Buyer",
            role=Role.USER,
        )
        cart = Cart.objects.get(user=user)
        product = Product.objects.create(
            name=f"Coupon Conc Product {uuid.uuid4().hex[:6]}",
            price=2000,
            description="For coupon concurrency test",
            inventory=10,
        )
        coupon = Coupon.objects.create(
            user=user,
            code=f"SAVE-CONC{uuid.uuid4().hex[:6].upper()}",
            percent_off=10,
            milestone=9002,
            status=CouponStatus.AVAILABLE,
        )
        CartService().add_item(
            user_id=user.user_id,
            product_id=product.pk,
            quantity=1,
        )

        barrier = threading.Barrier(2)
        results: list[dict] = []
        errors: list[BaseException] = []
        lock = threading.Lock()

        def run_checkout() -> None:
            try:
                barrier.wait(timeout=5)
                outcome = CheckoutService().checkout(
                    user.user_id,
                    cart.pk,
                    idempotency_key=str(uuid.uuid4()),
                    coupon_code=coupon.code,
                )
                with lock:
                    results.append(outcome)
            except BaseException as exc:
                with lock:
                    errors.append(exc)
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=run_checkout),
            threading.Thread(target=run_checkout),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)

        self.assertEqual(len(results), 1, f"results={results!r} errors={errors!r}")
        self.assertEqual(len(errors), 1, f"results={results!r} errors={errors!r}")

        err = errors[0]
        self.assertTrue(
            isinstance(err, (EmptyCartError, CouponNotAvailableError))
            or (
                isinstance(err, OperationalError)
                and "locked" in str(err).lower()
            ),
            msg=f"unexpected loser error: {err!r}",
        )

        coupon.refresh_from_db()
        self.assertEqual(coupon.status, CouponStatus.REDEEMED)
        self.assertEqual(Order.objects.filter(coupon=coupon).count(), 1)
        self.assertGreater(
            Decimal(results[0]["order"]["discount_total"]),
            Decimal("0"),
        )
