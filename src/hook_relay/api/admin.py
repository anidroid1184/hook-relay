"""Admin and monitoring API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from hook_relay import __version__
from hook_relay.config import Settings, get_settings
from hook_relay.database import OutboxStatus, get_session
from hook_relay.schemas import (
    HealthResponse,
    OutboxListResponse,
    OutboxMessageResponse,
    OutboxStatsResponse,
)
from hook_relay.services.outbox import get_outbox_stats, list_outbox_messages

router = APIRouter(tags=["admin"])


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Liveness probe."""
    return HealthResponse(status="ok", app=settings.app_name, version=__version__)


@router.get("/admin/outbox", response_model=OutboxListResponse)
async def list_outbox(
    session: AsyncSession = Depends(get_session),
    status_filter: OutboxStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> OutboxListResponse:
    """List outbox messages with optional status filter."""
    messages, total = await list_outbox_messages(
        session,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    items = [
        OutboxMessageResponse(
            id=msg.id,
            event_id=msg.event_id,
            status=msg.status,
            attempts=msg.attempts,
            last_error=msg.last_error,
            created_at=msg.created_at,
            updated_at=msg.updated_at,
            delivered_at=msg.delivered_at,
        )
        for msg in messages
    ]
    return OutboxListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/admin/outbox/stats", response_model=OutboxStatsResponse)
async def outbox_stats(
    session: AsyncSession = Depends(get_session),
) -> OutboxStatsResponse:
    """Return aggregate outbox statistics."""
    stats = await get_outbox_stats(session)
    return OutboxStatsResponse(**stats)
