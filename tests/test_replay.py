"""Adversarial tests for replay attacks and clock skew."""

import time

import pytest
from httpx import AsyncClient

from hook_relay.security import SignatureErrorCode, verify_signature
from tests.conftest import TEST_SECRET, make_signed_headers


class TestReplayAndClockSkew:
    """Reject stale timestamps and replayed webhooks."""

    def test_rejects_missing_signature_header(self) -> None:
        result = verify_signature(
            secret=TEST_SECRET,
            header_value=None,
            body=b"{}",
            tolerance_seconds=300,
        )
        assert not result.valid
        assert result.error_code == SignatureErrorCode.MISSING_HEADER

    def test_rejects_expired_timestamp_replay(self) -> None:
        body = b'{"replay":true}'
        stale_ts = int(time.time()) - 600
        from hook_relay.security import build_signature_header

        header = build_signature_header(TEST_SECRET, stale_ts, body)
        result = verify_signature(
            secret=TEST_SECRET,
            header_value=header,
            body=body,
            tolerance_seconds=300,
        )
        assert not result.valid
        assert result.error_code == SignatureErrorCode.TIMESTAMP_SKEW

    def test_rejects_future_timestamp_beyond_skew(self) -> None:
        body = b'{"future":true}'
        future_ts = int(time.time()) + 600
        from hook_relay.security import build_signature_header

        header = build_signature_header(TEST_SECRET, future_ts, body)
        result = verify_signature(
            secret=TEST_SECRET,
            header_value=header,
            body=body,
            tolerance_seconds=300,
        )
        assert not result.valid
        assert result.error_code == SignatureErrorCode.TIMESTAMP_SKEW

    def test_accepts_timestamp_within_skew_window(self) -> None:
        body = b'{"fresh":true}'
        now = int(time.time())
        edge_ts = now - 299
        from hook_relay.security import build_signature_header

        header = build_signature_header(TEST_SECRET, edge_ts, body)
        result = verify_signature(
            secret=TEST_SECRET,
            header_value=header,
            body=body,
            tolerance_seconds=300,
            now=now,
        )
        assert result.valid

    @pytest.mark.asyncio
    async def test_api_rejects_replayed_webhook(self, client: AsyncClient) -> None:
        body = b'{"order_id":"ord_replay"}'
        stale_ts = int(time.time()) - 900
        headers = make_signed_headers(
            body=body,
            event_id="evt_replay_001",
            timestamp=stale_ts,
        )

        response = await client.post("/webhooks/ingest", content=body, headers=headers)
        assert response.status_code == 401
        detail = response.json()["detail"].lower()
        assert "skew" in detail or "timestamp" in detail

    @pytest.mark.asyncio
    async def test_api_rejects_missing_signature(self, client: AsyncClient) -> None:
        body = b'{"order_id":"ord_nosig"}'
        response = await client.post(
            "/webhooks/ingest",
            content=body,
            headers={
                "X-Event-Id": "evt_nosig_001",
                "X-Event-Type": "order.created",
                "Content-Type": "application/json",
            },
        )
        assert response.status_code == 401
