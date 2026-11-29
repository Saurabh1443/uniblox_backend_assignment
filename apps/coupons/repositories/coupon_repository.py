from __future__ import annotations

from django.db.models import Count, Q

from apps.coupons.models import Coupon, CouponStatus
from apps.users.models import User


class CouponRepository:
    def exists_for_user_milestone(self, user_id: int, milestone: int) -> bool:
        return Coupon.objects.filter(user_id=user_id, milestone=milestone).exists()

    def aggregate_status_counts(self) -> dict:
        return Coupon.objects.aggregate(
            generated=Count("id"),
            available=Count("id", filter=Q(status=CouponStatus.AVAILABLE)),
            redeemed=Count("id", filter=Q(status=CouponStatus.REDEEMED)),
            expired=Count("id", filter=Q(status=CouponStatus.EXPIRED)),
        )

    def get_for_update_by_code(self, code: str) -> Coupon:
        """Lock coupon row; must run inside transaction.atomic()."""
        return Coupon.objects.select_for_update().get(code=code)

    def create(
        self,
        *,
        user: User,
        code: str,
        percent_off: int,
        milestone: int,
        status: str = CouponStatus.AVAILABLE,
    ) -> Coupon:
        return Coupon.objects.create(
            user=user,
            code=code,
            percent_off=percent_off,
            milestone=milestone,
            status=status,
        )

    def mark_redeemed(self, coupon: Coupon) -> Coupon:
        coupon.status = CouponStatus.REDEEMED
        coupon.save(update_fields=["status"])
        return coupon
