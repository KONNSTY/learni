import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth
from google.api_core.exceptions import ServiceUnavailable

from learni_api.app import create_app
from learni_api.auth import verify_token
from learni_api.db_migrate import migrate
from learni_api.service import DomainError
from learni_api.store import UsageHold
from learni_api.store_postgres import PostgresStore

EMULATOR = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST")
FIRESTORE_EMULATOR = os.environ.get("FIRESTORE_EMULATOR_HOST")
MIGRATION_DSN = os.environ.get("LEARNI_TEST_MIGRATION_DSN")
DB_DSN = os.environ.get("LEARNI_TEST_DATABASE_DSN")
PROJECT = "demo-learni"

pytestmark = pytest.mark.skipif(not all((EMULATOR, MIGRATION_DSN, DB_DSN)), reason="Firebase-Emulator und Test-PostgreSQL erforderlich")


def firebase_account(emulator: httpx.Client) -> tuple[str, dict]:
    email = f"{uuid.uuid4()}@example.test"
    password = "a-local-test-password"
    api = "/identitytoolkit.googleapis.com/v1/accounts:"
    params = {"key": "fake-emulator-key"}
    res = emulator.post(api + "signUp", params=params, json={"email": email, "password": password, "returnSecureToken": True})
    res.raise_for_status()
    account = res.json()
    headers = {"Authorization": f"Bearer {account['idToken']}"}
    return account["localId"], headers


def confirm_email(emulator: httpx.Client, headers: dict) -> dict:
    api = "/identitytoolkit.googleapis.com/v1/accounts:"
    id_token = headers["Authorization"].split()[1]
    params = {"key": "fake-emulator-key"}
    res = emulator.post(api + "sendOobCode", params=params, json={"requestType": "VERIFY_EMAIL", "idToken": id_token})
    res.raise_for_status()
    email = res.json()["email"]
    outbox = emulator.get(f"/emulator/v1/projects/{PROJECT}/oobCodes").json()["oobCodes"]
    codes = [mail["oobCode"] for mail in outbox if mail["email"] == email]
    emulator.post(api + "update", params=params, json={"oobCode": codes[-1]}).raise_for_status()
    updated = emulator.post(api + "signInWithPassword", params=params, json={
        "email": email, "password": "a-local-test-password", "returnSecureToken": True,
    })
    updated.raise_for_status()
    return {"Authorization": "Bearer " + updated.json()["idToken"]}


