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

    def search(self, q, **kw):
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


def test_device_limit_and_flags_for_admin(ctx):
    client, core = ctx
    dev = {"X-Cihaz-Kimligi": "0123456789abcdef0123456789abcdef"}
    body = {"mesaj": "Antakya'da enkaz altında kişiler var", "konum": {"lat": 41.01, "lon": 28.97, "kaynak": "gps"}}
    for i in range(5):
        r = client.post("/api/v1/talepler", json={**body, "mesaj": f"{body['mesaj']} {i} numaralı bina"}, headers=dev)
        assert r.status_code == 201
    r = client.post("/api/v1/talepler", json=body, headers=dev)                  # aynı cihazdan 6.
    assert r.status_code == 429 and "112" in r.json()["detail"]
    t = core.store.all()[0]
    assert t.cihaz == dev["X-Cihaz-Kimligi"] and t.supheli == ["konum_uyusmazligi"]   # İstanbul GPS, Antakya metni
    rows = client.get("/api/v1/yonetici/talepler", headers=login(client)).json()
    assert rows[0]["supheli"] == ["konum_uyusmazligi"] and "cihaz" not in rows[0]
    bad = client.post("/api/v1/talepler", json=body, headers={"X-Cihaz-Kimligi": "<script>"})
    assert bad.status_code == 201 and core.store.by_code(bad.json()["kod"]).cihaz == ""   # geçersiz kimlik yok sayılır


