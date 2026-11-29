from __future__ import annotations

import threading
import uuid

from django.db import OperationalError, connections
from django.test import TransactionTestCase

from apps.carts.models import Cart
from apps.carts.services.cart_service import CartService
from apps.checkout.errors import InsufficientStockError
from apps.checkout.services.checkout_service import CheckoutService
from apps.orders.models import Order
from apps.products.models import Product
from apps.users.models import Role, User


class CheckoutConcurrencyTests(TransactionTestCase):
    """
    Competing checkouts must not oversell.
    Uses TransactionTestCase + threads so DB work can interleave (GIL released on I/O).
    """

    def test_two_buyers_one_unit_only_one_succeeds(self):
        # TransactionTestCase flushes seed data; create buyers/product here.
        users = [
            User.objects.create(
                email=f"inv-conc-{i}-{uuid.uuid4().hex[:6]}@example.com",
                name=f"Inv Conc Buyer {i}",
                role=Role.USER,
            )
            for i in (1, 2)
        ]
        product = Product.objects.create(
            name=f"Scarce Item {uuid.uuid4().hex[:6]}",
            price=499,
            description="Inventory concurrency test",
            inventory=1,
        )

        for user in users:
            CartService().add_item(
                user_id=user.user_id,
                product_id=product.pk,
                quantity=1,
            )

        barrier = threading.Barrier(2)
        results: list[dict] = []
        errors: list[BaseException] = []
        lock = threading.Lock()

        def run_checkout(user: User) -> None:
            try:
                barrier.wait(timeout=5)
                cart = Cart.objects.get(user=user)
                outcome = CheckoutService().checkout(
                    user.user_id,
                    cart.pk,
                    idempotency_key=str(uuid.uuid4()),
                )
                with lock:
                    results.append(outcome)
            except BaseException as exc:
                with lock:
                    errors.append(exc)
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=run_checkout, args=(users[0],)),
            threading.Thread(target=run_checkout, args=(users[1],)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)

        self.assertEqual(len(results), 1, f"results={results!r} errors={errors!r}")
        self.assertEqual(len(errors), 1, f"results={results!r} errors={errors!r}")
        # Prefer InsufficientStockError; SQLite may surface lock contention instead.
        err = errors[0]
        self.assertTrue(
            isinstance(err, InsufficientStockError)
            or (
                isinstance(err, OperationalError)
                and "locked" in str(err).lower()
            ),
            msg=f"unexpected loser error: {err!r}",
        )

        product.refresh_from_db()
        self.assertEqual(product.inventory, 0)
        self.assertEqual(Order.objects.count(), 1)
