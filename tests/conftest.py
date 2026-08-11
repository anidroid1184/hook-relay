"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator, Generator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Ensure test settings before importing app modules
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_hook_relay.db")
os.environ.setdefault("WEBHOOK_SECRET", "test_secret_whsec")
os.environ.setdefault("TIMESTAMP_TOLERANCE_SECONDS", "300")
os.environ.setdefault("DOWNSTREAM_URL", "http://testserver/downstream")
os.environ.setdefault("DISPATCH_INTERVAL_SECONDS", "60")
os.environ.setdefault("DEBUG", "false")

from hook_relay.config import get_settings  # noqa: E402
from hook_relay.database import Base  # noqa: E402
from hook_relay.main import create_app  # noqa: E402

TEST_SECRET = "test_secret_whsec"


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None, None, None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def db_engine(tmp_path: Any) -> AsyncGenerator[Any, None]:
    db_file = tmp_path / "hook_relay_test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine: Any) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest.fixture
async def app(db_engine: Any, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[Any, None]:
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    monkeypatch.setattr("hook_relay.database.engine", db_engine)
    monkeypatch.setattr("hook_relay.database.async_session_factory", session_factory)
    monkeypatch.setattr("hook_relay.main.async_session_factory", session_factory)

    async def noop_dispatcher_start(self: object) -> None:
        return None

    async def noop_dispatcher_stop(self: object) -> None:
        return None

    monkeypatch.setattr(
        "hook_relay.dispatcher.worker.OutboxDispatcher.start",
        noop_dispatcher_start,
    )
    monkeypatch.setattr(
        "hook_relay.dispatcher.worker.OutboxDispatcher.stop",
        noop_dispatcher_stop,
    )

    application = create_app()
    yield application


@pytest.fixture
async def client(app: Any) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


def make_signed_headers(
    *,
    body: bytes,
    event_id: str,
    event_type: str = "payment.completed",
    secret: str = TEST_SECRET,
    timestamp: int | None = None,
    signature_override: str | None = None,
) -> dict[str, str]:
    """Build webhook headers with valid or overridden HMAC signature."""
    import time

    from hook_relay.security import build_signature_header

    ts = timestamp if timestamp is not None else int(time.time())
    signature = signature_override or build_signature_header(secret, ts, body)
    return {
        "X-Webhook-Signature": signature,
        "X-Event-Id": event_id,
        "X-Event-Type": event_type,
        "Content-Type": "application/json",
    }
