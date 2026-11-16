from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from learni_api.config import Settings
from learni_api.email_mfa import EmailMFA


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError("unexpected HTTP failure")


class FakeClient:
    def __init__(self, secret, user_id, session_id, verified_id=None):
        self.secret, self.user_id, self.session_id = secret, user_id, session_id
        self.verified_id = verified_id
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if "/auth/v1/token" in url:
            token = jwt.encode({
                "aud": "authenticated", "sub": self.user_id, "session_id": self.session_id,
                "exp": datetime.now(UTC) + timedelta(minutes=30), "email": "learner@example.com",
                "email_verified": True, "amr": [{"method": "password"}], "app_metadata": {"provider": "email"},
            }, self.secret, algorithm="HS256")
            return FakeResponse({"access_token": token, "refresh_token": "refresh-test", "expires_in": 1800, "user": {"id": self.user_id, "email_confirmed_at": "2026-11-15T00:00:00Z"}})
        fn = url.rsplit("/", 1)[-1]
        return FakeResponse(True if fn == "issue_email_mfa_challenge" else self.verified_id if fn == "verify_email_mfa_challenge" else True)


def setup_flow(verified_id=None):
    secret = "test-signing-secret"
    user_id, session_id = str(uuid.uuid4()), str(uuid.uuid4())
    http = FakeClient(secret, user_id, session_id, verified_id)
    settings = Settings(
        supabase_url="https://example.supabase.co", supabase_anon_key="anon-test",
        supabase_service_role_key="service-test", supabase_jwt_secret=secret,
        n8n_webhook_secret="webhook-test", learni_brevo_sender_email="no-reply@example.com",
    )
    return EmailMFA(settings, http), http, user_id


def test_password_step_returns_only_challenge_and_code():
    flow, http, _ = setup_flow()
    result = flow.start("learner@example.com", "password")
    assert result is not None
    challenge_id, code = result
    assert len(code) == 6 and code.isdigit()
    assert challenge_id
    assert all("access_token" not in str(call) and "refresh-test" not in str(call) for call in http.calls if "/rest/v1/" in call[0])


def test_code_verification_is_required_before_session_is_returned():
    flow, http, user_id = setup_flow()
    http.verified_id = None
    assert flow.verify("learner@example.com", "password", str(uuid.uuid4()), "000000") is None
    assert not any("/auth/v1/token" in url for url, _ in http.calls)

    http.verified_id = user_id
    session = flow.verify("learner@example.com", "password", str(uuid.uuid4()), "123456")
    assert session and session["refresh_token"] == "refresh-test"
    assert any(url.endswith("/rpc/authorize_email_mfa_session") for url, _ in http.calls)
