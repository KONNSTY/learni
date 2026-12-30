"""Stripe webhook signature verification and subscription event mapping."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from typing import Any


def verify_stripe_signature(payload: bytes, signature_header: str, secret: str, *, now: int | None = None, tolerance: int = 300) -> dict[str, Any] | None:
    """Validate Stripe's timestamped HMAC-SHA256 signature before parsing an event."""
    if not signature_header.isascii() or len(signature_header) > 8192:
        return None
    fields: dict[str, list[str]] = {}
    for part in signature_header.split(","):
        key, sep, value = part.partition("=")
        if sep:
            fields.setdefault(key, []).append(value)
    try:
        timestamps = fields["t"]
        if len(timestamps) != 1 or not re.fullmatch(r"[0-9]{1,16}", timestamps[0]):
            return None
        timestamp = int(timestamps[0])
    except (KeyError, ValueError, IndexError):
        return None
    current = int(time.time()) if now is None else now
    if abs(current - timestamp) > tolerance:
        return None
    signed = str(timestamp).encode() + b"." + payload
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    if not any(re.fullmatch(r"[0-9a-f]{64}", item) and hmac.compare_digest(expected, item)
               for item in fields.get("v1", [])):
        return None
    try:
        event = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return event if isinstance(event, dict) else None


def subscription_status(subscription: dict[str, Any]) -> tuple[str, str, bool]:
    """Return Learni tier, status and trial flag for one Stripe subscription."""
    status = subscription.get("status")
    if status == "trialing":
        return "pro", "trialing", True
    if status == "active":
        return "pro", "active", False
    # Keep access during the configured grace window only for a transient
    # collection failure. Unpaid and paused subscriptions must not retain Pro.
    if status == "past_due":
        return "pro", "grace", False
    return "free", "expired", False
