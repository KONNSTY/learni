"""Delivery worker for committed billing notifications."""
from __future__ import annotations

from uuid import uuid4

from starlette.concurrency import run_in_threadpool

from .account_mail import notify
from .auth import get_firebase_email
from .config import Settings
from .store_postgres import PostgresStore


async def deliver_billing_mail(store: PostgresStore, settings: Settings, identity) -> None:
    if not identity:
        return
    for _ in range(5):
        token = str(uuid4())
        mail = await run_in_threadpool(store.claim_billing_mail, token)
        if not mail:
            return
        email = await run_in_threadpool(get_firebase_email, identity, mail["user_id"])
        sent = bool(email) and await notify(
            settings, mail["event"], {**mail["payload"], "email": email, "message_id": mail["message_id"]},
        )
        await run_in_threadpool(
            store.settle_billing_mail, mail["message_id"], token, sent=sent,
            retry_seconds=min(1800, 30 * 2 ** min(mail["attempts"], 6)),
        )
