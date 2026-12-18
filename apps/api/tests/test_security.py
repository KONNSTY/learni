"""Sicherheitsrelevante Regressionstests (siehe docs/SECURITY_AUDIT.md)."""
import asyncio
import json
import logging

import httpx
import pytest
from conftest import ROOT, b64, new_user, wav_bytes
from fastapi.testclient import TestClient

from learni_api import security
from learni_api.app import create_app
from learni_api.providers.base import ProviderError
from learni_api.providers.stt import GroqSTT
from learni_api.voice.pipeline import ConversationBuffer

SECRET = "gsk_TOPSECRETVALUE1234567890abcdef"


def test_body_limit_counts_streamed_bytes_before_parsing(app, monkeypatch):
    monkeypatch.setattr(security, "MAX_BODY_BYTES", 32)

    async def body(*chunks):
        for chunk in chunks:
            yield chunk

    async def requests():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            headers = {"Content-Type": "application/json"}
            within_limit = await client.post("/v1/voice/turn", headers=headers, content=body(b"{}", b" " * 30))
            too_large = await client.post("/v1/voice/turn", headers=headers, content=body(b"{}", b" " * 30, b" "))
            declared_large = await client.post("/v1/voice/turn", headers=headers, content=b" " * 33)
        assert within_limit.status_code == 401
        assert too_large.status_code == declared_large.status_code == 413
        assert too_large.headers["Cache-Control"] == "no-store"

    asyncio.run(requests())


def test_invalid_password_is_not_returned_in_validation_error(client):
    password = "test"
    result = client.post("/v1/auth/register", json={"email": "learner@example.test", "password": password})
    assert result.status_code == 422
    assert result.json()["detail"][0]["loc"] == ["body", "password"]
    assert "input" not in result.json()["detail"][0]


def test_conversation_buffer_evicts_old_entries_and_drops_audio_on_revocation():
    buffer = ConversationBuffer(max_conversations=2)
    message = [{"role": "user", "content": "Hola"}]
    buffer.remember("learner", "es", message, has_audio=True)
    buffer.remember("learner", "fr", message, has_audio=False)
    assert buffer.get("learner", "es") == message
    assert buffer.get("learner", "es", allow_audio=False) == []
    assert buffer.get("learner", "es") == []
    assert buffer.get("learner", "fr", allow_audio=False) == message
    buffer.remember("second", "es", message, has_audio=False)
    buffer.remember("third", "es", message, has_audio=False)
    assert buffer.get("learner", "fr") == []


def test_provider_errors_and_logs_never_contain_keys(caplog):
    caplog.set_level(logging.DEBUG)
    stt = GroqSTT(SECRET, client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500, text="boom " + r.headers["authorization"]))))
    with pytest.raises(ProviderError) as e:
        asyncio.run(stt.transcribe(wav_bytes(), language_hint="es"))
    assert SECRET not in str(e.value) and SECRET not in caplog.text


def test_pipeline_survives_provider_failure_without_leaking(settings, store, caplog):
    from learni_api.config import RemoteConfig
    from learni_api.providers.factory import build_providers

    class BoomSTT:
        name, is_mock = "boom", False

        async def transcribe(self, audio, *, language_hint, mime="audio/wav"):
            raise httpx.ConnectError("temporarily unavailable")

    prov = build_providers(settings, RemoteConfig(settings))
    prov.stt = BoomSTT()
    app = create_app(settings, store, prov)
    c = TestClient(app)
    uid, h = new_user()
    c.patch("/v1/profile", json={"consents": {"voice_processing": True}}, headers=h)
    r = c.post("/v1/voice/turn", json={"language": "es", "audio_b64": b64(wav_bytes()), "audio_seconds": 1}, headers=h)
    assert r.status_code == 200 and r.json()["transcript"] == ""  # sauberer Fallback, kein 500


def test_health_and_config_expose_no_secrets(settings, store):
    settings.groq_api_key, settings.database_url, settings.email_mfa_secret = SECRET, "svc-role-XYZ", "jwt-secret-XYZ"
    settings.revenuecat_webhook_secret = "rc-secret-XYZ"
    c = TestClient(create_app(settings, store))
    blob = c.get("/health").text + c.get("/v1/config").text + c.get("/v1/languages").text
    for s in (SECRET, "svc-role-XYZ", "jwt-secret-XYZ", "rc-secret-XYZ"):
        assert s not in blob


def test_unhandled_error_returns_generic_500(settings, store):
    app = create_app(settings, store)

    @app.get("/boom")
    def boom():
        raise RuntimeError("db password is hunter2")

    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/boom")
    assert r.status_code == 500 and "hunter2" not in r.text


