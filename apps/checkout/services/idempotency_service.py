from __future__ import annotations

import hashlib
import json
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.checkout.errors import (
    IdempotencyKeyInProgressError,
    IdempotencyRequestMismatchError,
)
from apps.checkout.models import IdempotencyRecord, IdempotencyStatus
from apps.checkout.repositories.idempotency_repository import IdempotencyRepository
from apps.orders.models import Order
from apps.users.models import User

DOMAIN_CHECKOUT = "checkout"
DEFAULT_TTL = timedelta(hours=24)


class IdempotencyService:
    def __init__(self, repository: IdempotencyRepository | None = None):
        self.repository = repository or IdempotencyRepository()

    @staticmethod
    def request_hash(
        *,
        user_id: int,
        cart_id: int,
        coupon_code: str | None,
    ) -> str:
        payload = {
            "cart_id": cart_id,
            "coupon_code": coupon_code,
            "user_id": user_id,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def claim(
        self,
        *,
        user: User,
        key: str,
        request_hash: str,
        domain: str = DOMAIN_CHECKOUT,
    ) -> tuple[IdempotencyRecord, bool]:
        """
        Insert-first claim for a fresh key.

        Returns (record, should_replay).
        Must run inside the caller's transaction.atomic().
        Uses a savepoint so IntegrityError does not abort the outer txn.
        """
        expires_at = timezone.now() + DEFAULT_TTL
        try:
            with transaction.atomic():
                record = self.repository.create_in_progress(
                    user=user,
                    key=key,
                    domain=domain,
                    request_hash=request_hash,
                    expires_at=expires_at,
                )
            return record, False
        except IntegrityError:
            record = self.repository.get_for_update(user_id=user.user_id, key=key)
            return self._handle_existing(record, request_hash, expires_at)

    def _handle_existing(
        self,
        record: IdempotencyRecord,
        request_hash: str,
        expires_at,
    ) -> tuple[IdempotencyRecord, bool]:
        if record.request_hash != request_hash:
            raise IdempotencyRequestMismatchError(
                "Idempotency-Key was reused with a different request body"
            )

        if record.status == IdempotencyStatus.FULFILLED:
            return record, True

        if record.status == IdempotencyStatus.IN_PROGRESS:
            raise IdempotencyKeyInProgressError(
                "A request with this Idempotency-Key is already in progress"
            )

        if record.status == IdempotencyStatus.FAILED:
            record = self.repository.reclaim_failed(
                record,
                request_hash=request_hash,
                expires_at=expires_at,
            )
            return record, False

        raise IdempotencyKeyInProgressError(
            f"Unexpected idempotency status={record.status}"
        )

    def fulfill(
        self,
        record: IdempotencyRecord,
        *,
        response_body: dict,
        order: Order,
        response_code: int = 200,
    ) -> IdempotencyRecord:
        """Must run inside the caller's transaction.atomic() after success."""
        return self.repository.mark_fulfilled(
            record,
            response_code=response_code,
            response_body=response_body,
            order=order,
        )

    def mark_failed(self, record: IdempotencyRecord) -> IdempotencyRecord:
        """Optional durable failure; same-txn rollback also clears a fresh claim."""
        return self.repository.mark_failed(record)
