"""Yönetici girişi (yerel demo): PBKDF2-SHA256 şifre özetleri, deneme sınırı.

Şifreler düz metin tutulmaz; `D:\\HumAID\\demo_data\\yoneticiler.toml` (repo dışında) dosyasında yalnızca tuzlu özetler
vardır. Kullanıcı eklemek / şifre değiştirmek için: `python scripts/set_admin_password.py` veya panelde
Yönetim → Görevliler (yalnızca süper yönetici). Roller: "super" (görevli ekler / kaldırır) ve "gorevli".
Gerçek bir dağıtımda bunun yerine kurumun kimlik sağlayıcısıyla (OIDC, st.login) giriş kullanılmalıdır.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_USERS_FILE = os.path.join(os.path.dirname(ROOT), "demo_data", "yoneticiler.toml")


def users_file() -> str:
    return os.environ.get("HUMAID_ADMINS_FILE") or DEFAULT_USERS_FILE
ITERATIONS = 600_000
MIN_PASSWORD = 8
MAX_FAILS, WINDOW, LOCK = 5, 300, 60          # 5 dk içinde 5 hatalı deneme → 60 sn kilit
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,32}$")
ROLES = {"super": "Süper yönetici", "gorevli": "Görevli"}


def hash_password(password: str, salt: bytes | None = None, iterations: int = ITERATIONS) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, it, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, AttributeError):
        return False


def load_users(path: str | None = None) -> dict:
    """{kullanıcı: özet}. Dosya yoksa boş."""
    path = path or users_file()
    if not os.path.exists(path):
        return {}
    import tomllib
    with open(path, "rb") as f:
        return {str(k): v for k, v in tomllib.load(f).get("yoneticiler", {}).items() if isinstance(v, str)}


def load_roles(path: str | None = None) -> dict:
    """{kullanıcı: "super" | "gorevli"}. Hiç süper yönetici tanımlı değilse (eski dosyalar) herkes süper sayılır,
    böylece ilk hesap sahibi görevli ekleyebilir."""
    path = path or users_file()
    users = load_users(path)
    raw = {}
    if os.path.exists(path):
        import tomllib
        with open(path, "rb") as f:
            raw = {str(k): str(v) for k, v in tomllib.load(f).get("roller", {}).items()}
    if "super" not in {raw.get(u) for u in users}:
        return {u: "super" for u in users}
    return {u: raw.get(u) if raw.get(u) in ROLES else "gorevli" for u in users}


def save_users(users: dict, path: str | None = None, roles: dict | None = None):
    """Hesapları yazar. roles verilmezse dosyadaki roller korunur; en az bir süper yönetici kalmalıdır."""
    path = path or users_file()
    if roles is None:                                 # betik / eski çağrılar: mevcut roller; hiç süper yoksa herkes
        roles = {u: r for u, r in load_roles(path).items() if u in users}
        if "super" not in roles.values():
            roles = {u: "super" for u in users}
    roles = {u: roles.get(u, "gorevli") for u in users}
    if users and "super" not in roles.values():
        raise ValueError("en az bir süper yönetici kalmalı")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["# Yönetici hesapları (yalnızca PBKDF2 özetleri). scripts/set_admin_password.py ile düzenleyin.",
             "[yoneticiler]"]
    for u, h in sorted(users.items()):
        if not USERNAME_RE.match(u) or '"' in h:
            raise ValueError(f"geçersiz kayıt: {u}")
        lines.append(f'"{u}" = "{h}"')                 # tırnaklı anahtar: "ayse.k" iç içe tabloya dönüşmesin
    lines += ["", "[roller]"] + [f'"{u}" = "{roles[u]}"' for u in sorted(users)]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)


class Throttle:
    """Kullanıcı adı başına hatalı deneme sınırı (süreç içi)."""

    def __init__(self, clock=time.monotonic):
        self.clock, self._fails, self._lock = clock, {}, threading.Lock()

    def locked_for(self, user: str) -> int:
        with self._lock:
            now = self.clock()
            fails = [t for t in self._fails.get(user, []) if now - t < WINDOW]
            self._fails[user] = fails
            if len(fails) >= MAX_FAILS and now - fails[-1] < LOCK:
                return int(LOCK - (now - fails[-1])) + 1
            return 0

    def fail(self, user: str):
        with self._lock:
            self._fails.setdefault(user, []).append(self.clock())

    def reset(self, user: str):
        with self._lock:
            self._fails.pop(user, None)


def check_login(username: str, password: str, users: dict, throttle: Throttle) -> tuple:
    """(başarılı_mı, mesaj). Kullanıcı yoksa da aynı süre harcanır ve aynı mesaj döner."""
    user = username.strip().lower()
    wait = throttle.locked_for(user)
    if wait:
        return False, f"Çok fazla hatalı deneme. {wait} saniye sonra tekrar deneyin."
    stored = users.get(user) or hash_password("yok", salt=b"\0" * 16)          # zamanlama farkı olmasın
    ok = verify_password(password, stored) and user in users
    if ok:
        throttle.reset(user)
        return True, ""
    throttle.fail(user)
    return False, "Kullanıcı adı veya şifre hatalı."
