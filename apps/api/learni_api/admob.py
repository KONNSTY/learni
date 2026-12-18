"""AdMob reward tickets and callback verification."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl
from uuid import UUID, uuid4

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from .auth import valid_uid

KEYS_URL = "https://www.gstatic.com/admob/reward/verifier-keys.json"
URLSAFE = re.compile(r"[A-Za-z0-9_-]+")


def _unb64(value: str) -> bytes:
    if not URLSAFE.fullmatch(value):
        raise ValueError("invalid base64")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


@dataclass(frozen=True)
class RewardTicket:
    uid: str
    language: str
    nonce: str
    expires_at: int


class AdMobRewards:
    def __init__(self, secret: str, units: frozenset[str], client: httpx.Client | None = None) -> None:
        self.cipher = Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"admob:v1:{secret}".encode()).digest()))
        self.units = units
        self.client = client
        self._keys: dict[int, ec.EllipticCurvePublicKey] = {}
        self._keys_at: float | None = None

    def ticket(self, uid: str, language: str) -> str:
        payload = json.dumps([uid, language, str(uuid4()), int(time.time()) + 1200], separators=(",", ":")).encode()
        return self.cipher.encrypt(payload).decode().rstrip("=")

    def authenticate_ticket(self, value: str, at: float | None = None) -> RewardTicket:
        try:
            if len(value) > 800 or not URLSAFE.fullmatch(value):
                raise ValueError("invalid ticket encoding")
            uid, language, nonce, expires_at = json.loads(self.cipher.decrypt(value + "=" * (-len(value) % 4)))
            if not valid_uid(uid) or type(expires_at) is not int or (time.time() if at is None else at) > expires_at:
                raise ValueError("invalid ticket")
            return RewardTicket(uid, language, str(UUID(nonce)), expires_at)
        except (ValueError, TypeError, binascii.Error, AttributeError, InvalidToken):
            raise HTTPException(400, "invalid reward ticket") from None

    def _key(self, key_id: int) -> ec.EllipticCurvePublicKey | None:
        now = time.monotonic()
        age = float("inf") if self._keys_at is None else now - self._keys_at
        if age >= 3600 or (key_id not in self._keys and age >= 300):
            try:
                request = self.client.get if self.client else httpx.get
                response = request(KEYS_URL, timeout=4, follow_redirects=False)
                response.raise_for_status()
                keys = {}
                for entry in response.json()["keys"]:
                    key = serialization.load_pem_public_key(entry["pem"].encode())
                    if isinstance(key, ec.EllipticCurvePublicKey):
                        keys[int(entry["keyId"])] = key
                self._keys, self._keys_at = keys, now
            except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
                raise HTTPException(503, "reward verification temporarily unavailable") from None
        return self._keys.get(key_id)

    def verify_callback(self, query: bytes) -> tuple[RewardTicket, str]:
        try:
            if len(query) > 4096:
                raise ValueError("oversized query")
            signed, signature_field, key_field = query.rsplit(b"&", 2)
            if not signature_field.startswith(b"signature=") or not key_field.startswith(b"key_id="):
                raise ValueError("invalid signature fields")
            pairs = parse_qsl(signed.decode("ascii"), strict_parsing=True, max_num_fields=20)
            params = dict(pairs)
            if len(pairs) != len(params) or {"signature", "key_id"} & params.keys():
                raise ValueError("duplicate query fields")
            if params["ad_unit"] not in self.units or int(params["reward_amount"]) != 1:
                raise ValueError("unconfigured reward")
            event_time = int(params["timestamp"]) / 1000
            if not time.time() - 86400 <= event_time <= time.time() + 60:
                raise ValueError("callback outside validity window")
            ticket = self.authenticate_ticket(params["custom_data"], event_time)
            transaction = params["transaction_id"]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", transaction):
                raise ValueError("invalid transaction ID")
            key = self._key(int(key_field.removeprefix(b"key_id=")))
            if key is None:
                raise ValueError("unknown verification key")
            key.verify(_unb64(signature_field.removeprefix(b"signature=").decode("ascii")), signed, ec.ECDSA(hashes.SHA256()))
        except (ValueError, KeyError, OverflowError, UnicodeError, binascii.Error, InvalidSignature):
            raise HTTPException(400, "invalid reward callback") from None
        return ticket, transaction
