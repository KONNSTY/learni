"""Authenticated Stripe and RevenueCat webhook entry points."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from firebase_admin import App
from starlette.concurrency import run_in_threadpool

from ..billing import accepts_revenuecat_event, accepts_stripe_environment, apply_revenuecat, apply_stripe_subscription
from ..config import Settings
from ..n8n import notify as notify_n8n
from ..security import enforce, safe_compare
from ..service import Service
from ..store_postgres import PostgresStore
from ..stripe_billing import verify_stripe_signature


def register_billing_routes(app: FastAPI, settings: Settings, svc: Service, identity: App | None, sync_entitlement: Callable[[str], None]) -> None:
    store = svc.store

    @app.post("/v1/webhooks/revenuecat")
    async def revenuecat(request: Request) -> dict[str, Any]:
        enforce(request, request.client.host if request.client else "unknown", "webhook")
        secret = settings.revenuecat_webhook_secret
        got = request.headers.get("authorization", "")
        if not secret or not (safe_compare(got, secret) or safe_compare(got, f"Bearer {secret}")):
            raise HTTPException(401, "invalid signature")
        payload = await request.json()
        event = payload.get("event") or {}
        if not settings.allow_dev_auth and event.get("type") != "TEST":
            if not all((settings.revenuecat_app_ids, settings.revenuecat_product_ids, settings.revenuecat_entitlement_ids)):
                raise HTTPException(503, "revenuecat catalog is not configured")
            if not accepts_revenuecat_event(event, settings):
                return {"ok": True, "ignored": "unqualified entitlement"}
        event_id, event_type = event.get("id"), event.get("type")
        if event_type == "TEST" or (not event_id and settings.allow_dev_auth):
            return await run_in_threadpool(apply_revenuecat, svc, event, require_profile=not settings.allow_dev_auth)
        if not isinstance(event_id, str) or not event_id or not isinstance(event_type, str) or not event_type:
            raise HTTPException(400, "invalid event")

        def process_event() -> dict[str, Any]:
            with store.billing_event("revenuecat", event_id, event_type) as claimed:
                if not claimed:
                    return {"ok": True, "duplicate": True}
                result = apply_revenuecat(svc, event, require_profile=not settings.allow_dev_auth)
            uid = event.get("app_user_id")
            if isinstance(uid, str) and not result.get("ignored"):
                sync_entitlement(uid)
            return result

        return await run_in_threadpool(process_event)

    @app.post("/v1/webhooks/stripe")
    async def stripe_webhook(request: Request) -> dict[str, Any]:
        enforce(request, request.client.host if request.client else "unknown", "webhook")
        if not settings.stripe_webhook_secret:
            raise HTTPException(503, "stripe webhook is not configured")
        event = verify_stripe_signature(await request.body(), request.headers.get("stripe-signature", ""), settings.stripe_webhook_secret)
        if not event:
            raise HTTPException(400, "invalid signature")
        event_id, event_type = str(event.get("id", "")), str(event.get("type", ""))
        if not event_id or not event_type:
            raise HTTPException(400, "invalid event")
        if not settings.allow_dev_auth:
            if not settings.stripe_price_ids:
                raise HTTPException(503, "stripe catalog is not configured")
            if not accepts_stripe_environment(event, settings):
                return {"ok": True, "ignored": "unqualified subscription"}
        def process_event() -> tuple[bool, tuple[str, dict[str, Any]] | None]:
            with store.billing_event("stripe", event_id, event_type) as claimed:
                if not claimed:
                    return False, None
                result = apply_stripe_subscription(svc, event, identity, require_profile=not settings.allow_dev_auth, price_ids=settings.stripe_price_ids)
                if result and result[1] and isinstance(store, PostgresStore):
                    uid, (name, payload) = result
                    store.enqueue_billing_mail(f"stripe:{event_id}", uid, name, {key: value for key, value in payload.items() if key != "email"})
            if result:
                uid, mail_event = result
                sync_entitlement(uid)
                return True, None if isinstance(store, PostgresStore) else mail_event
            return True, None

        claimed, mail_event = await run_in_threadpool(process_event)
        if not claimed:
            return {"ok": True, "duplicate": True}
        if mail_event:
            await notify_n8n(settings, mail_event[0], mail_event[1])
        return {"ok": True}
