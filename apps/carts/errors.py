class CartServiceError(Exception):
    """Base error for cart domain; message is safe to return to the client."""


class CartNotFoundError(CartServiceError):
    pass


class InsufficientInventoryError(CartServiceError):
    pass


class CartItemNotFoundError(CartServiceError):
    pass
