"""api/ — sahte model, sahte adres arayıcı, geçici SQLite ile (ağ ve gerçek model yok)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient  # noqa: E402

from api.main import Core, create_app  # noqa: E402
from api.security import RateLimiter, make_token, read_token  # noqa: E402
from auth import Throttle, hash_password  # noqa: E402
from geocode import Place  # noqa: E402
from store import Store  # noqa: E402

LABELS = ["Alakasiz", "Barinma", "Elektronik", "Giysi", "Kurtarma", "Lojistik", "Saglik", "Su", "Yagma", "Yemek"]
SECRET = b"test-secret"


def fake_probs(texts):
    out = []
    for t in texts:
        p = {k: 0.01 for k in LABELS}
        low = t.lower()
        if "enkaz" in low:
            p["Kurtarma"] = 0.97
        elif "insülin" in low:
            p["Saglik"] = 0.93
        elif "su " in low or "yemek" in low:
            p["Su"], p["Yemek"] = 0.8, 0.7
        else:
            p["Alakasiz"] = 0.95
        out.append(p)
    return out


class FakeGeo:
    known = {"Antakya, Hatay": (36.20, 36.16), "Defne, Hatay": (36.19, 36.15), "Kırıkhan, Hatay": (36.50, 36.36)}

    def __init__(self):
        self.calls = []

    def search(self, q):
        self.calls.append(q)
        hit = self.known.get(q)
        return Place(name=q, lat=hit[0], lon=hit[1], display_name=q) if hit else None

    def reverse(self, lat, lon):
        self.calls.append(("reverse", lat, lon))
        return Place(name="", lat=lat, lon=lon, display_name="…",
                     address={"suburb": "Sümerler Mahallesi", "town": "Defne", "province": "Hatay"})


@pytest.fixture
def ctx(tmp_path):
    core = Core(probs=fake_probs, geocoder=FakeGeo(), store=Store(str(tmp_path / "t.sqlite")),
                users=lambda: {"yonetici": hash_password("sifre123", iterations=1000)}, secret=SECRET,
                throttle=Throttle(), limiter=RateLimiter())
    return TestClient(create_app(core)), core


def login(client):
    r = client.post("/api/v1/yonetici/giris", json={"kullanici": "yonetici", "sifre": "sifre123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['jeton']}"}


def test_health(ctx):
    client, _ = ctx
    assert client.get("/api/v1/saglik").json()["durum"] == "hazir"


def test_analyze_does_not_store(ctx):
    client, core = ctx
    r = client.post("/api/v1/analiz", json={"mesaj": "Antakya'da enkaz altında 3 kişi var, ses geliyor"})
    assert r.status_code == 200
    d = r.json()
    assert d["ihtiyaclar"] == ["Kurtarma"] and d["oncelik"] == "Kritik" and d["birim"] == "AFAD Arama Kurtarma"
    assert d["adres"] == "Antakya / Hatay" and d["konum_duzeyi"] == "ilçe" and d["uyarilar"] == ["konum_kaba"]
    assert "Antakya / Hatay" in d["ozet"] and core.store.all() == []


def test_gps_pin_and_create(ctx):
    client, core = ctx
    body = {"mesaj": "annem diyabet hastası, insülin bitti", "konum": {"lat": 36.1889, "lon": 36.1561, "kaynak": "gps"}}
    a = client.post("/api/v1/analiz", json=body).json()
    assert a["adres"] == "Sümerler Mah., Defne / Hatay" and a["konum_kesin"] and a["uyarilar"] == []
    r = client.post("/api/v1/talepler", json=body)
    assert r.status_code == 201
    t = r.json()
    assert t["kod"].startswith("TR-") and len(t["kod"]) == 9 and t["yeni"] and t["birim"] == "112 Acil Sağlık"
    stored = core.store.by_code(t["kod"])
    assert stored.kaynak == "mobil" and stored.konum_duzeyi == "gps" and (stored.il, stored.ilce) == ("Hatay", "Defne")
    again = client.post("/api/v1/talepler", json=body).json()                 # aynı mesaj → aynı talep
    assert again["kod"] == t["kod"] and not again["yeni"] and again["bildirim"] == 2


def test_location_required_and_manual_address(ctx):
    client, _ = ctx
    body = {"mesaj": "enkaz altındayız lütfen yardım edin"}
    assert client.post("/api/v1/analiz", json=body).json()["uyarilar"] == ["konum_bulunamadi"]
    assert client.post("/api/v1/talepler", json=body).status_code == 422
    body["adres"] = {"il": "Hatay", "ilce": "Kırıkhan", "detay": "Fevzi Çakmak Mah."}
    r = client.post("/api/v1/talepler", json=body)
    assert r.status_code == 201 and r.json()["adres"] == "Fevzi Çakmak Mah., Kırıkhan / Hatay"


@pytest.mark.parametrize("body", [
    {"mesaj": "kısa"},
    {"mesaj": "          a          "},
    {"mesaj": "x" * 601},
    {"mesaj": "Antakya'da enkaz altında", "konum": {"lat": 51.5, "lon": -0.1}},     # Türkiye dışı
    {"mesaj": "Antakya'da enkaz altında", "adres": {"il": "Atlantis"}},
])
def test_validation(ctx, body):
    assert ctx[0].post("/api/v1/talepler", json=body).status_code == 422


def test_public_status_hides_message(ctx):
    client, _ = ctx
    kod = client.post("/api/v1/talepler", json={"mesaj": "Antakya'da enkaz altında 3 kişi var"}).json()["kod"]
    r = client.get(f"/api/v1/talepler/{kod.lower()}")
    assert r.status_code == 200 and r.json()["durum"] == "Yeni" and "mesaj" not in r.json()
    assert client.get("/api/v1/talepler/TR-AAAAAA").status_code == 404
    assert client.get("/api/v1/talepler/" + "X" * 40).status_code == 404


def test_admin_requires_token(ctx):
    client, _ = ctx
    assert client.get("/api/v1/yonetici/talepler").status_code == 401
    assert client.get("/api/v1/yonetici/talepler", headers={"Authorization": "Bearer bozuk.jeton"}).status_code == 401
    forged = make_token("yonetici", b"baska-anahtar")
    assert client.get("/api/v1/yonetici/talepler", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    gone = make_token("silinmis", SECRET)                                       # imza doğru ama kullanıcı yok
    assert client.get("/api/v1/yonetici/talepler", headers={"Authorization": f"Bearer {gone}"}).status_code == 401
    bad = client.post("/api/v1/yonetici/giris", json={"kullanici": "yonetici", "sifre": "yanlis"})
    assert bad.status_code == 401 and bad.json()["detail"] == "Kullanıcı adı veya şifre hatalı."


def test_admin_list_order_and_status(ctx):
    client, _ = ctx
    h = login(client)
    k1 = client.post("/api/v1/talepler", json={"mesaj": "Defne'de su ve yemek lazım, çocuklar aç"}).json()["kod"]
    k2 = client.post("/api/v1/talepler", json={"mesaj": "Antakya'da enkaz altında 3 kişi var"}).json()["kod"]
    rows = client.get("/api/v1/yonetici/talepler", headers=h).json()
    assert [r["kod"] for r in rows] == [k2, k1] and rows[0]["mesaj"].startswith("Antakya")    # Kritik önce
    r = client.patch(f"/api/v1/yonetici/talepler/{k2}", json={"durum": "Çözüldü"}, headers=h)
    assert r.status_code == 200 and r.json()["durum"] == "Çözüldü"
    assert [r["kod"] for r in client.get("/api/v1/yonetici/talepler", headers=h).json()] == [k1]
    assert len(client.get("/api/v1/yonetici/talepler?sadece_acik=false", headers=h).json()) == 2
    assert client.patch(f"/api/v1/yonetici/talepler/{k1}", json={"durum": "Uçtu"}, headers=h).status_code == 422
    assert client.get(f"/api/v1/talepler/{k2}").json()["durum"] == "Çözüldü"   # vatandaş da görür


def test_rate_limit(ctx):
    client, _ = ctx
    codes = [client.get("/api/v1/talepler/TR-AAAAAA").status_code for _ in range(31)]
    assert codes[:30] == [404] * 30 and codes[30] == 429


def test_model_loading_returns_503(tmp_path):
    core = Core(probs=fake_probs, geocoder=FakeGeo(), store=Store(str(tmp_path / "t.sqlite")), secret=SECRET,
                ready=lambda: False)
    client = TestClient(create_app(core))
    assert client.get("/api/v1/saglik").json()["durum"] == "model_yukleniyor"
    r = client.post("/api/v1/analiz", json={"mesaj": "Antakya'da enkaz altında"})
    assert r.status_code == 503 and r.headers["retry-after"] == "10"


def test_token_expiry():
    tok = make_token("yonetici", SECRET, ttl=60, now=1000)
    assert read_token(tok, SECRET, now=1059) == "yonetici" and read_token(tok, SECRET, now=1061) is None
    payload, sig = tok.split(".")
    assert read_token(payload + "x." + sig, SECRET, now=1000) is None                # yük değiştirilmiş
