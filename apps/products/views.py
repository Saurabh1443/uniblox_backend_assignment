from __future__ import annotations

from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from apps.products.services.product_service import ProductService


@require_http_methods(["GET"])
def get_products(request):
    """
    GET /api/products/
    GET /api/products/?id=<id>
    GET /api/products/?name=<substring>
    """
    product_id = None
    name = None

    raw_id = request.GET.get("id")
    if raw_id is not None and raw_id != "":
        try:
            product_id = int(raw_id)
        except (TypeError, ValueError):
            return JsonResponse(
                {"error": "id must be an integer"},
                status=400,
            )

    raw_name = request.GET.get("name")
    if raw_name is not None and raw_name != "":
        name = raw_name.strip() or None

    result = ProductService().get_products(product_id=product_id, name=name)
    return JsonResponse(result, status=200)
