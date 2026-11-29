class OrderServiceError(Exception):
    """Base error for order domain; message is safe to return to the client."""


class OrderNotFoundError(OrderServiceError):
    pass
