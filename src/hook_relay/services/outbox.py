"""Outbox query and dispatch services."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from hook_relay.config import Settings
from hook_relay.database import OutboxMessage, OutboxStatus

logger = logging.getLogger(__name__)


async def list_outbox_messages(
    session: AsyncSession,
    *,
    status: OutboxStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[OutboxMessage], int]:
    """Return outbox messages with optional status filter."""
    base_query = select(OutboxMessage)
    count_query = select(func.count()).select_from(OutboxMessage)

    if status is not None:
        base_query = base_query.where(OutboxMessage.status == status.value)
        count_query = count_query.where(OutboxMessage.status == status.value)

    total = int(await session.scalar(count_query) or 0)
    result = await session.scalars(
        base_query.order_by(OutboxMessage.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.all()), total


async def get_outbox_stats(session: AsyncSession) -> dict[str, int]:
    """Return aggregate counts grouped by outbox status."""
    rows = await session.execute(
        select(OutboxMessage.status, func.count())
        .group_by(OutboxMessage.status)
    )
    counts = {status.value: 0 for status in OutboxStatus}
    for status_value, count in rows.all():
        counts[status_value] = int(count)

    counts["total"] = sum(counts[s.value] for s in OutboxStatus)
    return counts


async def claim_pending_messages(
    session: AsyncSession,
    *,
    batch_size: int = 10,
) -> list[OutboxMessage]:
    """Atomically claim pending outbox messages for processing."""
    now = datetime.now(UTC)

    pending_subquery = (
        select(OutboxMessage.id)
        .where(OutboxMessage.status == OutboxStatus.PENDING.value)
        .order_by(OutboxMessage.created_at)
        .limit(batch_size)
        .subquery()
    )

    result = await session.scalars(
        update(OutboxMessage)
        .where(
            OutboxMessage.id.in_(select(pending_subquery.c.id)),
            OutboxMessage.status == OutboxStatus.PENDING.value,
        )
        .values(status=OutboxStatus.PROCESSING.value, updated_at=now)
        .returning(OutboxMessage)
    )
    claimed = list(result.all())
    await session.commit()
    return claimed


async def deliver_message(
    session: AsyncSession,
    message: OutboxMessage,
    *,
    settings: Settings,
    client: httpx.AsyncClient,
) -> None:
    """Attempt downstream delivery with retry bookkeeping."""
    now = datetime.now(UTC)
    message.attempts += 1
    message.updated_at = now

    try:
        response = await client.post(
            settings.downstream_url,
            content=message.payload,
            headers={
                "Content-Type": "application/json",
                "X-Event-Id": message.event_id,
                "X-Outbox-Id": str(message.id),
            },
            timeout=10.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        message.last_error = str(exc)
        if message.attempts >= settings.max_retry_attempts:
            message.status = OutboxStatus.FAILED.value
        else:
            message.status = OutboxStatus.PENDING.value
            delay = settings.retry_base_delay_seconds * (2 ** (message.attempts - 1))
            await asyncio.sleep(min(delay, 30.0))
        await session.commit()
        return

    message.status = OutboxStatus.DELIVERED.value
    message.delivered_at = now
    message.last_error = None
    await session.commit()


async def recover_stale_processing(
    session: AsyncSession,
    *,
    stale_seconds: int = 60,
) -> int:
    """Reset processing messages stuck after a crash mid-dispatch."""
    cutoff = datetime.now(UTC).timestamp() - stale_seconds
    cutoff_dt = datetime.fromtimestamp(cutoff, tz=UTC)

    result = await session.execute(
        update(OutboxMessage)
        .where(
            OutboxMessage.status == OutboxStatus.PROCESSING.value,
            OutboxMessage.updated_at < cutoff_dt,
        )
        .values(
            status=OutboxStatus.PENDING.value,
            updated_at=datetime.now(UTC),
        )
    )
    await session.commit()
    return int(result.rowcount or 0)
