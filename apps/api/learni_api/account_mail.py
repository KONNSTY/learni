"""Transactional Learni mail through the verified domain submission server."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Any

from starlette.concurrency import run_in_threadpool

from .config import Settings
from .n8n import notify as notify_webhook

log = logging.getLogger("learni.account_mail")

TEMPLATES = {
    "auth.otp": ("Learni · Anmeldecode / Sign-in code", "Dein Code / Your code: {code}"),
    "auth.verify": ("Learni · E-Mail bestätigen / Verify your email", "E-Mail bestätigen / Verify your email:\n{link}"),
    "auth.reset": ("Learni · Passwort zurücksetzen / Reset your password", "Passwort zurücksetzen / Reset your password:\n{link}"),
    "subscription.activated": ("Learni · Pro aktiviert / Pro activated", "Dein Pro-Zugang ist aktiv / Your Pro access is active."),
    "subscription.canceled": ("Learni · Kündigung / Cancellation", "Dein Pro-Abo wurde gekündigt / Your Pro subscription was canceled."),
    "subscription.confirmed": ("Learni · Abo bestätigt / Subscription confirmed", "Dein Pro-Abo wurde bestätigt / Your Pro subscription was confirmed."),
}


def send_smtp(settings: Settings, event: str, data: dict[str, Any]) -> bool:
    subject, body = TEMPLATES[event]
    message = EmailMessage()
    message["From"] = settings.smtp_sender
    message["To"] = data["email"]
    message["Subject"] = subject
    message.set_content(body.format_map(data))
    context = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            client = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=5, context=context)
        else:
            client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5)
        with client:
            if settings.smtp_port == 587:
                client.starttls(context=context)
            client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
    except (OSError, ValueError, smtplib.SMTPException) as exc:
        log.warning("SMTP delivery failed: %s", type(exc).__name__)
        return False
    return True


async def notify(settings: Settings, event: str, data: dict[str, Any]) -> bool:
    if settings.smtp_configured:
        if event not in TEMPLATES:
            log.error("Unknown transactional mail event")
            return False
        return await run_in_threadpool(send_smtp, settings, event, data)
    return await notify_webhook(settings, event, data)
