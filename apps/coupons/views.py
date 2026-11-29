import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.coupons.errors import (
    CouponServiceError,
    ForbiddenAdminError,
    NoEligibleMilestoneError,
)
from apps.coupons.services.coupon_service import CouponService
from apps.users.errors import UserNotFoundError


@csrf_exempt
@require_http_methods(["POST"])
def generate_coupon(request):
    """
    POST /api/admin/coupons/generate/
    Body: {"admin_user_id": 1, "user_id": 2}

    Administrative: generate a per-user milestone coupon when eligible.
    """
    try:
        body = json.loads(request.body.decode() or "{}")
        admin_user_id = int(body["admin_user_id"])
        user_id = int(body["user_id"])
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON body"}, status=400)
    except KeyError as exc:
        return JsonResponse(
            {"error": f"Missing required field: {exc.args[0]}"},
            status=400,
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {"error": "admin_user_id and user_id must be integers"},
            status=400,
        )

    try:
        result = CouponService().generate_for_user(
            admin_user_id=admin_user_id,
            user_id=user_id,
        )
    except UserNotFoundError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except ForbiddenAdminError as exc:
        return JsonResponse({"error": str(exc)}, status=403)
    except NoEligibleMilestoneError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except CouponServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(result, status=201)
