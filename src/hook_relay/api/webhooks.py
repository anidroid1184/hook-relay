"""Webhook ingestion API routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from hook_relay.config import Settings, get_settings
from hook_relay.database import get_session
from hook_relay.schemas import WebhookAcceptedResponse, WebhookErrorResponse
from hook_relay.security import (
    EVENT_ID_HEADER,
    EVENT_TYPE_HEADER,
    SIGNATURE_HEADER,
    verify_signature,
)
from hook_relay.services.webhook import ingest_webhook_event

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post(
    "/ingest",
    response_model=WebhookAcceptedResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": WebhookErrorResponse},
        status.HTTP_400_BAD_REQUEST: {"model": WebhookErrorResponse},
    },
)
async def ingest_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    signature: str | None = Header(default=None, alias=SIGNATURE_HEADER),
    event_id: str | None = Header(default=None, alias=EVENT_ID_HEADER),
    event_type: str | None = Header(default=None, alias=EVENT_TYPE_HEADER),
) -> WebhookAcceptedResponse:
    """Receive a signed webhook, verify HMAC, and enqueue via transactional outbox."""
    body = await request.body()

    verification = verify_signature(
        secret=settings.webhook_secret.get_secret_value(),
        header_value=signature,
        body=body,
        tolerance_seconds=settings.timestamp_tolerance_seconds,
    )
    if not verification.valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=verification.error_message or "Invalid signature",
            headers={"X-Error-Code": str(verification.error_code)},
        )

    if not event_id or not event_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing X-Event-Id or X-Event-Type headers",
        )

    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payload must be a JSON object",
        )

    result = await ingest_webhook_event(
        session,
        event_id=event_id,
        event_type=event_type,
        payload=payload,
    )

    return WebhookAcceptedResponse(
        event_id=result.event_id,
        status="accepted" if not result.duplicate else "duplicate",
        duplicate=result.duplicate,
    )
