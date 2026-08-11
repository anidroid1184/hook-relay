"""Adversarial tests for idempotency and duplicate event handling."""

import asyncio
import json

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from hook_relay.database import OutboxMessage, WebhookEvent
from tests.conftest import make_signed_headers


class TestIdempotency:
    """Ensure duplicate event IDs are processed exactly once."""

    @pytest.mark.asyncio
    async def test_duplicate_event_id_returns_duplicate_status(
        self, client: AsyncClient
    ) -> None:
        body = json.dumps({"invoice": "inv_001"}).encode()
        headers = make_signed_headers(body=body, event_id="evt_dup_001")

        first = await client.post("/webhooks/ingest", content=body, headers=headers)
        second = await client.post("/webhooks/ingest", content=body, headers=headers)

        assert first.status_code == 200
        assert first.json()["duplicate"] is False
        assert second.status_code == 200
        assert second.json()["duplicate"] is True
        assert second.json()["status"] == "duplicate"

    @pytest.mark.asyncio
    async def test_only_one_outbox_row_for_duplicate(
        self, client: AsyncClient, db_session
    ) -> None:
        body = json.dumps({"item": "widget"}).encode()
        event_id = "evt_single_outbox"
        headers = make_signed_headers(body=body, event_id=event_id)

        await client.post("/webhooks/ingest", content=body, headers=headers)
        await client.post("/webhooks/ingest", content=body, headers=headers)
        await client.post("/webhooks/ingest", content=body, headers=headers)

        event_count = await db_session.scalar(
            select(func.count()).select_from(WebhookEvent).where(WebhookEvent.event_id == event_id)
        )
        outbox_count = await db_session.scalar(
            select(func.count())
            .select_from(OutboxMessage)
            .where(OutboxMessage.event_id == event_id)
        )

        assert event_count == 1
        assert outbox_count == 1

    @pytest.mark.asyncio
    async def test_concurrent_duplicate_submissions(
        self, client: AsyncClient, db_engine
    ) -> None:
        body = json.dumps({"race": True}).encode()
        event_id = "evt_concurrent_race"
        headers = make_signed_headers(body=body, event_id=event_id)

        async def submit() -> int:
            response = await client.post("/webhooks/ingest", content=body, headers=headers)
            return response.status_code

        results = await asyncio.gather(*[submit() for _ in range(10)])
        assert all(code == 200 for code in results)

        session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
        async with session_factory() as verify_session:
            event_count = await verify_session.scalar(
                select(func.count())
                .select_from(WebhookEvent)
                .where(WebhookEvent.event_id == event_id)
            )
            outbox_count = await verify_session.scalar(
                select(func.count())
                .select_from(OutboxMessage)
                .where(OutboxMessage.event_id == event_id)
            )

        assert event_count == 1
        assert outbox_count == 1
