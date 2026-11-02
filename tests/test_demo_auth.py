"""demo/auth.py ve giriş sayfası — şifre özeti, deneme sınırı, dosya, Streamlit giriş akışı (AppTest)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "demo")
sys.path.insert(0, DEMO)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from auth import (MAX_FAILS, Throttle, check_login, hash_password, load_roles, load_users,  # noqa: E402
                  save_users, verify_password)

FAST = 1000                                     # testte düşük iterasyon


def test_hash_and_verify():
    h = hash_password("dogru-sifre", iterations=FAST)
    assert h.startswith("pbkdf2_sha256$1000$") and "dogru-sifre" not in h
    assert verify_password("dogru-sifre", h) and not verify_password("yanlis", h)
    assert hash_password("dogru-sifre", iterations=FAST) != h                  # tuz her seferinde farklı
    assert not verify_password("x", "bozuk") and not verify_password("x", "md5$1$00$00")


def test_users_file_roundtrip(tmp_path):
    p = str(tmp_path / "y.toml")
    assert load_users(p) == {}
    save_users({"yonetici": hash_password("sifre123", iterations=FAST)}, p)
    assert list(load_users(p)) == ["yonetici"]
    with pytest.raises(ValueError):
        save_users({"Kötü Ad": "x"}, p)


def test_roles(tmp_path):
    p = str(tmp_path / "y.toml")
    h = hash_password("sifre123", iterations=FAST)
    save_users({"can": h}, p)                                                  # ilk hesap süper yönetici
    assert load_roles(p) == {"can": "super"}
    save_users({"can": h, "ayse": h}, p, roles={"can": "super", "ayse": "gorevli"})
    assert load_roles(p) == {"can": "super", "ayse": "gorevli"}
    save_users({"can": h, "ayse": h, "ali": h}, p)                             # rol verilmezse korunur / görevli
    assert load_roles(p) == {"can": "super", "ayse": "gorevli", "ali": "gorevli"}
    with pytest.raises(ValueError):                                            # son süper kaldırılamaz
        save_users({"ayse": h, "ali": h}, p, roles=load_roles(p))
    assert set(load_users(p)) == {"can", "ayse", "ali"}
    save_users({"can": h, "ayse.k": h}, p, roles={"can": "super", "ayse.k": "gorevli"})   # noktalı ad
    assert load_users(p) == {"can": h, "ayse.k": h} and load_roles(p)["ayse.k"] == "gorevli"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_login_and_throttle():
    users = {"yonetici": hash_password("sifre123", iterations=FAST)}
    clock = Clock()
    th = Throttle(clock=clock)
    assert check_login(" Yonetici ", "sifre123", users, th) == (True, "")
    assert check_login("yok", "sifre123", users, th) == (False, "Kullanıcı adı veya şifre hatalı.")
    for _ in range(MAX_FAILS):
        assert not check_login("yonetici", "yanlis", users, th)[0]
    ok, msg = check_login("yonetici", "sifre123", users, th)                  # doğru şifre de kilitli
    assert not ok and "saniye sonra" in msg
    clock.t += 61
    assert check_login("yonetici", "sifre123", users, th)[0]


def test_login_page_flow(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    p = tmp_path / "y.toml"
    monkeypatch.setenv("HUMAID_ADMINS_FILE", str(p))
    page = os.path.join(DEMO, "app_pages", "giris.py")

    at = AppTest.from_file(page, default_timeout=60).run()
    assert not at.exception and "set_admin_password.py" in at.info[0].value      # hesap yoksa yönerge

    save_users({"yonetici": hash_password("sifre123", iterations=FAST)}, str(p))
    at = AppTest.from_file(page, default_timeout=60).run()
    at.text_input[0].input("yonetici"); at.text_input[1].input("yanlis")
    at.button[0].click().run()
    assert at.error[0].value == "Kullanıcı adı veya şifre hatalı." and "admin" not in at.session_state
    at.text_input[1].input("sifre123")
    at.button[0].click().run()
    assert at.session_state.admin == "yonetici" and at.session_state.just_logged_in
