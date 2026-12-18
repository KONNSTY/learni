"""Firebase-ID-Tokens und Learni-Berechtigungen."""
from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import firebase_admin
import httpx
from fastapi import HTTPException, Request
from firebase_admin import auth, exceptions
from starlette.concurrency import run_in_threadpool

from .account_scope import bind_account
from .config import Settings

DEV_RE = re.compile(r"dev:([0-9a-fA-F-]{36})")
SIGN_IN_PROVIDERS = frozenset({"password", "google.com", "apple.com"})
MFA_HEADER = "X-Learni-Session"


@dataclass(frozen=True)
class AuthUser:
    user_id: str
    email: str | None = None
    is_dev: bool = False
    email_verified: bool = False
    provider: str | None = None
    auth_time: int = 0
    apple_linked: bool = False


def firebase_app(settings: Settings):
    return firebase_admin.initialize_app(
        options={"projectId": settings.firebase_project_id, "httpTimeout": 5},
        name=f"learni-{uuid.uuid4()}",
    )


def firebase_unavailable() -> HTTPException:
    return HTTPException(503, "authentication temporarily unavailable")


def verify_token(token: str, settings: Settings, identity=None) -> AuthUser:
    match = DEV_RE.fullmatch(token)
    if match and settings.allow_dev_auth:
        try:
            return AuthUser(str(uuid.UUID(match.group(1))), is_dev=True)
        except ValueError:
            raise HTTPException(401, "invalid token") from None
    if identity is None:
        raise HTTPException(401, "invalid token")
    try:
        claims = auth.verify_id_token(token, app=identity, check_revoked=True)
    except auth.CertificateFetchError:
        raise firebase_unavailable() from None
    except (auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError, auth.UserDisabledError, auth.UserNotFoundError, ValueError):
        raise HTTPException(401, "invalid token") from None
    except exceptions.FirebaseError:
        raise firebase_unavailable() from None
    firebase_claims = claims.get("firebase") or {}
    provider = firebase_claims.get("sign_in_provider")
    user_id = claims.get("uid")
    auth_time = claims.get("auth_time")
    if firebase_claims.get("tenant") or provider not in SIGN_IN_PROVIDERS or not valid_uid(user_id) or not isinstance(auth_time, int):
        raise HTTPException(401, "invalid token")
    apple_linked = provider == "apple.com" or bool((firebase_claims.get("identities") or {}).get("apple.com"))
    return AuthUser(user_id, claims.get("email"), False, claims.get("email_verified") is True, provider, auth_time, apple_linked)


def valid_uid(user_id: object) -> bool:
    return isinstance(user_id, str) and 0 < len(user_id) <= 128 and not any(ord(c) < 32 for c in user_id)


def firebase_user(request: Request) -> AuthUser:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(401, "missing bearer token")
    return verify_token(token.strip(), request.app.state.settings, request.app.state.identity)


def _authorize(request: Request, *, deleting: bool = False) -> AuthUser:
    user = firebase_user(request)
    if request.app.state.store.account_deleted(user.user_id):
        if deleting:
            # A previous, authorized deletion already removed data and the proof.
            return user
        raise HTTPException(403, "account_deleted")
    if not user.is_dev:
        if not user.email or not user.email_verified:
            raise HTTPException(403, "email_not_verified")
        if not request.app.state.email_mfa.allowed(user, request.headers.get(MFA_HEADER, "")):
            raise HTTPException(401, "email_mfa_required")
    return user


async def current_user(request: Request) -> AsyncIterator[AuthUser]:
    user = await run_in_threadpool(_authorize, request)
    with bind_account(user.user_id):
        yield user


async def deleting_user(request: Request) -> AsyncIterator[AuthUser]:
    user = await run_in_threadpool(_authorize, request, deleting=True)
    with bind_account(user.user_id):
        yield user


def delete_firebase_user(identity, uid: str) -> None:
    try:
        auth.delete_user(uid, app=identity)
    except auth.UserNotFoundError:
        pass
    except exceptions.FirebaseError:
        raise firebase_unavailable() from None


def get_firebase_email(identity, uid: str) -> str | None:
    try:
        return auth.get_user(uid, app=identity).email
    except exceptions.FirebaseError:
        return None


def revoke_apple_token(api_key: str, id_token: str, apple_token: str, token_type: str) -> None:
    if not api_key:
        raise HTTPException(503, "Apple account deletion is not configured")
    try:
        response = httpx.post(
            "https://identitytoolkit.googleapis.com/v2/accounts:revokeToken",
            headers={"X-Goog-Api-Key": api_key},
            json={"providerId": "apple.com", "tokenType": token_type, "token": apple_token, "idToken": id_token},
            timeout=8,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Apple authorization revocation failed") from None
