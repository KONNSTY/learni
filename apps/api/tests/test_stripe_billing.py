import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient

from learni_api.app import create_app
from learni_api.billing import accepts_revenuecat_event, accepts_stripe_environment
from learni_api.config import Settings
from learni_api.store import MemoryStore
from learni_api.stripe_billing import subscription_status, verify_stripe_signature


def _signature(payload: bytes, secret: str, timestamp: int) -> str:
    digest = hmac.new(secret.encode(), str(timestamp).encode() + b"." + payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def test_signature_accepts_valid_event_and_rejects_tampering():
    secret, timestamp = "whsec_test", 1_800_000_000
    payload = json.dumps({"id": "evt_1", "type": "customer.subscription.created"}).encode()
    assert verify_stripe_signature(payload, _signature(payload, secret, timestamp), secret, now=timestamp)["id"] == "evt_1"
    assert verify_stripe_signature(payload + b" ", _signature(payload, secret, timestamp), secret, now=timestamp) is None


def test_signature_rejects_stale_and_invalid_json():
    secret, timestamp = "whsec_test", 1_800_000_000
    payload = b"not-json"
    assert verify_stripe_signature(payload, _signature(payload, secret, timestamp), secret, now=timestamp + 301) is None
    assert verify_stripe_signature(payload, _signature(payload, secret, timestamp), secret, now=timestamp) is None


def test_subscription_status_limits_paid_access_to_valid_subscription_states():
    assert subscription_status({"status": "trialing"}) == ("pro", "trialing", True)
    assert subscription_status({"status": "active"}) == ("pro", "active", False)
    assert subscription_status({"status": "past_due"}) == ("pro", "grace", False)
    assert subscription_status({"status": "unpaid"}) == ("free", "expired", False)
    assert subscription_status({"status": "paused"}) == ("free", "expired", False)
    assert subscription_status({"status": "canceled", "cancel_at_period_end": True}) == ("free", "expired", False)
    assert subscription_status({"status": "canceled"}) == ("free", "expired", False)


def test_billing_eligibility_requires_a_matching_catalog_and_environment():
    settings = Settings(
        app_env="prod", stripe_price_ids=frozenset({"price_learni"}), revenuecat_app_ids=frozenset({"app_learni"}),
        revenuecat_product_ids=frozenset({"learni_pro_monthly"}), revenuecat_entitlement_ids=frozenset({"pro"}),
    )
    stripe = {"created": 10, "livemode": True, "data": {"object": {"items": {"data": [{"price": {"id": "price_learni"}}]}}}}
    assert accepts_stripe_environment(stripe, settings)
    assert not accepts_stripe_environment({**stripe, "livemode": False}, settings)
    assert not accepts_stripe_environment({**stripe, "created": None}, settings)
    revenuecat = {
        "event_timestamp_ms": 10000, "environment": "PRODUCTION", "app_id": "app_learni",
        "product_id": "learni_pro_monthly", "entitlement_ids": ["pro"],
    }
    assert accepts_revenuecat_event(revenuecat, settings)
    assert not accepts_revenuecat_event({**revenuecat, "environment": "SANDBOX"}, settings)
    assert not accepts_revenuecat_event({**revenuecat, "app_id": "app_other"}, settings)
    assert not accepts_revenuecat_event({**revenuecat, "entitlement_ids": ["other"]}, settings)


def test_stripe_webhook_updates_membership_and_ignores_duplicate(tmp_path):
    secret, timestamp, user_id = "whsec_test", int(time.time()), "ba4cfd0e-0c4d-4f27-88f3-940b398180cc"
    settings = Settings(app_env="dev", stripe_webhook_secret=secret, local_auth_db=tmp_path / "users.json")
    client = TestClient(create_app(settings, MemoryStore()))
    payload = json.dumps({
        "id": "evt_learni_1", "type": "customer.subscription.created", "data": {"object": {
            "id": "sub_123", "customer": "cus_123", "status": "active", "current_period_end": timestamp + 86400,
            "metadata": {"learni_user_id": user_id}, "items": {"data": [{"price": {"id": "price_pro"}, "current_period_end": timestamp + 43200}]},
        }},
    }, separators=(",", ":")).encode()
    headers = {"stripe-signature": _signature(payload, secret, timestamp)}
    first = client.post("/v1/webhooks/stripe", content=payload, headers=headers)
    duplicate = client.post("/v1/webhooks/stripe", content=payload, headers=headers)
    assert first.status_code == 200
    assert duplicate.json() == {"ok": True, "duplicate": True}
    row = client.app.state.store.get("memberships", user_id=user_id)
    assert row["tier"] == "pro" and row["stripe_customer_id"] == "cus_123"
    from datetime import datetime
    assert datetime.fromisoformat(row["expires_at"]).timestamp() == timestamp + 43200
