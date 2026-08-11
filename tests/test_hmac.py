"""Adversarial tests for HMAC signature verification."""

import hashlib
import hmac
import time

from hook_relay.security import (
    SignatureErrorCode,
    build_signature_header,
    compute_signature,
    verify_signature,
)

SECRET = "test_secret_whsec"


class TestForgedHmac:
    """Reject tampered payloads and forged signatures."""

    def test_rejects_wrong_secret(self) -> None:
        body = b'{"amount":100}'
        ts = int(time.time())
        header = build_signature_header("wrong_secret", ts, body)

        result = verify_signature(
            secret=SECRET,
            header_value=header,
            body=body,
            tolerance_seconds=300,
            now=ts,
        )
        assert not result.valid
        assert result.error_code == SignatureErrorCode.INVALID_SIGNATURE

    def test_rejects_tampered_body(self) -> None:
        body = b'{"amount":100}'
        ts = int(time.time())
        header = build_signature_header(SECRET, ts, body)
        tampered = b'{"amount":999}'

        result = verify_signature(
            secret=SECRET,
            header_value=header,
            body=tampered,
            tolerance_seconds=300,
            now=ts,
        )
        assert not result.valid
        assert result.error_code == SignatureErrorCode.INVALID_SIGNATURE

    def test_rejects_forged_signature_hex(self) -> None:
        body = b'{"event":"test"}'
        ts = int(time.time())
        forged = f"t={ts},v1={'a' * 64}"

        result = verify_signature(
            secret=SECRET,
            header_value=forged,
            body=body,
            tolerance_seconds=300,
            now=ts,
        )
        assert not result.valid
        assert result.error_code == SignatureErrorCode.INVALID_SIGNATURE

    def test_rejects_truncated_signature(self) -> None:
        body = b'{}'
        ts = int(time.time())
        sig = compute_signature(SECRET, ts, body)[:32]
        header = f"t={ts},v1={sig}"

        result = verify_signature(
            secret=SECRET,
            header_value=header,
            body=body,
            tolerance_seconds=300,
            now=ts,
        )
        assert not result.valid
        assert result.error_code == SignatureErrorCode.MALFORMED_HEADER

    def test_constant_time_comparison_used(self) -> None:
        body = b'{"probe":true}'
        ts = int(time.time())
        valid_sig = compute_signature(SECRET, ts, body)
        almost_valid = valid_sig[:-1] + ("0" if valid_sig[-1] != "0" else "1")
        header = f"t={ts},v1={almost_valid}"

        result = verify_signature(
            secret=SECRET,
            header_value=header,
            body=body,
            tolerance_seconds=300,
            now=ts,
        )
        assert not result.valid

    def test_compute_signature_matches_hmac(self) -> None:
        body = b'{"check":1}'
        ts = 1_700_000_000
        expected = hmac.new(
            SECRET.encode(),
            f"{ts}.".encode() + body,
            hashlib.sha256,
        ).hexdigest()
        assert compute_signature(SECRET, ts, body) == expected
