from __future__ import annotations

from apps.products.models import Product


class ProductRepository:
    def get_by_id(self, product_id: int) -> Product:
        return Product.objects.get(pk=product_id)

    def get_by_id_for_update(self, product_id: int) -> Product:
        """Lock a single product row; must run inside transaction.atomic()."""
        return Product.objects.select_for_update().get(pk=product_id)

    def list_products(
        self,
        *,
        product_id: int | None = None,
        name: str | None = None,
    ) -> list[Product]:
        qs = Product.objects.all().order_by("id")
        if product_id is not None:
            qs = qs.filter(pk=product_id)
        if name is not None:
            qs = qs.filter(name__icontains=name)
        return list(qs)

    def decrement_inventory(self, product: Product, quantity: int) -> Product:
        """
        Subtract quantity from a already-locked product row.
        Caller must have validated quantity <= inventory.
        """
        product.inventory -= quantity
        product.save(update_fields=["inventory"])
        return product