def test_firebase_login_otp_persistence_audio_and_deletion(settings, monkeypatch, tmp_path):
    assert urlparse("http://" + EMULATOR).hostname in {"localhost", "127.0.0.1", "host.lima.internal"}
    assert urlparse(MIGRATION_DSN).path.rsplit("/", 1)[-1].endswith("_test")
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", EMULATOR)
    if FIRESTORE_EMULATOR:
        assert urlparse("http://" + FIRESTORE_EMULATOR).hostname in {"localhost", "127.0.0.1", "host.lima.internal"}
        monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", FIRESTORE_EMULATOR)
    settings.firebase_project_id = PROJECT
    settings.database_url = DB_DSN
    settings.email_mfa_secret = "local-integration-test-secret-never-for-production"
    settings.private_audio_dir = tmp_path / "private-audio"
    settings.revenuecat_webhook_secret = "synthetic-local-webhook"
    settings.revenuecat_app_ids = frozenset({"app_learni"})
    settings.revenuecat_product_ids = frozenset({"learni_pro"})
    settings.revenuecat_entitlement_ids = frozenset({"pro"})
    migrate(MIGRATION_DSN, DB_DSN)
    sent = []

    async def capture_mail(_settings, event, data):
        assert event == "auth.otp"
        sent.append(data)
        return True

    monkeypatch.setattr("learni_api.app.notify_account", capture_mail)

    def authorize(client, headers):
        started = client.post("/v1/auth/email-mfa/start", headers=headers)
        assert started.status_code == 200, started.text
        challenge = started.json()["challenge_id"]
        code = sent[-1]["code"]
        wrong_code = "000001" if code == "000000" else "000000"
        bad = client.post("/v1/auth/email-mfa/verify", headers=headers, json={"challenge_id": challenge, "code": wrong_code})
        assert bad.status_code == 401
        response = client.post("/v1/auth/email-mfa/verify", headers=headers, json={"challenge_id": challenge, "code": code})
        assert response.status_code == 200, response.text
        assert client.post("/v1/auth/email-mfa/verify", headers=headers, json={"challenge_id": challenge, "code": code}).status_code == 401
        return {**headers, "X-Learni-Session": response.json()["session_proof"]}

    with httpx.Client(base_url="http://" + EMULATOR, timeout=5) as emulator:
        alice_uid, alice_unverified = firebase_account(emulator)
        bob_uid, bob_unverified = firebase_account(emulator)
        with TestClient(create_app(settings)) as client:
            assert client.get("/ready").status_code == 200
            assert client.get("/v1/profile", headers={"Authorization": f"Bearer dev:{uuid.uuid4()}"}).status_code == 401
            assert client.post("/v1/auth/email-mfa/start", headers=alice_unverified).status_code == 403
            alice, bob = (confirm_email(emulator, headers) for headers in (alice_unverified, bob_unverified))
            assert client.get("/v1/profile", headers=alice).json()["detail"] == "email_mfa_required"
            alice_auth = authorize(client, alice)
            bob_auth = authorize(client, bob)
            alice_user = verify_token(alice["Authorization"].split()[1], settings, client.app.state.identity)
            with monkeypatch.context() as synthetic_provider:
                def claims(token, _settings, _identity):
                    user = replace(alice_user, provider="google.com", auth_time=alice_user.auth_time + 1)
                    return replace(user, email="changed@example.test") if token == "changed-email" else user

                synthetic_provider.setattr("learni_api.auth.verify_token", claims)
                assert client.get("/v1/profile", headers={"Authorization": "Bearer federated"}).json()["detail"] == "email_mfa_required"
                old_proof = alice_auth["X-Learni-Session"]
                assert client.get("/v1/profile", headers={"Authorization": "Bearer federated", "X-Learni-Session": old_proof}).status_code == 401
                rejected = client.post("/v1/auth/email-mfa/start", headers={"Authorization": "Bearer changed-email"})
                assert rejected.status_code == 403 and rejected.json()["detail"] == "mfa_email_changed"
            assert client.get("/v1/profile", headers={**bob, "X-Learni-Session": alice_auth["X-Learni-Session"]}).status_code == 401
            assert client.post("/v1/auth/sync", headers=alice_auth, json={"display_name": "Alice"}).json()["profile"]["user_id"] == alice_uid
            assert client.post("/v1/auth/sync", headers=bob_auth, json={"display_name": "Bob"}).json()["profile"]["user_id"] == bob_uid
            note = client.post("/v1/studio/notes", headers=alice_auth, json={"language": "es", "body": "Mehr Begrüßungen üben."})
            assert note.status_code == 201
            alice_notes = client.get("/v1/studio/notes?language=es", headers=alice_auth).json()
            assert alice_notes == [note.json()]
            assert client.get("/v1/studio/notes?language=es", headers=bob_auth).json() == []
            note = client.post("/v1/studio/notes", headers=alice_auth, json={"language": "es", "body": "Practise ordering coffee politely."})
            assert note.status_code == 201, note.text
            note_id = note.json()["note_id"]
            assert client.get("/v1/studio/notes?language=es", headers=bob_auth).json() == []
            assert client.delete(f"/v1/studio/notes/{note_id}?language=es", headers=bob_auth).status_code == 404
            assert client.post("/v1/studio/notes", headers=bob_auth, json={"language": "es", "body": "Bogus", "user_id": alice_uid}).status_code == 422
            assert client.app.state.store.find_studio_notes(alice_uid, "es", "coffee please") == ["Practise ordering coffee politely."]
            assert client.app.state.store.find_studio_notes(bob_uid, "es", "coffee please") == []
            with psycopg.connect(DB_DSN) as runtime:
                assert runtime.execute("select count(*) from public.profiles").fetchone()[0] == 0
                runtime.execute("select set_config('learni.uid', %s, true)", (alice_uid,))
                assert runtime.execute("select user_id from public.profiles").fetchall() == [(alice_uid,)]
                assert runtime.execute("update public.profiles set display_name = 'Wrong' where user_id = %s", (bob_uid,)).rowcount == 0
                with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime.transaction():
                    runtime.execute("insert into public.studio_notes (user_id, language, note_id, body) values (%s, 'es', %s, 'Wrong')",
                                    (bob_uid, uuid.uuid4()))
            lesson = client.post("/v1/lessons/complete", headers=alice_auth, json={"language": "es", "mistakes": 0, "minutes": 2, "xp": 0})
            assert lesson.status_code == 200, lesson.text
            next_exercise = client.post("/v1/exercises/next", headers=alice_auth, json={"language": "es"})
            assert next_exercise.status_code == 200, next_exercise.text
            exercise = next_exercise.json()["exercise"]
            answer = client.post(f"/v1/exercises/{exercise['id']}/answer", headers=alice_auth, json={"language": "es", "answer": "easy"})
            assert answer.status_code == 200, answer.text
            with ThreadPoolExecutor(max_workers=4) as workers:
                rewards = list(workers.map(
                    lambda _: client.post("/v1/ads/rewarded?language=es", headers=alice_auth).status_code,
                    range(4),
                ))
            assert sorted(rewards) == [200, 200, 200, 429]
            day = datetime.now(UTC).date().isoformat()
            assert client.app.state.store.get("usage_daily", user_id=alice_uid, day=day)["rewarded_ads"] == 3
            voice = client.post("/v1/voice/turn", headers=alice_auth, json={"language": "es", "text": "Hola"})
            assert voice.status_code == 200, voice.text
            audio = next(e["payload"]["audio_url"] for e in voice.json()["events"] if e["type"] == "avatar.speak" and e["payload"]["audio_url"])
            audio_path = urlparse(audio).path
            assert client.get(audio_path).status_code == 401
            assert client.get(audio_path, headers=bob_auth).status_code == 404
            assert client.get(audio_path, headers=alice_auth).content.startswith(b"RIFF")
            assert "Alice" not in client.get("/v1/export", headers=bob_auth).text
            purchase = {"event": {
                "id": str(uuid.uuid4()), "type": "INITIAL_PURCHASE", "app_user_id": alice_uid,
                "environment": "SANDBOX", "app_id": "app_learni", "product_id": "learni_pro",
                "entitlement_ids": ["pro"], "event_timestamp_ms": 1000,
                "original_transaction_id": f"subscription-{alice_uid}",
                "expiration_at_ms": int(datetime.now(UTC).timestamp() * 1000) + 86_400_000,
            }}
            webhook_headers = {"Authorization": settings.revenuecat_webhook_secret}
            with ThreadPoolExecutor(max_workers=2) as workers:
                replies = list(workers.map(
                    lambda _: client.post("/v1/webhooks/revenuecat", headers=webhook_headers, json=purchase),
                    range(2),
                ))
            assert all(reply.status_code == 200 for reply in replies)
            assert sum(bool(reply.json().get("duplicate")) for reply in replies) == 1
            assert client.app.state.store.get("memberships", user_id=alice_uid)["tier"] == "pro"
            assert client.get("/v1/state?language=es", headers=alice_auth).json()["membership"]["tier"] == "pro"
            assert [event["name"] for event in client.app.state.store.select("analytics_events", user_id=alice_uid)] == ["purchase"]
            if FIRESTORE_EMULATOR:
                access = client.app.state.entitlements
                ref = access.document(alice_uid)
                paid = ref.get().to_dict()
                assert paid["paid_subscription"] is True
                assert set(paid) == {"pro_access", "paid_subscription", "expires_at", "revision"}
                assert not access.document(bob_uid).get().exists
                assert client.get("/v1/state?language=es", headers=alice_auth).json()["membership"]["tier"] == "pro"
                assert client.get("/v1/state?language=es", headers=bob_auth).json()["membership"]["tier"] == "free"
                doc_url = f"http://{FIRESTORE_EMULATOR}/v1/projects/{PROJECT}/databases/(default)/documents/{ref.path}"
                for headers in ({}, alice, bob):
                    assert httpx.get(doc_url, headers=headers, timeout=5).status_code == 403
                assert httpx.patch(doc_url, headers=bob, json={"fields": {"pro_access": {"booleanValue": True}}}, timeout=5).status_code == 403
                expiry = {"event": {**purchase["event"], "id": str(uuid.uuid4()), "type": "EXPIRATION", "event_timestamp_ms": 2000}}
                assert client.post("/v1/webhooks/revenuecat", headers=webhook_headers, json=expiry).status_code == 200
                assert ref.get().get("paid_subscription") is False
                assert client.get("/v1/state?language=es", headers=alice_auth).json()["membership"]["tier"] == "free"
                ref.set(paid)
                assert client.get("/v1/state?language=es", headers=alice_auth).json()["membership"]["tier"] == "free"
                trial = {"event": {**purchase["event"], "id": str(uuid.uuid4()), "period_type": "TRIAL", "event_timestamp_ms": 3000}}

                def unavailable(_uid, _membership):
                    raise ServiceUnavailable("synthetic Firestore failure")

                with monkeypatch.context() as outage:
                    outage.setattr(access, "publish", unavailable)
                    assert client.post("/v1/webhooks/revenuecat", headers=webhook_headers, json=trial).status_code == 200
                    assert alice_uid in client.app.state.store.pending_entitlements()
                    assert client.get("/v1/state?language=es", headers=alice_auth).json()["membership"]["tier"] == "free"
                client.app.state.store.sync_entitlement(alice_uid, lambda membership: access.publish(alice_uid, membership))
                assert alice_uid not in client.app.state.store.pending_entitlements()
                assert ref.get().get("paid_subscription") is False
                assert client.get("/v1/state?language=es", headers=alice_auth).json()["membership"]["tier"] == "pro"


        with TestClient(create_app(settings)) as client:
            assert client.get("/v1/state?language=es", headers=alice_auth).json()["learning"]["xp"] > 0
            assert client.get(audio_path, headers=alice_auth).status_code == 200
            assert client.delete("/v1/account", headers=alice_auth).status_code == 204
            with pytest.raises(auth.UserNotFoundError):
                auth.get_user(alice_uid, app=client.app.state.identity)
            assert client.get("/v1/profile", headers=alice_auth).status_code == 401
            assert client.app.state.store.get("learner_state", user_id=alice_uid, language="es") is None
            assert not list(settings.private_audio_dir.glob("*/*.wav"))
            assert not client.app.state.store.get("memberships", user_id=alice_uid)
            assert client.app.state.store.select("studio_notes", user_id=alice_uid, language="es") == []
            if FIRESTORE_EMULATOR:
                assert not client.app.state.entitlements.document(alice_uid).get().exists
            assert client.get("/v1/profile", headers=bob_auth).json()["display_name"] == "Bob"
            auth.update_user(bob_uid, disabled=True, app=client.app.state.identity)
            assert client.get("/v1/profile", headers=bob_auth).status_code == 401