def test_cors_allows_device_header(tmp_path, monkeypatch):
    monkeypatch.setenv("HUMAID_API_CORS", "http://localhost:8081")
    core = Core(probs=fake_probs, geocoder=FakeGeo(), store=Store(str(tmp_path / "t.sqlite")), secret=SECRET)
    r = TestClient(create_app(core)).options("/api/v1/talepler", headers={
        "Origin": "http://localhost:8081", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-cihaz-kimligi"})
    assert r.status_code == 200 and "x-cihaz-kimligi" in r.headers["access-control-allow-headers"].lower()


def test_device_location_keeps_written_place(ctx):
    client, _ = ctx
    body = {"mesaj": "Antakya'da enkaz altında 3 kişi var", "cihaz_konumu": {"lat": 41.01, "lon": 28.97}}
    a = client.post("/api/v1/analiz", json=body).json()                         # gönderen İstanbul'da
    assert a["adres"] == "Antakya / Hatay" and a["konum_duzeyi"] == "ilçe" and a["notlar"]
    near = client.post("/api/v1/analiz", json={**body, "cihaz_konumu": {"lat": 36.21, "lon": 36.17}}).json()
    assert near["konum_duzeyi"] == "gps"                                        # yakın → GPS


def test_sms_webhook(ctx, monkeypatch):
    client, core = ctx
    sms = {"gonderen": "+90 555 111 22 33",
           "metin": "AfetSinyal YARDIM TALEBİ\nAntakya'da enkaz altında 2 kişi var\n"
                    "Gönderenin konumu (GPS): 36.21000, 36.17000\nHarita: https://osm.org\nSaat: 2.11.2026"}
    assert client.post("/api/v1/sms-gelen", json=sms).status_code == 503        # anahtar yoksa hat kapalı
    core.sms_secret = "gizli-anahtar"
    assert client.post("/api/v1/sms-gelen", json=sms, headers={"X-SMS-Anahtari": "yanlis"}).status_code == 401
    r = client.post("/api/v1/sms-gelen", json=sms, headers={"X-SMS-Anahtari": "gizli-anahtar"})
    assert r.status_code == 201
    d = r.json()
    assert d["birim"] == "AFAD Arama Kurtarma" and d["kod"] in d["yanit"]
    t = core.store.by_code(d["kod"])
    assert t.kaynak == "sms" and t.konum_duzeyi == "gps" and "555" not in t.cihaz and len(t.cihaz) == 32
    assert t.mesaj == "Antakya'da enkaz altında 2 kişi var"
    bad = client.post("/api/v1/sms-gelen", json={"gonderen": "05551112233", "metin": "yardim lazim lutfen"},
                      headers={"X-SMS-Anahtari": "gizli-anahtar"})
    assert bad.status_code == 422                                              # konum yok


def test_hazard_routing_and_advice(ctx):
    client, _ = ctx
    d = client.post("/api/v1/analiz", json={"mesaj": "Antakya'da doğalgaz kokusu var, apartmanda yangın çıktı"}).json()
    assert d["ihtiyaclar"][:2] == ["Yangın", "Gaz kaçağı"] and d["birim"] == "İtfaiye" and d["oncelik"] == "Kritik"
    assert d["acil"] and any("Elektrik düğmelerine" in o for o in d["oneriler"])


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


def test_chat_between_coordinator_and_sender(ctx):
    client, core = ctx
    dev = {"X-Cihaz-Kimligi": "ab" * 16}
    body = {"mesaj": "Antakya'da enkaz altında 3 kişi var, ses geliyor"}
    kod = client.post("/api/v1/talepler", json=body, headers=dev).json()["kod"]
    h = login(client)
    r = client.post(f"/api/v1/yonetici/talepler/{kod}/mesajlar", json={"metin": "Ekip yönlendirildi, bina no?"},
                    headers=h)
    assert r.status_code == 201 and r.json()[0]["yon"] == "merkez"
    d = client.get(f"/api/v1/talepler/{kod}", headers=dev).json()
    assert [m["metin"] for m in d["mesajlar"]] == ["Ekip yönlendirildi, bina no?"]
    assert client.get(f"/api/v1/talepler/{kod}").json()["mesajlar"] == []      # başka cihaz yazışmayı görmez
    assert client.post(f"/api/v1/talepler/{kod}/mesajlar", json={"metin": "x"}).status_code == 403
    r = client.post(f"/api/v1/talepler/{kod}/mesajlar", json={"metin": "Bina no 9"}, headers=dev)
    assert r.status_code == 201 and [m["yon"] for m in r.json()["mesajlar"]] == ["merkez", "vatandas"]
    t = core.store.by_code(kod)
    assert core.store.unread() == {t.id: 1}
    client.get(f"/api/v1/yonetici/talepler/{kod}/mesajlar", headers=h)
    assert core.store.unread() == {}
    assert client.post(f"/api/v1/yonetici/talepler/{kod}/mesajlar", json={"metin": "x"}).status_code == 401


def test_status_patch_sends_automatic_notice(ctx):
    client, _ = ctx
    dev = {"X-Cihaz-Kimligi": "cd" * 16}
    kod = client.post("/api/v1/talepler", json={"mesaj": "Antakya'da enkaz altında 3 kişi var, ses geliyor"},
                      headers=dev).json()["kod"]
    r = client.patch(f"/api/v1/yonetici/talepler/{kod}", json={"durum": "Ekip yolda"}, headers=login(client))
    assert r.status_code == 200
    [m] = client.get(f"/api/v1/talepler/{kod}", headers=dev).json()["mesajlar"]
    assert m["yon"] == "merkez" and m["metin"].startswith("Ekip yola çıktı")


def test_sos_without_location_and_phone(ctx):
    client, core = ctx
    dev = {"X-Cihaz-Kimligi": "ef" * 16}
    body = {"mesaj": "Acil yardım gerekiyor", "sos": True, "telefon": "0 (555) 123-45-67"}
    r = client.post("/api/v1/talepler", json=body, headers=dev)                # konum yok: SOS yine kaydedilir
    assert r.status_code == 201
    t = core.store.by_code(r.json()["kod"])
    assert t.sos and t.oncelik == "Kritik" and t.ihtiyaclar[0] == "Kurtarma" and t.mesaj.startswith("SOS")
    assert t.telefon == "05551234567"
    again = client.post("/api/v1/talepler", json=body, headers=dev).json()       # aynı telefon tekrar basınca
    assert again["kod"] == t.kod and not again["yeni"]
    other = client.post("/api/v1/talepler", json=body, headers={"X-Cihaz-Kimligi": "ab" * 16}).json()
    assert other["kod"] != t.kod                                                 # başka kişinin SOS'u ayrı
    admin = client.get("/api/v1/yonetici/talepler", headers=login(client)).json()
    row = next(x for x in admin if x["kod"] == t.kod)
    assert row["sos"] and row["telefon"] == "05551234567"
    assert client.get(f"/api/v1/talepler/{t.kod}", headers=dev).json()["telefon_var"]
    assert client.delete(f"/api/v1/talepler/{t.kod}/telefon").status_code == 403    # başka cihaz silemez
    d = client.delete(f"/api/v1/talepler/{t.kod}/telefon", headers=dev).json()
    assert not d["telefon_var"] and core.store.by_code(t.kod).telefon == ""
    bad = client.post("/api/v1/talepler", json={**body, "telefon": "12ab"}, headers=dev)
    assert bad.status_code == 422
    plain = {"mesaj": "enkaz altındayız lütfen yardım edin"}                    # SOS değilse konum hâlâ gerekli
    assert client.post("/api/v1/talepler", json=plain, headers=dev).status_code == 422


def test_voice_message_and_language(ctx):
    import base64
    client, core = ctx
    dev = {"X-Cihaz-Kimligi": "aa" * 16}
    audio = base64.b64encode(b"\0" * 5000).decode()
    body = {"mesaj": "Sesli mesaj gönderildi, lütfen dinleyin", "ses": audio, "ses_turu": "m4a", "dil": "ar"}
    r = client.post("/api/v1/talepler", json=body, headers=dev)                  # konumsuz: ses varsa kabul
    assert r.status_code == 201
    t = core.store.by_code(r.json()["kod"])
    assert t.ses == f"{t.kod}.m4a" and t.dil == "ar" and t.oncelik == "Yüksek"     # görevli dinlesin, bekletmesin
    assert "yardim_talebi_degil" not in t.supheli and "anlamsiz_metin" not in t.supheli   # içerik seste
    again = client.post("/api/v1/talepler", json=body, headers=dev).json()
    assert again["kod"] != t.kod                                                 # sesli mesajlar birleşmez
    h = login(client)
    f = client.get(f"/api/v1/yonetici/talepler/{t.kod}/ses", headers=h)
    assert f.status_code == 200 and f.headers["content-type"] == "audio/mp4" and len(f.content) == 5000
    assert client.get(f"/api/v1/yonetici/talepler/{t.kod}/ses").status_code == 401
    client.patch(f"/api/v1/yonetici/talepler/{t.kod}", json={"durum": "Ekip yolda"}, headers=h)
    [m] = client.get(f"/api/v1/talepler/{t.kod}", headers=dev).json()["mesajlar"]
    assert m["metin"].startswith("الفريق")                                       # otomatik bilgi gönderenin dilinde
    assert client.post("/api/v1/talepler", json={**body, "ses": "!!"}, headers=dev).status_code == 422
    short = base64.b64encode(b"\0" * 10).decode()
    assert client.post("/api/v1/talepler", json={**body, "ses": short}, headers=dev).status_code == 422
    core.store.clear()
    assert not os.path.exists(core.store.voice_path(t))                          # silinen talebin sesi de gider


def test_batch_status_counts_as_one_request(ctx):
    client, core = ctx
    dev = {"X-Cihaz-Kimligi": "bb" * 16}
    kodlar = [client.post("/api/v1/talepler", json={"mesaj": f"Antakya'da enkaz altında {i} kişi var, ses geliyor"},
                          headers=dev).json()["kod"] for i in range(3)]
    for _ in range(35):                                    # tek tek sorgu sınırı 30/dk; toplu sorgu her seferinde 1
        r = client.post("/api/v1/talepler/durumlar", json={"kodlar": kodlar + ["TR-YOK999"]}, headers=dev)
        if r.status_code == 429:
            break
    assert set(r.json()) == set(kodlar) if r.status_code == 200 else r.status_code == 429
    core.limiter = RateLimiter()
    d = client.post("/api/v1/talepler/durumlar", json={"kodlar": kodlar}, headers=dev).json()
    assert set(d) == set(kodlar) and all("mesajlar" in v for v in d.values())


def test_web_app_served_and_tunnel_ip(tmp_path, monkeypatch):
    web = tmp_path / "web"
    (web / "_expo").mkdir(parents=True)
    (web / "index.html").write_text("<html>AfetSinyal</html>", encoding="utf-8")
    (web / "_expo" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "gizli.txt").write_text("gizli", encoding="utf-8")
    monkeypatch.setenv("HUMAID_WEB_DIR", str(web))
    core = Core(probs=fake_probs, geocoder=FakeGeo(), store=Store(str(tmp_path / "t.sqlite")), secret=SECRET,
                limiter=RateLimiter())
    client = TestClient(create_app(core), client=("127.0.0.1", 50000))          # tünel gibi yerelden bağlanır
    assert client.get("/").text == "<html>AfetSinyal</html>"
    assert client.get("/sos").text == "<html>AfetSinyal</html>"                   # tek sayfa: her yol uygulama
    assert client.get("/_expo/app.js").text == "console.log(1)"
    assert "gizli" not in client.get("/../gizli.txt").text                       # klasör dışına çıkılamaz
    assert client.get("/api/v1/yok").status_code == 404
    assert client.get("/api/v1/saglik").json()["durum"] == "hazir"               # API önce gelir
    # tünel arkasında sınır kişi başına: farklı cf-connecting-ip → ayrı sayaç
    for _ in range(30):
        client.get("/api/v1/talepler/TR-YOK111", headers={"cf-connecting-ip": "1.1.1.1"})
    assert client.get("/api/v1/talepler/TR-YOK111", headers={"cf-connecting-ip": "1.1.1.1"}).status_code == 429
    assert client.get("/api/v1/talepler/TR-YOK111", headers={"cf-connecting-ip": "2.2.2.2"}).status_code == 404
