"""Yönetici oturum jetonu (HMAC-SHA256 imzalı, süreli) ve IP başına istek sınırı.

Jeton biçimi: base64url(JSON yük) "." base64url(imza). Yük: {"sub": kullanıcı, "exp": unix zamanı}. Gizli anahtar
HUMAID_API_SECRET ortam değişkeninden ya da ilk çalıştırmada üretilen `D:\\HumAID\\demo_data\\api_secret.key`
dosyasından okunur (repo dışında). Bağımlılık eklememek için PyJWT yerine standart kütüphane kullanılır.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRET_FILE = os.path.join(os.path.dirname(ROOT), "demo_data", "api_secret.key")
TOKEN_TTL = 8 * 3600


def load_secret(path: str = SECRET_FILE) -> bytes:
    env = os.environ.get("HUMAID_API_SECRET")
    if env:
        return env.encode("utf-8")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="ascii") as f:
            f.write(secrets.token_hex(32))
    with open(path, encoding="ascii") as f:
        return f.read().strip().encode("ascii")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(user: str, secret: bytes, ttl: int = TOKEN_TTL, now: float | None = None) -> str:
    payload = _b64(json.dumps({"sub": user, "exp": int((now or time.time()) + ttl)}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret, payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str, secret: bytes, now: float | None = None) -> str | None:
    """Geçerliyse kullanıcı adı, değilse None (imza bozuk, süresi dolmuş, biçim hatalı)."""
    try:
        payload, sig = token.split(".")
        good = _b64(hmac.new(secret, payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(_unb64(payload))
        if int(data["exp"]) < (now or time.time()):
            return None
        return str(data["sub"])
    except (ValueError, KeyError, TypeError):
        return None


class RateLimiter:
    """Kayan pencere: anahtar (ör. "talep:1.2.3.4") başına `limit` istek / `window` sn."""

    def __init__(self, clock=time.monotonic):
        self.clock, self._hits, self._lock = clock, {}, threading.Lock()

    def allow(self, key: str, limit: int, window: float) -> bool:
        with self._lock:
            now = self.clock()
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True
