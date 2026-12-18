"""Zusätzlicher E-Mail-Code für die durch Firebase bestätigte Passwortanmeldung."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .auth import AuthUser
    from .store_postgres import PostgresStore

PROOF_RE = re.compile(r"[A-Za-z0-9_-]{43}")


class EmailMFA:
    def __init__(self, store: PostgresStore, secret: str):
        self.store = store
        self.key = secret.encode()

    def _digest(self, purpose: str, value: str) -> str:
        return hmac.new(self.key, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()

    def _email_hash(self, user: AuthUser) -> str:
        return self._digest("email", user.email.strip().lower())

    def start(self, user: AuthUser) -> tuple[str, str] | None:
        challenge = str(uuid.uuid4())
        code = f"{secrets.randbelow(1_000_000):06d}"
        if self.store.issue_mfa(challenge, user.user_id, self._email_hash(user), user.auth_time, self._digest("code", f"{challenge}:{code}")):
            return challenge, code
        return None

    def verify(self, user: AuthUser, challenge: uuid.UUID, code: str) -> str | None:
        proof = secrets.token_urlsafe(32)
        if self.store.verify_mfa(
            str(challenge), user.user_id, self._email_hash(user), user.auth_time,
            self._digest("code", f"{challenge}:{code}"), self._digest("proof", proof),
        ):
            return proof
        return None

    def allowed(self, user: AuthUser, proof: str) -> bool:
        return bool(PROOF_RE.fullmatch(proof)) and self.store.mfa_allowed(
            user.user_id, self._email_hash(user), user.auth_time, self._digest("proof", proof),
        )
