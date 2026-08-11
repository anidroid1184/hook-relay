"""Pydantic schemas for API request and response bodies."""

from datetime import datetime

from pydantic import BaseModel, Field


class WebhookAcceptedResponse(BaseModel):
    """Response when a webhook is accepted for processing."""

    event_id: str
    status: str = "accepted"
    duplicate: bool = False


class WebhookErrorResponse(BaseModel):
    """Structured error response for webhook validation failures."""

    detail: str
    error_code: str


class OutboxMessageResponse(BaseModel):
    """Serialized outbox message for admin endpoints."""

    id: int
    event_id: str
    status: str
    attempts: int
    last_error: str | None
    created_at: datetime
    updated_at: datetime
    delivered_at: datetime | None


class OutboxListResponse(BaseModel):
    """Paginated outbox listing."""

    items: list[OutboxMessageResponse]
    total: int
    limit: int
    offset: int


class HealthResponse(BaseModel):
    """Health check payload."""

    status: str = "ok"
    app: str
    version: str


class OutboxStatsResponse(BaseModel):
    """Aggregate outbox statistics."""

    pending: int = Field(ge=0)
    processing: int = Field(ge=0)
    delivered: int = Field(ge=0)
    failed: int = Field(ge=0)
    total: int = Field(ge=0)
