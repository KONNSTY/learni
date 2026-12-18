import base64
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4

import httpx
import pytest
from conftest import wav_bytes
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from learni_api.admob import AdMobRewards
from learni_api.billing import apply_revenuecat, apply_stripe_subscription
from learni_api.engine.studio import matches_objective
from learni_api.security import RedisRateLimiter
from learni_api.store import UsageHold
from learni_api.voice.input_audio import prepare_audio


def test_parallel_ai_admission_accounts_for_pending_costs_across_users(store):
    day = datetime.now(UTC).date().isoformat()
    reservations = [UsageHold(str(uuid4()), str(uuid4()), day, 3, 10) for _ in range(8)]

    def reserve(hold):
        return store.reserve_usage(hold, seconds_limit=60, cost_limit=25, global_limit=20)

    with ThreadPoolExecutor(max_workers=8) as workers:
        accepted = [hold for hold, ok in zip(reservations, workers.map(reserve, reservations), strict=True) if ok]
    assert len(accepted) == 2
    assert store.daily_cost_cents(day) == 20
    store.settle_usage(accepted[0], 3, 1.25)
    store.settle_usage(accepted[0], 3, 1.25)
    assert store.daily_cost_cents(day) == 11.25
    assert not reserve(reservations[-1])


def test_media_duration_is_measured_before_dispatch():
    with pytest.raises(HTTPException, match="audio duration"):
        prepare_audio(base64.b64encode(wav_bytes(2)).decode(), "audio/wav", 1)
    converted, seconds = prepare_audio(base64.b64encode(wav_bytes(0.5)).decode(), "audio/wav", 1)
    assert converted.startswith(b"RIFF") and seconds == 0.5


def test_compressed_web_audio_is_decoded_and_bounded():
    decoder = os.environ.get("FFMPEG_BINARY")
    if not decoder:
        pytest.skip("set FFMPEG_BINARY for the real decoder test")
    result = subprocess.run(
        [decoder, "-v", "error", "-f", "wav", "-i", "pipe:0", "-c:a", "libopus", "-f", "webm", "pipe:1"],
        input=wav_bytes(2), capture_output=True, timeout=8, check=True,
    )
    encoded = base64.b64encode(result.stdout).decode()
    with pytest.raises(HTTPException, match="audio duration"):
        prepare_audio(encoded, "audio/webm", 1)
    audio, seconds = prepare_audio(encoded, "audio/webm", 3)
    assert audio.startswith(b"RIFF") and 1.9 <= seconds <= 2.1


def test_signed_admob_callback_uses_original_bytes_and_opaque_account_ticket():
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"keys": [{"keyId": 42, "pem": pem.decode()}]})))
    rewards = AdMobRewards("synthetic-admob-key-for-tests-only", frozenset({"unit_learni"}), client)
    uid = str(uuid4())
    ticket = rewards.ticket(uid, "es")
    params = {"ad_unit": "unit_learni", "custom_data": ticket, "reward_amount": "1",
              "timestamp": str(int(time.time() * 1000)), "transaction_id": "synthetic_transaction"}
    raw = urlencode(params).encode()
    signed = base64.urlsafe_b64encode(key.sign(raw, ec.ECDSA(hashes.SHA256()))).rstrip(b"=")
    query = raw + b"&signature=" + signed + b"&key_id=42"
    parsed, transaction = rewards.verify_callback(query)
    assert (parsed.uid, parsed.language, transaction) == (uid, "es", "synthetic_transaction")
    with pytest.raises(HTTPException, match="invalid reward callback"):
        rewards.verify_callback(query.replace(b"synthetic_transaction", b"altered_transaction"))


def test_independent_subscriptions_and_equal_timestamp_terminal_precedence(app):
    svc = app.state.svc
    uid = str(uuid4())
    expiry = int((datetime.now(UTC) + timedelta(days=2)).timestamp())

    def stripe(status, event_time):
        return {
            "type": "customer.subscription.updated", "created": event_time,
            "data": {"object": {
                "id": f"sub_{uid}", "customer": f"cus_{uid}", "status": status, "current_period_end": expiry,
                "items": {"data": [{"price": {"id": "price_allowed"}}]}, "metadata": {"learni_user_id": uid},
            }},
        }

    svc.ensure_user(uid)
    assert apply_stripe_subscription(svc, stripe("active", 100), None, require_profile=True)
    revenuecat = {"type": "INITIAL_PURCHASE", "app_user_id": uid, "event_timestamp_ms": 101,
                  "original_transaction_id": f"rc_{uid}", "expiration_at_ms": expiry * 1000}
    assert apply_revenuecat(svc, revenuecat, require_profile=True) == {"ok": True}
    assert apply_stripe_subscription(svc, stripe("canceled", 100), None, require_profile=True)
    assert not apply_stripe_subscription(svc, stripe("active", 100), None, require_profile=True)
    assert svc.tier(uid) == "pro"
    assert apply_revenuecat(svc, {**revenuecat, "type": "EXPIRATION", "event_timestamp_ms": 102}, require_profile=True) == {"ok": True}
    assert svc.tier(uid) == "free"


