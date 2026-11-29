from __future__ import annotations

import uuid

from django.test import TestCase

from apps.carts.errors import InsufficientInventoryError
from apps.carts.models import CartItem
from apps.carts.services.cart_service import CartService
from apps.products.models import Product
from apps.users.models import Role, User


class CartSoftInventoryTests(TestCase):
    """Add-to-cart soft-checks quantity against product.inventory (no stock hold)."""

    def setUp(self):
        self.user = User.objects.create(
            email=f"cart-inv-{uuid.uuid4().hex[:8]}@example.com",
            name="Cart Inventory Buyer",
            role=Role.USER,
        )
        self.product = Product.objects.create(
            name=f"Soft Inv Product {uuid.uuid4().hex[:6]}",
            price=1500,
            description="Soft inventory tests",
            inventory=2,
        )
        self.svc = CartService()

    def test_reject_quantity_above_inventory(self):
        with self.assertRaises(InsufficientInventoryError):
            self.svc.add_item(
                user_id=self.user.user_id,
                product_id=self.product.pk,
                quantity=3,
            )
        self.assertFalse(
            CartItem.objects.filter(
                cart__user=self.user, product=self.product
            ).exists()
        )

    def test_allow_quantity_within_inventory(self):
        result = self.svc.add_item(
            user_id=self.user.user_id,
            product_id=self.product.pk,
            quantity=2,
        )
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["product_id"], self.product.pk)
        self.assertEqual(result["items"][0]["quantity"], 2)

    def test_absolute_set_still_soft_checked(self):
        self.svc.add_item(
            user_id=self.user.user_id,
            product_id=self.product.pk,
            quantity=1,
        )
        with self.assertRaises(InsufficientInventoryError):
            self.svc.add_item(
                user_id=self.user.user_id,
                product_id=self.product.pk,
                quantity=5,
            )
        item = CartItem.objects.get(cart__user=self.user, product=self.product)
        self.assertEqual(item.quantity, 1)
