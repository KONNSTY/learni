"""Lokale Passwort-Authentifizierung (nur Dev/Test, ohne Supabase).

Accounts werden in einer JSON-Datei gespeichert; Passwoerter als PBKDF2-HMAC-SHA256
mit zufaelligem Salt. Es werden keine echten JWTs ausgestellt, sondern `dev:<user_id>`-Tokens,
die `auth.verify_token` im Dev-Modus bereits akzeptiert.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import uuid
from pathlib import Path

from .service import DomainError

_ITERATIONS = 200_000


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS).hex()


class LocalAuthStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def _load(self) -> dict[str, dict]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _save(self, data: dict[str, dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    @staticmethod
    def _norm(email: str) -> str:
        return email.strip().lower()

    def register(self, email: str, password: str) -> str:
        email = self._norm(email)
        with self._lock:
            data = self._load()
            if email in data:
                raise DomainError(409, "email_taken")
            salt = secrets.token_bytes(16)
            user_id = str(uuid.uuid4())
            data[email] = {"user_id": user_id, "salt": salt.hex(), "hash": _hash(password, salt)}
            self._save(data)
            return user_id

    def authenticate(self, email: str, password: str) -> str | None:
        email = self._norm(email)
        with self._lock:
            row = self._load().get(email)
        if not row:
            return None
        salt = bytes.fromhex(row["salt"])
        if not hmac.compare_digest(_hash(password, salt), row["hash"]):
            return None
        return row["user_id"]

    def remove(self, user_id: str) -> None:
        with self._lock:
            data = self._load()
            kept = {e: r for e, r in data.items() if r.get("user_id") != user_id}
            if len(kept) != len(data):
                self._save(kept)
