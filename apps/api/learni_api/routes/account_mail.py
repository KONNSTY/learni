"""Firebase account action links delivered by Learni's domain mail server."""
from __future__ import annotations

import logging
from typing import Annotated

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


def register_account_mail_routes(app: FastAPI, settings: Settings, identity: App | None) -> None:
    @app.post("/v1/auth/email/verify", status_code=204)
    async def send_verification(request: Request, user: Annotated[AuthUser, Depends(firebase_user)]) -> Response:
        if not settings.smtp_configured or identity is None or not user.email or user.is_dev:
            raise HTTPException(404, "not found")
        if user.email_verified:
            return Response(status_code=204)
        if not request.app.state.limiter.allow(user.user_id, "verify_mail", 1 / 60, 2):
            raise HTTPException(429, "try again later")
        try:
            link = await run_in_threadpool(lambda: firebase_auth.generate_email_verification_link(user.email, app=identity))
        except firebase_exceptions.FirebaseError:
            raise HTTPException(503, "authentication temporarily unavailable") from None
        if not await notify(settings, "auth.verify", {"email": user.email, "link": link}):
            raise HTTPException(503, "authentication temporarily unavailable")
        return Response(status_code=204)

    async def send_reset_link(email: str) -> None:
        try:
            link = await run_in_threadpool(lambda: firebase_auth.generate_password_reset_link(email, app=identity))
            await notify(settings, "auth.reset", {"email": email, "link": link})
        except firebase_exceptions.FirebaseError as exc:
            if not isinstance(exc, firebase_auth.UserNotFoundError):
                log.warning("Firebase password reset request failed: %s", type(exc).__name__)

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
