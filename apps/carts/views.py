import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.carts.errors import (
    CartItemNotFoundError,
    CartNotFoundError,
    CartServiceError,
)
from apps.carts.services.cart_service import CartService
from apps.products.errors import ProductNotFoundError


@csrf_exempt
@require_http_methods(["GET"])
def get_cart(request):
    """GET /api/cart/?user_id=<id> — view cart with items and totals."""
    try:
        user_id = int(request.GET["user_id"])
    except KeyError:
        return JsonResponse(
            {"error": "Missing required query param: user_id"},
            status=400,
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {"error": "user_id must be an integer"},
            status=400,
        )

    try:
        result = CartService().get_cart(user_id)
    except CartNotFoundError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except CartServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(result, status=200)


@csrf_exempt
@require_http_methods(["POST"])
def add_to_cart(request):
    """POST /api/cart/items/ — add item to cart."""
    try:
        body = json.loads(request.body.decode() or "{}")
        user_id = int(body["user_id"])
        product_id = int(body["product_id"])
        quantity = int(body["quantity"])
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON body"}, status=400)
    except KeyError as exc:
        return JsonResponse(
            {"error": f"Missing required field: {exc.args[0]}"},
            status=400,
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {"error": "user_id, product_id, and quantity must be integers"},
            status=400,
        )

    if quantity < 1:
        return JsonResponse(
            {"error": "quantity must be at least 1"},
            status=400,
        )

    try:
        result = CartService().add_item(user_id, product_id, quantity)
    except (CartNotFoundError, ProductNotFoundError) as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except CartServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(result, status=200)


@csrf_exempt
@require_http_methods(["DELETE"])
def remove_from_cart(request, product_id: int):
    """DELETE /api/cart/items/<product_id>/ — remove line from cart."""
    try:
        body = json.loads(request.body.decode() or "{}")
        user_id = int(body["user_id"])
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON body"}, status=400)
    except KeyError as exc:
        return JsonResponse(
            {"error": f"Missing required field: {exc.args[0]}"},
            status=400,
        )
    except (TypeError, ValueError):
        return JsonResponse({"error": "user_id must be an integer"}, status=400)

    try:
        result = CartService().remove_item(user_id, product_id)
    except (CartNotFoundError, CartItemNotFoundError) as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except CartServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(result, status=200)
