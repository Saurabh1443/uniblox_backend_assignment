from __future__ import annotations

import json
import uuid

from django.test import Client, TestCase

from apps.carts.models import Cart
from apps.carts.services.cart_service import CartService
from apps.checkout.errors import IdempotencyRequestMismatchError
from apps.checkout.models import IdempotencyRecord, IdempotencyStatus
from apps.checkout.services.checkout_service import CheckoutService
from apps.orders.models import Order
from apps.products.models import Product
from apps.users.models import Role, User


class CheckoutIdempotencyTests(TestCase):
    """Repeated checkout with the same Idempotency-Key must not double-charge."""

    def setUp(self):
        self.user = User.objects.filter(role=Role.USER).first()
        self.assertIsNotNone(self.user)
        self.cart = Cart.objects.get(user=self.user)
        self.product = Product.objects.filter(inventory__gte=2).order_by("id").first()
        self.assertIsNotNone(self.product)
        self.inventory_before = self.product.inventory
        CartService().add_item(
            user_id=self.user.user_id,
            product_id=self.product.pk,
            quantity=1,
        )
        self.svc = CheckoutService()
        self.key = str(uuid.uuid4())

    def test_same_key_replays_same_order_without_second_inventory_hit(self):
        first = self.svc.checkout(
            self.user.user_id,
            self.cart.pk,
            idempotency_key=self.key,
        )
        order_id = first["order"]["order_id"]

        second = self.svc.checkout(
            self.user.user_id,
            self.cart.pk,
            idempotency_key=self.key,
        )

        self.assertEqual(second["order"]["order_id"], order_id)
        self.assertEqual(first, second)
        self.assertEqual(Order.objects.filter(pk=order_id).count(), 1)
        self.assertEqual(
            Order.objects.filter(user=self.user).count(),
            1,
        )

        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory, self.inventory_before - 1)

        record = IdempotencyRecord.objects.get(user=self.user, key=self.key)
        self.assertEqual(record.status, IdempotencyStatus.FULFILLED)
        self.assertEqual(record.order_id, order_id)

    def test_same_key_different_body_raises_mismatch(self):
        self.svc.checkout(
            self.user.user_id,
            self.cart.pk,
            idempotency_key=self.key,
            coupon_code=None,
        )

        with self.assertRaises(IdempotencyRequestMismatchError):
            self.svc.checkout(
                self.user.user_id,
                self.cart.pk,
                idempotency_key=self.key,
                coupon_code="SAVE-OTHER",
            )

        self.assertEqual(Order.objects.filter(user=self.user).count(), 1)


class CheckoutIdempotencyApiTests(TestCase):
    """HTTP-level idempotency via Idempotency-Key header."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.filter(role=Role.USER).first()
        self.cart = Cart.objects.get(user=self.user)
        self.product = Product.objects.filter(inventory__gte=2).order_by("id").first()
        CartService().add_item(
            user_id=self.user.user_id,
            product_id=self.product.pk,
            quantity=1,
        )
        self.key = str(uuid.uuid4())
        self.body = {
            "user_id": self.user.user_id,
            "cart_id": self.cart.pk,
        }

    def test_api_replay_returns_same_order(self):
        r1 = self.client.post(
            "/api/checkout/",
            data=json.dumps(self.body),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=self.key,
        )
        r2 = self.client.post(
            "/api/checkout/",
            data=json.dumps(self.body),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=self.key,
        )

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r1.json()["order"]["order_id"], r2.json()["order"]["order_id"])

    def test_api_mismatch_returns_409(self):
        self.client.post(
            "/api/checkout/",
            data=json.dumps(self.body),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=self.key,
        )
        mismatch = {**self.body, "coupon_code": "SAVE-OTHER"}
        r2 = self.client.post(
            "/api/checkout/",
            data=json.dumps(mismatch),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=self.key,
        )
        self.assertEqual(r2.status_code, 409)

    def test_api_missing_idempotency_key_returns_400(self):
        response = self.client.post(
            "/api/checkout/",
            data=json.dumps(self.body),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Idempotency-Key", response.json()["error"])
