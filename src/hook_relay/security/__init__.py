"""HMAC-SHA256 webhook signature verification."""

from hook_relay.security.hmac import (
    EVENT_ID_HEADER,
    EVENT_TYPE_HEADER,
    SIGNATURE_HEADER,
    SignatureErrorCode,
    SignatureVerificationResult,
    build_signature_header,
    compute_signature,
    verify_signature,
)

__all__ = [
    "EVENT_ID_HEADER",
    "EVENT_TYPE_HEADER",
    "SIGNATURE_HEADER",
    "SignatureErrorCode",
    "SignatureVerificationResult",
    "build_signature_header",
    "compute_signature",
    "verify_signature",
]
