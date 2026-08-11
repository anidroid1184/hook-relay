"""Tests for transactional outbox pattern and crash recovery."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from hook_relay.config import Settings
from hook_relay.database import OutboxMessage, OutboxStatus, WebhookEvent
from hook_relay.dispatcher import OutboxDispatcher
from hook_relay.services.outbox import (
    claim_pending_messages,
    deliver_message,
    recover_stale_processing,
)
from hook_relay.services.webhook import ingest_webhook_event


class TestTransactionalOutbox:
    """Verify atomic event + outbox persistence and dispatch."""

    @pytest.mark.asyncio
    async def test_ingest_creates_event_and_outbox_atomically(self, db_session) -> None:
        result = await ingest_webhook_event(
            db_session,
            event_id="evt_outbox_001",
            event_type="payment.completed",
            payload={"amount": 42},
        )

        assert not result.duplicate
        assert result.outbox_id > 0

        event = await db_session.scalar(
            select(WebhookEvent).where(WebhookEvent.event_id == "evt_outbox_001")
        )
        outbox = await db_session.scalar(
            select(OutboxMessage).where(OutboxMessage.event_id == "evt_outbox_001")
        )

        assert event is not None
        assert outbox is not None
        assert outbox.status == OutboxStatus.PENDING.value

    @pytest.mark.asyncio
    async def test_deliver_marks_message_delivered(self, db_session) -> None:
        await ingest_webhook_event(
            db_session,
            event_id="evt_deliver_001",
            event_type="order.shipped",
            payload={"tracking": "TRK123"},
        )
        message = await db_session.scalar(
            select(OutboxMessage).where(OutboxMessage.event_id == "evt_deliver_001")
        )
        assert message is not None

        settings = Settings(
            WEBHOOK_SECRET="test",
            DOWNSTREAM_URL="http://downstream.test/hook",
            MAX_RETRY_ATTEMPTS=3,
        )

        mock_response = httpx.Response(200, request=httpx.Request("POST", settings.downstream_url))
        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(return_value=mock_response)

        await deliver_message(db_session, message, settings=settings, client=mock_client)

        refreshed = await db_session.get(OutboxMessage, message.id)
        assert refreshed is not None
        assert refreshed.status == OutboxStatus.DELIVERED.value
        assert refreshed.delivered_at is not None

    @pytest.mark.asyncio
    async def test_deliver_retries_on_failure_then_marks_failed(self, db_session) -> None:
        await ingest_webhook_event(
            db_session,
            event_id="evt_fail_001",
            event_type="notify.failed",
            payload={"reason": "timeout"},
        )
        message = await db_session.scalar(
            select(OutboxMessage).where(OutboxMessage.event_id == "evt_fail_001")
        )
        assert message is not None

        settings = Settings(
            WEBHOOK_SECRET="test",
            DOWNSTREAM_URL="http://downstream.test/hook",
            MAX_RETRY_ATTEMPTS=2,
            RETRY_BASE_DELAY_SECONDS=0.01,
        )

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

        for _ in range(2):
            await deliver_message(db_session, message, settings=settings, client=mock_client)
            await db_session.refresh(message)

        assert message.status == OutboxStatus.FAILED.value
        assert message.attempts == 2
        assert message.last_error is not None


class TestOutboxCrashRecovery:
    """Recover messages stuck in processing after a crash mid-dispatch."""

    @pytest.mark.asyncio
    async def test_recover_stale_processing_messages(self, db_session) -> None:
        message = OutboxMessage(
            event_id="evt_crash_001",
            payload=json.dumps({"crash": True}),
            status=OutboxStatus.PROCESSING.value,
            attempts=1,
            created_at=datetime.now(UTC) - timedelta(minutes=5),
            updated_at=datetime.now(UTC) - timedelta(minutes=5),
        )
        db_session.add(message)
        await db_session.commit()

        recovered = await recover_stale_processing(db_session, stale_seconds=60)
        assert recovered == 1

        refreshed = await db_session.get(OutboxMessage, message.id)
        assert refreshed is not None
        assert refreshed.status == OutboxStatus.PENDING.value

    @pytest.mark.asyncio
    async def test_dispatcher_recovers_and_redelivers_after_crash(
        self, db_engine, monkeypatch
    ) -> None:
        session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

        async with session_factory() as session:
            msg = OutboxMessage(
                event_id="evt_redeliver_001",
                payload='{"recovered":true}',
                status=OutboxStatus.PROCESSING.value,
                attempts=1,
                created_at=datetime.now(UTC) - timedelta(minutes=10),
                updated_at=datetime.now(UTC) - timedelta(minutes=10),
            )
            session.add(msg)
            await session.commit()
            msg_id = msg.id

        settings = Settings(
            WEBHOOK_SECRET="test",
            DOWNSTREAM_URL="http://downstream.test/hook",
            MAX_RETRY_ATTEMPTS=3,
            DISPATCH_INTERVAL_SECONDS=1,
        )
        dispatcher = OutboxDispatcher(session_factory, settings)

        mock_response = httpx.Response(200, request=httpx.Request("POST", settings.downstream_url))

        with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=mock_response)):
            processed = await dispatcher.dispatch_once()

        assert processed >= 1

        async with session_factory() as session:
            refreshed = await session.get(OutboxMessage, msg_id)
            assert refreshed is not None
            assert refreshed.status == OutboxStatus.DELIVERED.value

    @pytest.mark.asyncio
    async def test_claim_pending_marks_processing(self, db_session) -> None:
        for idx in range(3):
            db_session.add(
                OutboxMessage(
                    event_id=f"evt_claim_{idx}",
                    payload=f'{{"n":{idx}}}',
                    status=OutboxStatus.PENDING.value,
                )
            )
        await db_session.commit()

        claimed = await claim_pending_messages(db_session, batch_size=2)
        assert len(claimed) == 2
        assert all(msg.status == OutboxStatus.PROCESSING.value for msg in claimed)
