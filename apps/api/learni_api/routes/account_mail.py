"""Firebase account action links delivered by Learni's domain mail server."""
from __future__ import annotations

import logging
from typing import Annotated
from urllib.parse import parse_qs, urlencode, urlsplit

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from firebase_admin import App
from firebase_admin import auth as firebase_auth
from firebase_admin import exceptions as firebase_exceptions
from starlette.concurrency import run_in_threadpool

from ..account_mail import notify
from ..auth import AuthUser, firebase_user
from ..config import Settings
from ..schemas import EmailActionRequest

log = logging.getLogger("learni.account_mail")


def account_action_link(settings: Settings, firebase_link: str, mode: str) -> str:
    if not settings.manual_pro_pilot:
        return firebase_link
    params = parse_qs(urlsplit(firebase_link).query)
    codes = params.get("oobCode", [])
    if params.get("mode") != [mode] or len(codes) != 1:
        raise ValueError("Unexpected Firebase email action")
    fragment = urlencode({"mode": mode, "oobCode": codes[0]})
    # A fragment keeps the single-use Firebase code out of reverse-proxy requests and logs.
    return f"{settings.public_base_url.rstrip('/')}/konto/aktion#{fragment}"


def register_account_mail_routes(app: FastAPI, settings: Settings, identity: App | None) -> None:
    @app.post("/v1/auth/email/verify", status_code=204)
    async def send_verification(request: Request, user: Annotated[AuthUser, Depends(firebase_user)]) -> Response:
        if not settings.smtp_configured or identity is None or not user.email or user.is_dev:
            raise HTTPException(404, "not found")
        if user.email_verified:
            return Response(status_code=204)
        limiter = request.app.state.limiter
        if not limiter.allow(user.user_id, "verify_mail", 1 / 60, 2):
            raise HTTPException(429, "try again later")
        if settings.manual_pro_pilot and not limiter.allow("pilot", "verify_mail_global", 1 / 30, 20):
            raise HTTPException(429, "try again later")
        try:
            generated = await run_in_threadpool(lambda: firebase_auth.generate_email_verification_link(user.email, app=identity))
            link = account_action_link(settings, generated, "verifyEmail")
        except (firebase_exceptions.FirebaseError, ValueError):
            raise HTTPException(503, "authentication temporarily unavailable") from None
        if not await notify(settings, "auth.verify", {"email": user.email, "link": link}):
            raise HTTPException(503, "authentication temporarily unavailable")
        return Response(status_code=204)

    async def send_reset_link(email: str) -> None:
        try:
            generated = await run_in_threadpool(lambda: firebase_auth.generate_password_reset_link(email, app=identity))
            link = account_action_link(settings, generated, "resetPassword")
            await notify(settings, "auth.reset", {"email": email, "link": link})
        except (firebase_exceptions.FirebaseError, ValueError) as exc:
            if not isinstance(exc, firebase_auth.UserNotFoundError):
                log.warning("Firebase account action link generation failed: %s", type(exc).__name__)

    @app.post("/v1/auth/password/reset", status_code=202)
    async def request_password_reset(body: EmailActionRequest, request: Request, background: BackgroundTasks) -> dict[str, str]:
        if not settings.smtp_configured or identity is None:
            raise HTTPException(404, "not found")
        email = body.email.lower()
        limiter = request.app.state.limiter
        address = request.client.host if request.client else "unknown"
        if not limiter.allow(address, "reset_address", 1 / 15, 8):
            raise HTTPException(429, "try again later")
        if limiter.allow(email, "reset_email", 1 / 90, 2) and limiter.allow("reset", "reset_global", 1 / 3, 20):
            background.add_task(send_reset_link, email)
        return {"status": "accepted"}
