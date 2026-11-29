from __future__ import annotations


class CheckoutServiceError(Exception):
    """Base error for checkout domain; message is safe to return to the client."""


class CartUserMismatchError(CheckoutServiceError):
    """cart_id does not belong to the given user_id."""


class EmptyCartError(CheckoutServiceError):
    """Checkout attempted on a cart with no items."""


class InsufficientStockError(CheckoutServiceError):
    """One or more cart lines exceed available inventory."""

    def __init__(self, items: list[dict]):
        self.items = items
        super().__init__("insufficient_inventory")


class IdempotencyKeyRequiredError(CheckoutServiceError):
    """Checkout requires an Idempotency-Key header."""


class IdempotencyRequestMismatchError(CheckoutServiceError):
    """Same Idempotency-Key used with a different request body."""


class IdempotencyKeyInProgressError(CheckoutServiceError):
    """Same Idempotency-Key is currently being processed."""
