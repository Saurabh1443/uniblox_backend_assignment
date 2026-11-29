from __future__ import annotations

import secrets
import string

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.coupons.errors import (
    CouponNotAvailableError,
    CouponNotFoundError,
    CouponNotOwnedError,
    ForbiddenAdminError,
    NoEligibleMilestoneError,
)
from apps.coupons.models import Coupon, CouponStatus
from apps.coupons.repositories.coupon_repository import CouponRepository
from apps.orders.services.order_service import OrderService
from apps.users.models import Role
from apps.users.services.user_service import UserService


class CouponService:
    def __init__(
        self,
        repository: CouponRepository | None = None,
        user_service: UserService | None = None,
        order_service: OrderService | None = None,
    ):
        self.repository = repository or CouponRepository()
        self.user_service = user_service or UserService()
        self.order_service = order_service or OrderService()

    def get_available_for_update(self, *, code: str, user_id: int) -> Coupon:
        """
        Lock and validate a coupon for checkout redeem.
        Must run inside the caller's transaction.atomic().
        Codes are matched case-insensitively (stored uppercase).
        """
        normalized = self.normalize_code(code)
        try:
            coupon = self.repository.get_for_update_by_code(normalized)
        except Coupon.DoesNotExist as exc:
            raise CouponNotFoundError(f"Coupon code={normalized} not found") from exc

        if coupon.user_id != user_id:
            raise CouponNotOwnedError(
                f"Coupon code={normalized} does not belong to user_id={user_id}"
            )
        if coupon.status != CouponStatus.AVAILABLE:
            raise CouponNotAvailableError(
                f"Coupon code={normalized} is not available "
                f"(status={coupon.status})"
            )
        return coupon

    def mark_redeemed(self, coupon: Coupon) -> Coupon:
        """Must run inside the caller's transaction.atomic() after order create."""
        return self.repository.mark_redeemed(coupon)

    def status_counts(self) -> dict:
        """Read-only coupon totals for the admin report."""
        raw = self.repository.aggregate_status_counts()
        return {
            "generated": raw["generated"] or 0,
            "available": raw["available"] or 0,
            "redeemed": raw["redeemed"] or 0,
            "expired": raw["expired"] or 0,
        }

    @staticmethod
    def normalize_code(code: str) -> str:
        return code.strip().upper()

    def generate_for_user(self, *, admin_user_id: int, user_id: int) -> dict:
        """
        Admin-only: create one coupon for the oldest unrewarded milestone
        for which the target user has enough successfully placed orders.
        """
        admin = self.user_service.get_user(admin_user_id)
        if admin.role != Role.ADMIN:
            raise ForbiddenAdminError("Only admin users can generate coupons")

        user = self.user_service.get_user(user_id)
        n = int(getattr(settings, "COUPON_MILESTONE_N", 5))
        x = int(getattr(settings, "COUPON_PERCENT_OFF_X", 10))

        order_count = self.order_service.count_placed_orders(user.user_id)
        milestone = self._next_eligible_milestone(user.user_id, order_count, n)
        if milestone is None:
            raise NoEligibleMilestoneError(
                f"No unrewarded milestone for user_id={user_id} "
                f"(placed_orders={order_count}, n={n})"
            )

        with transaction.atomic():
            coupon = self._create_with_unique_code(
                user=user,
                percent_off=x,
                milestone=milestone,
            )

        return self.serialize_coupon(coupon)

    def _next_eligible_milestone(
        self, user_id: int, order_count: int, n: int
    ) -> int | None:
        if n < 1 or order_count < n:
            return None
        milestone = n
        while milestone <= order_count:
            if not self.repository.exists_for_user_milestone(user_id, milestone):
                return milestone
            milestone += n
        return None

    def _create_with_unique_code(
        self, *, user, percent_off: int, milestone: int, attempts: int = 5
    ) -> Coupon:
        last_error: Exception | None = None
        for _ in range(attempts):
            try:
                return self.repository.create(
                    user=user,
                    code=self._generate_code(),
                    percent_off=percent_off,
                    milestone=milestone,
                    status=CouponStatus.AVAILABLE,
                )
            except IntegrityError as exc:
                last_error = exc
        raise last_error  # type: ignore[misc]

    @staticmethod
    def _generate_code() -> str:
        alphabet = string.ascii_uppercase + string.digits
        suffix = "".join(secrets.choice(alphabet) for _ in range(8))
        return CouponService.normalize_code(f"SAVE-{suffix}")

    @staticmethod
    def serialize_coupon(coupon: Coupon) -> dict:
        status = coupon.status
        return {
            "coupon_id": coupon.pk,
            "code": coupon.code,
            "user_id": coupon.user_id,
            "percent_off": coupon.percent_off,
            "milestone": coupon.milestone,
            "status": status.value if hasattr(status, "value") else status,
        }
