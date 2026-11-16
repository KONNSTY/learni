"""Password plus email-code sign-in. No Supabase session is returned before OTP verification."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from typing import Any

import httpx
import jwt

from .config import Settings


class EmailMFAError(RuntimeError):
    pass


class EmailMFA:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        if not all((settings.supabase_url, settings.supabase_anon_key, settings.supabase_service_role_key, settings.supabase_jwt_secret)):
            raise EmailMFAError("email MFA is not configured")
        self.settings = settings
        self.base = settings.supabase_url.rstrip("/")
        self.http = client or httpx.Client(timeout=8.0)

    def _auth_password(self, email: str, password: str) -> dict[str, Any] | None:
        try:
            response = self.http.post(
                f"{self.base}/auth/v1/token",
                params={"grant_type": "password"},
                headers={"apikey": self.settings.supabase_anon_key, "Content-Type": "application/json"},
                json={"email": email, "password": password},
            )
        except httpx.HTTPError as exc:
            raise EmailMFAError("authentication provider unavailable") from exc
        if response.status_code != 200:
            return None
        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("user"), dict):
            return None
        return data

    def _rpc(self, name: str, payload: dict[str, Any]) -> Any:
        try:
            response = self.http.post(
                f"{self.base}/rest/v1/rpc/{name}",
                headers={"apikey": self.settings.supabase_service_role_key, "Authorization": f"Bearer {self.settings.supabase_service_role_key}", "Content-Type": "application/json"},
                json=payload,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise EmailMFAError("challenge store unavailable") from exc

    def _digest(self, purpose: str, value: str) -> str:
        raw = f"learni-email-mfa:{purpose}:{value}".encode()
        return hmac.new(self.settings.supabase_jwt_secret.encode(), raw, hashlib.sha256).hexdigest()

    def start(self, email: str, password: str) -> tuple[str, str] | None:
        normalized = email.strip().lower()
        auth = self._auth_password(normalized, password)
        if not auth:
            return None
        if not auth["user"].get("email_confirmed_at"):
            return None
        user_id = auth["user"].get("id")
        if not isinstance(user_id, str):
            return None
        try:
            uuid.UUID(user_id)
        except ValueError:
            return None

        challenge_id = str(uuid.uuid4())
        code = f"{secrets.randbelow(1_000_000):06d}"
        created = self._rpc("issue_email_mfa_challenge", {
            "p_challenge_id": challenge_id,
            "p_user_id": user_id,
            "p_email_hash": self._digest("email", normalized),
            "p_code_hash": self._digest("code", challenge_id + ":" + code),
        })
        if created is not True:
            return None
        return challenge_id, code

    def verify(self, email: str, password: str, challenge_id: str, code: str) -> dict[str, Any] | None:
        normalized = email.strip().lower()
        try:
            uuid.UUID(challenge_id)
        except ValueError:
            return None
        user_id = self._rpc("verify_email_mfa_challenge", {
            "p_challenge_id": challenge_id,
            "p_email_hash": self._digest("email", normalized),
            "p_code_hash": self._digest("code", challenge_id + ":" + code),
        })
        if not isinstance(user_id, str):
            return None
        auth = self._auth_password(normalized, password)
        if not auth or auth["user"].get("id") != user_id:
            return None
        try:
            claims = jwt.decode(auth["access_token"], self.settings.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated", options={"require": ["exp", "sub", "session_id"]})
            session_id = str(uuid.UUID(str(claims["session_id"])))
            methods = {item.get("method") for item in claims.get("amr", []) if isinstance(item, dict)}
            if str(uuid.UUID(str(claims["sub"]))) != user_id or (claims.get("app_metadata") or {}).get("provider") != "email" or "password" not in methods:
                return None
            self._rpc("authorize_email_mfa_session", {"p_session_id": session_id, "p_user_id": user_id})
        except (jwt.PyJWTError, KeyError, ValueError) as exc:
            raise EmailMFAError("authentication provider returned an invalid session") from exc
        # Only this post-verification response crosses the client boundary with session tokens.
        return {k: auth[k] for k in ("access_token", "refresh_token", "expires_in", "expires_at", "token_type", "user") if k in auth}

    def discard(self, challenge_id: str) -> None:
        try:
            self._rpc("discard_email_mfa_challenge", {"p_challenge_id": challenge_id})
        except EmailMFAError:
            pass
