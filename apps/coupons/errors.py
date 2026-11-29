class CouponServiceError(Exception):
    """Base error for coupon domain; message is safe to return to the client."""


class ForbiddenAdminError(CouponServiceError):
    pass


class NoEligibleMilestoneError(CouponServiceError):
    pass


class CouponNotFoundError(CouponServiceError):
    pass


class CouponNotOwnedError(CouponServiceError):
    """Coupon exists but belongs to a different user."""


class CouponNotAvailableError(CouponServiceError):
    """Coupon is redeemed, expired, or otherwise not redeemable."""
