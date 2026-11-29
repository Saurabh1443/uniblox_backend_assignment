from __future__ import annotations

from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from apps.orders.errors import OrderNotFoundError
from apps.orders.services.order_service import OrderService
from apps.orders.services.report_service import AdminReportService
from apps.users.errors import UserNotFoundError


@require_http_methods(["GET"])
def admin_report(request):
    """GET /api/admin/report/ — read-only store summary (auth deferred)."""
    try:
        return JsonResponse(AdminReportService().get_report(), status=200)
    except Exception:
        return JsonResponse({"error": "report_unavailable"}, status=500)


@require_http_methods(["GET"])
def get_orders(request):
    """
    GET /api/orders/?order_id=<id>
    GET /api/orders/?user_id=<id>   (admin → all orders)
    """
    try:
        order_id = _optional_int(request.GET.get("order_id"), "order_id")
        user_id = _optional_int(request.GET.get("user_id"), "user_id")
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    if order_id is not None and user_id is not None:
        return JsonResponse(
            {"error": "Pass either order_id or user_id, not both"},
            status=400,
        )
    if order_id is None and user_id is None:
        return JsonResponse(
            {"error": "Pass either order_id or user_id"},
            status=400,
        )

    try:
        result = OrderService().get_orders(order_id=order_id, user_id=user_id)
    except OrderNotFoundError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except UserNotFoundError as exc:
        return JsonResponse({"error": str(exc)}, status=404)

    return JsonResponse(result, status=200)


def _optional_int(raw, field_name: str) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be an integer") from exc
