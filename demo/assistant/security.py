"""Short-lived, body-bound delegation between the product gateway and assistant."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any


class DelegationError(ValueError):
    pass


def sign(
    secret: str,
    payload: bytes,
    *,
    audience: str = "assistant",
    now: float | None = None,
) -> str:
    if len(secret) < 32:
        raise DelegationError(
            "Assistant signing key must contain at least 32 characters"
        )
    envelope = json.dumps(
        {
            "aud": audience,
            "exp": int(now if now is not None else time.time()) + 60,
            "body": hashlib.sha256(payload).hexdigest(),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    encoded = base64.urlsafe_b64encode(envelope).decode().rstrip("=")
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return encoded + "." + signature


def verify(
    secret: str,
    token: str,
    payload: bytes,
    *,
    audience: str = "assistant",
    now: float | None = None,
) -> None:
    try:
        encoded, signature = token.rsplit(".", 1)
        expected = hmac.new(
            secret.encode(), encoded.encode(), hashlib.sha256
        ).hexdigest()
        if len(secret) < 32 or not hmac.compare_digest(signature, expected):
            raise DelegationError("Invalid assistant delegation")
        claims: dict[str, Any] = json.loads(
            base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        )
        instant = now if now is not None else time.time()
        if (
            claims.get("aud") != audience
            or not instant < claims["exp"] <= instant + 65
            or claims.get("body") != hashlib.sha256(payload).hexdigest()
        ):
            raise DelegationError("Expired or mismatched assistant delegation")
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise DelegationError("Invalid assistant delegation") from exc
