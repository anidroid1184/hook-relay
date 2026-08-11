"""FastAPI application factory and entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from hook_relay import __version__
from hook_relay.api import admin_router, webhooks_router
from hook_relay.config import get_settings
from hook_relay.database import async_session_factory, init_db
from hook_relay.dispatcher import OutboxDispatcher

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize resources on startup and clean up on shutdown."""
    settings = get_settings()
    await init_db()

    dispatcher = OutboxDispatcher(async_session_factory, settings)
    await dispatcher.start()
    app.state.dispatcher = dispatcher

    logger.info("Application started", extra={"app": settings.app_name})
    yield
    await dispatcher.stop()
    logger.info("Application stopped")


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Event-driven webhook relay with HMAC, idempotency, and outbox",
        lifespan=lifespan,
    )
    app.include_router(webhooks_router)
    app.include_router(admin_router)
    return app


app = create_app()


def run() -> None:
    """CLI entrypoint for uvicorn."""
    settings = get_settings()
    logging.basicConfig(level=logging.DEBUG if settings.debug else logging.INFO)
    uvicorn.run(
        "hook_relay.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )


if __name__ == "__main__":
    run()
