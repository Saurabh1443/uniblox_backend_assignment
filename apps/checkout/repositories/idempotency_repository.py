from __future__ import annotations

from datetime import datetime

from apps.checkout.models import IdempotencyRecord, IdempotencyStatus
from apps.orders.models import Order
from apps.users.models import User


class IdempotencyRepository:
    def create_in_progress(
        self,
        *,
        user: User,
        key: str,
        domain: str,
        request_hash: str,
        expires_at: datetime | None,
    ) -> IdempotencyRecord:
        return IdempotencyRecord.objects.create(
            user=user,
            key=key,
            domain=domain,
            request_hash=request_hash,
            status=IdempotencyStatus.IN_PROGRESS,
            expires_at=expires_at,
        )

    def get_for_update(self, *, user_id: int, key: str) -> IdempotencyRecord:
        """Lock existing row; must run inside transaction.atomic()."""
        return IdempotencyRecord.objects.select_for_update().get(
            user_id=user_id, key=key
        )

    def mark_fulfilled(
        self,
        record: IdempotencyRecord,
        *,
        response_code: int,
        response_body: dict,
        order: Order | None,
    ) -> IdempotencyRecord:
        record.status = IdempotencyStatus.FULFILLED
        record.response_code = response_code
        record.response_body = response_body
        record.order = order
        record.save(
            update_fields=[
                "status",
                "response_code",
                "response_body",
                "order",
                "updated_at",
            ]
        )
        return record

    def mark_failed(self, record: IdempotencyRecord) -> IdempotencyRecord:
        record.status = IdempotencyStatus.FAILED
        record.save(update_fields=["status", "updated_at"])
        return record

    def reclaim_failed(
        self,
        record: IdempotencyRecord,
        *,
        request_hash: str,
        expires_at: datetime | None,
    ) -> IdempotencyRecord:
        record.status = IdempotencyStatus.IN_PROGRESS
        record.request_hash = request_hash
        record.response_code = None
        record.response_body = None
        record.order = None
        record.expires_at = expires_at
        record.save(
            update_fields=[
                "status",
                "request_hash",
                "response_code",
                "response_body",
                "order",
                "expires_at",
                "updated_at",
            ]
        )
        return record
