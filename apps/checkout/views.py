import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.carts.errors import CartNotFoundError
from apps.checkout.errors import (
    CartUserMismatchError,
    CheckoutServiceError,
    EmptyCartError,
    IdempotencyKeyInProgressError,
    IdempotencyKeyRequiredError,
    IdempotencyRequestMismatchError,
    InsufficientStockError,
)
from apps.checkout.services.checkout_service import CheckoutService
from apps.coupons.errors import (
    CouponNotAvailableError,
    CouponNotFoundError,
    CouponNotOwnedError,
)
from apps.products.errors import ProductNotFoundError
from apps.users.errors import UserNotFoundError


@csrf_exempt
@require_http_methods(["POST"])
def checkout(request):
    """POST /api/checkout/ — place order; requires Idempotency-Key header."""
    idempotency_key = request.headers.get("Idempotency-Key", "").strip()
    if not idempotency_key:
        return JsonResponse(
            {"error": "Idempotency-Key header is required"},
            status=400,
        )

    try:
        body = json.loads(request.body.decode() or "{}")
        user_id = int(body["user_id"])
        cart_id = int(body["cart_id"])
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON body"}, status=400)
    except KeyError as exc:
        return JsonResponse(
            {"error": f"Missing required field: {exc.args[0]}"},
            status=400,
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {"error": "user_id and cart_id must be integers"},
            status=400,
        )

    raw_code = body.get("coupon_code")
    if raw_code is None or raw_code == "":
        coupon_code = None
    elif isinstance(raw_code, str):
        coupon_code = raw_code.strip() or None
    else:
        return JsonResponse(
            {"error": "coupon_code must be a string"},
            status=400,
        )

    try:
        result = CheckoutService().checkout(
            user_id,
            cart_id,
            idempotency_key=idempotency_key,
            coupon_code=coupon_code,
        )
    except (
        UserNotFoundError,
        CartNotFoundError,
        ProductNotFoundError,
        CouponNotFoundError,
    ) as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except InsufficientStockError as exc:
        return JsonResponse(
            {"error": "insufficient_inventory", "items": exc.items},
            status=400,
        )
    except (
        IdempotencyRequestMismatchError,
        IdempotencyKeyInProgressError,
    ) as exc:
        return JsonResponse({"error": str(exc)}, status=409)
    except (
        CartUserMismatchError,
        EmptyCartError,
        CouponNotOwnedError,
        CouponNotAvailableError,
        IdempotencyKeyRequiredError,
    ) as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except CheckoutServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(result, status=200)
