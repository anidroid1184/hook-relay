"""Webhook ingestion and idempotency services."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hook_relay.database import OutboxMessage, OutboxStatus, WebhookEvent


class DuplicateEventError(Exception):
    """Raised when the same event_id was already processed."""

    def __init__(self, event_id: str) -> None:
        self.event_id = event_id
        super().__init__(f"Duplicate event_id: {event_id}")


@dataclass(frozen=True, slots=True)
class IngestResult:
    """Result of persisting a webhook event with outbox row."""

    event_id: str
    outbox_id: int
    duplicate: bool = False


async def ingest_webhook_event(
    session: AsyncSession,
    *,
    event_id: str,
    event_type: str,
    payload: dict[str, object],
) -> IngestResult:
    """Persist webhook event and outbox message atomically (transactional outbox)."""
    payload_json = json.dumps(payload, separators=(",", ":"), sort_keys=True)

    event = WebhookEvent(
        event_id=event_id,
        event_type=event_type,
        payload=payload_json,
    )
    outbox = OutboxMessage(
        event_id=event_id,
        payload=payload_json,
        status=OutboxStatus.PENDING.value,
    )

    session.add(event)
    session.add(outbox)

    try:
        await session.flush()
        outbox_id = outbox.id
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return IngestResult(event_id=event_id, outbox_id=0, duplicate=True)

    return IngestResult(event_id=event_id, outbox_id=outbox_id, duplicate=False)