def test_all_v1_routes_require_auth_except_public(client):
    public = {("GET", "/v1/config"), ("GET", "/v1/languages"), ("POST", "/v1/webhooks/revenuecat"), ("POST", "/v1/webhooks/stripe"), ("GET", "/v1/ads/rewarded/admob"),
              ("GET", "/v1/audio/{path:path}"), ("POST", "/v1/auth/register"), ("POST", "/v1/auth/login"), ("POST", "/v1/auth/password/reset")}
    for r in client.app.routes:
        if not getattr(r, "path", "").startswith("/v1"):
            continue
        for m in r.methods - {"HEAD", "OPTIONS"}:
            if (m, r.path) in public:
                continue
            path = r.path.replace("{exercise_id}", "x").replace("{path:path}", "x")
            resp = client.request(m, path, json={} if m in ("POST", "PATCH") else None)
            assert resp.status_code == 401, f"{m} {r.path} -> {resp.status_code}"


def test_user_isolation_across_state_and_export(client):
    (a_id, a), (_, b) = new_user(), new_user()
    client.patch("/v1/profile", json={"display_name": "Alice"}, headers=a)
    client.patch("/v1/profile", json={"display_name": "Bob"}, headers=b)
    client.post("/v1/exercises/next", json={"language": "es"}, headers=a)
    exp_b = json.dumps(client.get("/v1/export", headers=b).json())
    assert a_id not in exp_b and "Alice" not in exp_b
    assert client.get("/v1/profile", headers=b).json()["display_name"] == "Bob"


def test_validation_rejects_oversized_and_injection_shaped_input(client, user):
    _, h = user
    assert client.post("/v1/exercises/next", json={"language": "es'; drop table profiles;--"}, headers=h).status_code == 422
    assert client.post("/v1/voice/turn", json={"language": "es", "text": "x", "scenario_id": "../../etc/passwd"}, headers=h).status_code == 422
    assert client.post("/v1/exercises/x/answer", json={"language": "es", "answer": "a" * 5000}, headers=h).status_code == 422
    assert client.post("/v1/lessons/complete", json={"language": "es", "xp": 10**9, "mistakes": 0, "minutes": 1}, headers=h).status_code == 422


def test_xp_cannot_be_farmed_via_lesson_complete(client, user):
    _, h = user
    for _ in range(3):
        client.post("/v1/lessons/complete", json={"language": "es", "xp": 500, "mistakes": 0, "minutes": 1}, headers=h)
    xp = client.get("/v1/state", params={"language": "es"}, headers=h).json()["learning"]["xp"]
    assert xp == 45  # Server vergibt festen Bonus, der Client-Wert ist irrelevant


def test_repo_has_no_service_role_or_secret_in_mobile_sources():
    import re
    pat = re.compile(r"(SERVICE_ROLE|GROQ_API_KEY|AZURE_SPEECH_KEY|LLM_API_KEY|WEBHOOK_SECRET|JWT_SECRET|ELEVENLABS_API_KEY)")
    for f in (ROOT / "apps" / "mobile" / "src").rglob("*.ts*"):
        assert not pat.search(f.read_text(encoding="utf-8")), f
    for f in (ROOT / "apps" / "mobile").glob("app.config.ts"):
        assert not pat.search(f.read_text(encoding="utf-8")), f


def test_domain_pilot_delivers_account_codes_in_first_party_fragments(settings):
    from urllib.parse import parse_qs, urlencode, urlsplit

    from learni_api.routes.account_mail import account_action_link

    settings.manual_pro_pilot = True
    settings.public_base_url = "https://pilot.example.test/"
    for mode in ("verifyEmail", "resetPassword"):
        query = urlencode({"mode": mode, "oobCode": "synthetic+code/=",
                           "continueUrl": "https://elsewhere.example.test/", "apiKey": "not-needed"})
        generated = "https://project.firebaseapp.com/__/auth/action?" + query
        link = urlsplit(account_action_link(settings, generated, mode))
        assert (link.scheme, link.netloc, link.path, link.query) == ("https", "pilot.example.test", "/konto/aktion", "")
        assert parse_qs(link.fragment) == {"mode": [mode], "oobCode": ["synthetic+code/="]}
    with pytest.raises(ValueError, match="Unexpected Firebase email action"):
        account_action_link(settings, "https://project.firebaseapp.com/__/auth/action?mode=verifyEmail", "verifyEmail")


def test_pilot_verification_respects_shared_mail_budget(settings, monkeypatch):
    from fastapi import FastAPI

    from learni_api.auth import AuthUser, firebase_user
    from learni_api.routes import account_mail

    settings.manual_pro_pilot = True
    settings.smtp_host = "smtp.example.test"
    settings.smtp_username = "synthetic-mail-user"
    settings.smtp_password = "synthetic-mail-password"
    settings.smtp_sender = "synthetic@reglerproductions.com"
    app = FastAPI()
    app.state.limiter = security.RateLimiter(clock=lambda: 0)
    app.dependency_overrides[firebase_user] = lambda: AuthUser("synthetic-learner", "synthetic@example.test")
    account_mail.register_account_mail_routes(app, settings, object())

    for _ in range(20):
        assert app.state.limiter.allow("pilot", "verify_mail_global", 1 / 30, 20)

    def unexpected_link(*args, **kwargs):
        pytest.fail("The route must stop before generating or sending email")

    monkeypatch.setattr(account_mail.firebase_auth, "generate_email_verification_link", unexpected_link)
    response = TestClient(app).post("/v1/auth/email/verify")
    assert response.status_code == 429
