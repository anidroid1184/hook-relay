"""HMAC-SHA256 webhook signature verification."""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from dataclasses import dataclass
from enum import StrEnum

SIGNATURE_HEADER = "X-Webhook-Signature"
EVENT_ID_HEADER = "X-Event-Id"
EVENT_TYPE_HEADER = "X-Event-Type"

_SIGNATURE_PATTERN = re.compile(r"^t=(?P<timestamp>\d+),v1=(?P<signature>[a-f0-9]{64})$")


class SignatureErrorCode(StrEnum):
    """Machine-readable signature validation failure codes."""

    MISSING_HEADER = "missing_header"
    MALFORMED_HEADER = "malformed_header"
    TIMESTAMP_SKEW = "timestamp_skew"
    INVALID_SIGNATURE = "invalid_signature"


@dataclass(frozen=True, slots=True)
class SignatureVerificationResult:
    """Outcome of HMAC signature verification."""

    valid: bool
    timestamp: int | None = None
    error_code: SignatureErrorCode | None = None
    error_message: str | None = None


def compute_signature(secret: str, timestamp: int, body: bytes) -> str:
    """Compute HMAC-SHA256 signature for a webhook payload."""
    signed_payload = f"{timestamp}.".encode() + body
    digest = hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()
    return digest


def build_signature_header(secret: str, timestamp: int, body: bytes) -> str:
    """Build the `X-Webhook-Signature` header value for outbound testing."""
    signature = compute_signature(secret, timestamp, body)
    return f"t={timestamp},v1={signature}"


def verify_signature(
    *,
    secret: str,
    header_value: str | None,
    body: bytes,
    tolerance_seconds: int,
    now: int | None = None,
) -> SignatureVerificationResult:
    """Verify webhook HMAC signature and timestamp freshness."""
    if header_value is None or header_value.strip() == "":
        return SignatureVerificationResult(
            valid=False,
            error_code=SignatureErrorCode.MISSING_HEADER,
            error_message="Missing X-Webhook-Signature header",
        )

    match = _SIGNATURE_PATTERN.match(header_value.strip())
    if match is None:
        return SignatureVerificationResult(
            valid=False,
            error_code=SignatureErrorCode.MALFORMED_HEADER,
            error_message="Malformed signature header format",
        )

    timestamp = int(match.group("timestamp"))
    provided_signature = match.group("signature")

    current_time = now if now is not None else int(time.time())
    if abs(current_time - timestamp) > tolerance_seconds:
        return SignatureVerificationResult(
            valid=False,
            timestamp=timestamp,
            error_code=SignatureErrorCode.TIMESTAMP_SKEW,
            error_message="Timestamp outside allowed skew window",
        )

    expected_signature = compute_signature(secret, timestamp, body)
    if not hmac.compare_digest(expected_signature, provided_signature):
        return SignatureVerificationResult(
            valid=False,
            timestamp=timestamp,
            error_code=SignatureErrorCode.INVALID_SIGNATURE,
            error_message="Signature mismatch",
        )

    return SignatureVerificationResult(valid=True, timestamp=timestamp)
