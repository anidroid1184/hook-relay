"""Background outbox dispatcher worker."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hook_relay.config import Settings
from hook_relay.database import OutboxMessage
from hook_relay.services.outbox import (
    claim_pending_messages,
    deliver_message,
    recover_stale_processing,
)

logger = logging.getLogger(__name__)


class OutboxDispatcher:
    """Polls the outbox table and delivers messages to downstream consumers."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        """Start the background dispatch loop."""
        if self._task is not None:
            return
        self._stop_event.clear()
        self._client = httpx.AsyncClient()
        self._task = asyncio.create_task(self._run_loop(), name="outbox-dispatcher")
        logger.info("Outbox dispatcher started")

    async def stop(self) -> None:
        """Stop the background dispatch loop gracefully."""
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        logger.info("Outbox dispatcher stopped")

    async def dispatch_once(self) -> int:
        """Process one batch of pending outbox messages (useful for tests)."""
        if self._client is None:
            self._client = httpx.AsyncClient()

        processed = 0
        async with self._session_factory() as session:
            await recover_stale_processing(session)

        async with self._session_factory() as session:
            messages = await claim_pending_messages(session)

        for message in messages:
            async with self._session_factory() as session:
                fresh = await session.get(OutboxMessage, message.id)
                if fresh is None:
                    continue
                await deliver_message(
                    session,
                    fresh,
                    settings=self._settings,
                    client=self._client,
                )
                processed += 1

        return processed

    async def _run_loop(self) -> None:
        """Continuously poll and dispatch outbox messages."""
        assert self._client is not None
        while not self._stop_event.is_set():
            try:
                await self.dispatch_once()
            except Exception:
                logger.exception("Outbox dispatch cycle failed")
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self._settings.dispatch_interval_seconds,
                )
            except TimeoutError:
                continue
