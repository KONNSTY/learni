"""Security-Header, Body-Limit, Rate-Limits (Token-Bucket, In-Memory; Redis-Variante bei REDIS_URL)."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import socket
import time
from collections import OrderedDict
from threading import Lock
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 6 * 1024 * 1024  # Audio-Turn (~30 s WAV 16 kHz mono ~ 1 MB als Base64 ~1.4 MB)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Cache-Control", "no-store")
                headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
                headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
            await send(message)

        length = Headers(scope=scope).get("content-length", "").lstrip("0")
        if length.isascii() and length.isdecimal() and (len(length) > len(str(MAX_BODY_BYTES)) or int(length) > MAX_BODY_BYTES):
            await JSONResponse({"detail": "payload too large"}, status_code=413)(scope, receive, send_with_headers)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_BODY_BYTES:
                    raise HTTPException(413, "payload too large")
            return message

        await self.app(scope, limited_receive, send_with_headers)


class RateLimiter:
    """Token-Bucket je (Schluessel, Bucket). `rate` Tokens pro Sekunde, `burst` Kapazitaet."""

    def __init__(self, clock=time.monotonic, max_keys: int = 50_000, idle_seconds: int = 600):
        self.clock = clock
        self.max_keys = max_keys
        self.idle_seconds = idle_seconds
        self._state: OrderedDict[tuple[str, str], tuple[float, float]] = OrderedDict()
        self._lock = Lock()

    def allow(self, key: str, bucket: str, rate: float, burst: int) -> bool:
        with self._lock:
            now = self.clock()
            cutoff = now - self.idle_seconds
            while self._state and next(iter(self._state.values()))[1] <= cutoff:
                self._state.popitem(last=False)
            identity = (key, bucket)
            previous = self._state.pop(identity, None)
            if previous is None and len(self._state) >= self.max_keys:
                return False
            tokens, last = previous or (float(burst), now)
            tokens = min(burst, tokens + (now - last) * rate)
            allowed = tokens >= 1
            self._state[identity] = (tokens - int(allowed), now)
            return allowed


class RedisRateLimiter:
    """Distributed fixed window with a local fallback if Redis is unavailable."""
    _INCREMENT = """
    local count = redis.call('INCR', KEYS[1])
    if count == 1 or redis.call('TTL', KEYS[1]) < 0 then
        redis.call('EXPIRE', KEYS[1], ARGV[1])
    end
    return count
    """

    def __init__(self, client, prefix: str = "learni:rl", fallback: RateLimiter | None = None):
        self.client, self.prefix, self.fallback = client, prefix, fallback or RateLimiter()

    def allow(self, key: str, bucket: str, rate: float, burst: int) -> bool:
        window = max(1, int(burst / max(rate, 0.001)))
        k = f"{self.prefix}:{bucket}:{hashlib.sha256(key.encode()).hexdigest()}"
        try:
            n = self.client.eval(self._INCREMENT, 1, k, window)
            return int(n) <= burst
        except Exception:  # noqa: BLE001 - jeder Redis-Fehler -> lokaler Fallback
            return self.fallback.allow(key, bucket, rate, burst)


LIMITS = {"voice": (0.2, 12), "exercise": (2.0, 30), "default": (5.0, 60), "webhook": (5.0, 30)}


def enforce(request: Request, user_key: str, bucket: str = "default") -> None:
    rate, burst = LIMITS[bucket]
    if not request.app.state.limiter.allow(user_key, bucket, rate, burst):
        raise HTTPException(429, "rate limit exceeded", headers={"Retry-After": "5"})


def safe_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def assert_public_https_url(url: str, resolve: bool = True) -> str:
    """SSRF-Schutz: nur https, kein privates/Loopback-Ziel."""
    p = urlparse(url)
    if p.scheme != "https" or not p.hostname:
        raise ValueError("only https URLs allowed")
    host = p.hostname
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        ips = []
        if resolve:
            try:
                ips = [ipaddress.ip_address(i[4][0]) for i in socket.getaddrinfo(host, p.port or 443)]
            except socket.gaierror as e:
                raise ValueError("host does not resolve") from e
    for ip in ips:
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ValueError("non-public address")
    if host in ("localhost",) or host.endswith(".internal") or host.endswith(".local"):
        raise ValueError("non-public host")
    return url
