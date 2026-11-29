class ProductServiceError(Exception):
    """Base error for product domain; message is safe to return to the client."""


class ProductNotFoundError(ProductServiceError):
    pass