def test_postgres_budget_reward_receipts_and_outbox_are_transactional(settings):
    migrate(MIGRATION_DSN, DB_DSN)
    store = PostgresStore(DB_DSN)
    uid, other = str(uuid.uuid4()), str(uuid.uuid4())
    day = datetime.now(UTC).date().isoformat()

    with TestClient(create_app(settings, store)) as client:
        svc = client.app.state.svc
        svc.ensure_user(uid)
        svc.ensure_user(other)
        committed_total = store.daily_cost_cents(day)
        holds = [UsageHold(str(uuid.uuid4()), owner, day, 3, 10) for owner in (uid, other)]

        def reserve(hold):
            return store.reserve_usage(hold, seconds_limit=60, cost_limit=25, global_limit=committed_total + 10)

        with ThreadPoolExecutor(max_workers=2) as workers:
            accepted = [hold for hold, ok in zip(holds, workers.map(reserve, holds), strict=True) if ok]
        assert len(accepted) == 1
        store.settle_usage(accepted[0], 3, 1.25)
        assert store.daily_cost_cents(day) == committed_total + 1.25

        nonce = str(uuid.uuid4())
        receipt = (str(uuid.uuid4()), nonce)
        svc.rewarded_ad(uid, "es", receipt=receipt)
        with pytest.raises(DomainError):
            svc.rewarded_ad(uid, "es", receipt=receipt)
        assert store.admob_reward_status(uid, nonce) is True
        assert store.admob_reward_status(other, nonce) is None
        assert store.get("usage_daily", user_id=uid, day=day)["rewarded_ads"] == 1

        event_id = f"event-{uuid.uuid4()}"
        message_id = f"stripe:{event_id}"
        with pytest.raises(RuntimeError, match="synthetic rollback"), store.billing_event("stripe", event_id, "subscription"):
            store.enqueue_billing_mail(message_id, uid, "subscription.confirmed", {})
            raise RuntimeError("synthetic rollback")
        claim_id = str(uuid.uuid4())
        assert store.claim_billing_mail(claim_id) is None
        with store.billing_event("stripe", event_id, "subscription") as claimed:
            assert claimed
            store.enqueue_billing_mail(message_id, uid, "subscription.confirmed", {})
        assert store.claim_billing_mail(claim_id)["message_id"] == message_id
        assert store.claim_billing_mail(str(uuid.uuid4())) is None
        store.settle_billing_mail(message_id, claim_id, sent=False, retry_seconds=0)
        retry_id = str(uuid.uuid4())
        assert store.claim_billing_mail(retry_id)["attempts"] == 2
        store.settle_billing_mail(message_id, retry_id, sent=True, retry_seconds=0)
        assert store.claim_billing_mail(str(uuid.uuid4())) is None
