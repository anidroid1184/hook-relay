"""Adversarial tests for concurrent outbox delivery."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from hook_relay.config import Settings
from hook_relay.database import OutboxMessage, OutboxStatus
from hook_relay.dispatcher import OutboxDispatcher
from hook_relay.services.webhook import ingest_webhook_event


class TestConcurrentDelivery:
    """Ensure concurrent dispatchers do not double-deliver the same message."""

    @pytest.mark.asyncio
    async def test_concurrent_dispatchers_deliver_once(self, db_engine) -> None:
        session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

        async with session_factory() as session:
            await ingest_webhook_event(
                session,
                event_id="evt_concurrent_dispatch",
                event_type="batch.process",
                payload={"batch": 1},
            )

        settings = Settings(
            WEBHOOK_SECRET="test",
            DOWNSTREAM_URL="http://downstream.test/hook",
            MAX_RETRY_ATTEMPTS=3,
        )

        delivery_count = 0
        lock = asyncio.Lock()

        async def mock_post(*args, **kwargs):  # type: ignore[no-untyped-def]
            nonlocal delivery_count
            async with lock:
                delivery_count += 1
            await asyncio.sleep(0.05)
            return httpx.Response(200, request=httpx.Request("POST", settings.downstream_url))

        dispatchers = [OutboxDispatcher(session_factory, settings) for _ in range(4)]

        with patch.object(httpx.AsyncClient, "post", side_effect=mock_post):
            results = await asyncio.gather(
                *[dispatcher.dispatch_once() for dispatcher in dispatchers]
            )

        assert sum(results) >= 1
        assert delivery_count == 1

        async with session_factory() as session:
            delivered_count = await session.scalar(
                select(func.count())
                .select_from(OutboxMessage)
                .where(
                    OutboxMessage.event_id == "evt_concurrent_dispatch",
                    OutboxMessage.status == OutboxStatus.DELIVERED.value,
                )
            )
            assert delivered_count == 1

    @pytest.mark.asyncio
    async def test_admin_lists_outbox_status(self, client) -> None:
        body = b'{"admin":"check"}'
        from tests.conftest import make_signed_headers

        headers = make_signed_headers(body=body, event_id="evt_admin_list")
        ingest = await client.post("/webhooks/ingest", content=body, headers=headers)
        assert ingest.status_code == 200

        listing = await client.get("/admin/outbox")
        assert listing.status_code == 200
        data = listing.json()
        assert data["total"] >= 1
        assert any(item["event_id"] == "evt_admin_list" for item in data["items"])

        stats = await client.get("/admin/outbox/stats")
        assert stats.status_code == 200
        assert stats.json()["pending"] >= 1