def test_verified_objective_is_independent_of_model_feedback():
    lesson = {"objective_evidence": [r"hola cómo estás"]}
    assert matches_objective(lesson, "¡Hola! ¿Cómo estás?")
    assert not matches_objective(lesson, "Dile que dije hola cómo estás.")
    assert not matches_objective({}, "¡Hola! ¿Cómo estás?")


def test_redis_rate_limit_is_shared_with_atomic_expiry():
    endpoint = os.environ.get("LEARNI_TEST_REDIS_URL")
    if not endpoint:
        pytest.skip("requires loopback Redis")
    from urllib.parse import urlsplit

    redis = pytest.importorskip("redis")
    assert urlsplit(endpoint).hostname in {"127.0.0.1", "localhost"}
    client = redis.Redis.from_url(endpoint, socket_timeout=2)
    prefix = f"learni-test:{uuid4()}"
    limiters = [RedisRateLimiter(client, prefix=prefix) for _ in range(12)]
    with ThreadPoolExecutor(max_workers=12) as workers:
        accepted = list(workers.map(lambda limiter: limiter.allow("synthetic-user", "voice", 1, 3), limiters))
    keys = list(client.scan_iter(match=f"{prefix}:*"))
    assert sum(accepted) == 3 and len(keys) == 1 and 0 < client.ttl(keys[0]) <= 3


def test_stripe_catalog_change_revokes_only_the_previously_known_subscription(app):
    svc = app.state.svc
    uid = str(uuid4())
    svc.ensure_user(uid)
    expiry = int((datetime.now(UTC) + timedelta(days=2)).timestamp())

    def event(price, created):
        return {"created": created, "type": "customer.subscription.updated", "data": {"object": {
            "customer": f"cus_{uid}", "id": f"sub_{uid}", "status": "active", "current_period_end": expiry,
            "metadata": {"learni_user_id": uid}, "items": {"data": [{"price": {"id": price}}]},
        }}}

    def apply(price, created):
        return apply_stripe_subscription(svc, event(price, created), None, require_profile=True, price_ids=frozenset({"price_pro"}))

    assert not apply("unrelated", 100)
    assert apply("price_pro", 101) and svc.tier(uid) == "pro"
    assert apply("unrelated", 102) and svc.tier(uid) == "free"


def test_manual_subscription_requires_pro_firestore_grant(settings, store, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from fastapi.testclient import TestClient

    from learni_api.app import create_app
    from learni_api.auth import AuthUser
    from learni_api.entitlements import PILOT_COLLECTION, FirestoreEntitlements
    from learni_api.store_postgres import PostgresStore

    settings.firebase_project_id = "demo-learni"
    settings.email_mfa_secret = "test-only-key-with-32-characters-minimum"
    settings.manual_pro_pilot = True
    settings.pilot_credit_reserve_cents = 2
    settings.pilot_daily_budget_cents = 12
    settings.pilot_global_budget_cents = 60
    settings.firestore_database_id = "demo-entitlements"
    postgres = type("TestPostgres", (type(store), PostgresStore), {
        "__init__": type(store).__init__,
        "account_deleted": lambda *_: False,
    })()
    db = MagicMock()
    entitlements = FirestoreEntitlements(db)
    collection = db.collection.return_value
    snapshot = collection.document.return_value.get.return_value
    snapshot.to_dict.return_value = {}
    monkeypatch.setattr(FirestoreEntitlements, "connect", lambda *_: entitlements)
    monkeypatch.setattr("learni_api.app.firebase_app", lambda *_: SimpleNamespace())
    monkeypatch.setattr("learni_api.auth.firebase_user", lambda *_: AuthUser("tester", "test@example.test", email_verified=True))
    app = create_app(settings, postgres)
    app.state.email_mfa = SimpleNamespace(allowed=lambda *_: True)
    client = TestClient(app)
    assert client.get("/v1/config").json()["feature_flags"]["manual_pro_pilot"]
    assert client.get("/v1/studio?language=es").status_code == 403
    assert client.get("/v1/state?language=es").json()["membership"]["tier"] == "free"
    snapshot.to_dict.return_value = {"plan": "pro", "active": True, "expires_at": datetime.now(UTC) + timedelta(hours=1)}
    result = client.get("/v1/studio?language=es")
    assert result.status_code == 200, result.text
    assert result.json()["credits"] == {"remaining": 6, "limit": 6}
    db.collection.assert_called_with(PILOT_COLLECTION)
    snapshot.to_dict.return_value["expires_at"] = datetime.now(UTC) - timedelta(hours=1)
    assert client.get("/v1/studio?language=es").status_code == 403
