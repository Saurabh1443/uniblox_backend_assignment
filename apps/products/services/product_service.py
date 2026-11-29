from __future__ import annotations

from decimal import Decimal

from apps.products.errors import ProductNotFoundError
from apps.products.models import Product
from apps.products.repositories.product_repository import ProductRepository


class ProductService:
    def __init__(self, repository: ProductRepository | None = None):
        self.repository = repository or ProductRepository()

    def get_products(
        self,
        *,
        product_id: int | None = None,
        name: str | None = None,
    ) -> dict:
        """
        - neither → all products
        - optional id and/or name filters (name uses icontains)
        """
        products = self.repository.list_products(
            product_id=product_id,
            name=name,
        )
        return {"products": [self.serialize_product(p) for p in products]}

    def get_product(self, product_id: int) -> Product:
        try:
            return self.repository.get_by_id(product_id)
        except Product.DoesNotExist as exc:
            raise ProductNotFoundError(
                f"Product id={product_id} not found"
            ) from exc

    def get_product_for_update(self, product_id: int) -> Product:
        """
        Lock product row for checkout inventory. Call inside transaction.atomic().
        """
        try:
            return self.repository.get_by_id_for_update(product_id)
        except Product.DoesNotExist as exc:
            raise ProductNotFoundError(
                f"Product id={product_id} not found"
            ) from exc

    def decrement_inventory(self, product: Product, quantity: int) -> Product:
        """Decrement stock on a locked product. Call inside transaction.atomic()."""
        return self.repository.decrement_inventory(product, quantity)

    @staticmethod
    def serialize_product(product: Product) -> dict:
        unit_price = (Decimal(product.price) / Decimal("100")).quantize(
            Decimal("0.01")
        )
        return {
            "product_id": product.pk,
            "name": product.name,
            "description": product.description,
            "price": str(unit_price),
            "price_cents": product.price,
            "inventory": product.inventory,
        }
