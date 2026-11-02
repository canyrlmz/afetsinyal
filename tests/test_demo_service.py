"""demo/routing.py, store.py, service.py — yönlendirme, kayıt, tekrar birleştirme, uçtan uca akış (model/ağ yok)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

from geocode import GeocodeError, Place  # noqa: E402
from routing import route, summary  # noqa: E402
from service import analyze, apply_pin, submit  # noqa: E402
from store import Store  # noqa: E402
from tr import Address  # noqa: E402

LABELS = ["Alakasiz", "Barinma", "Elektronik", "Giysi", "Kurtarma", "Lojistik", "Saglik", "Su", "Yagma", "Yemek"]


def probs(**kw):
    return {k: kw.get(k, 0.01) for k in LABELS}


class FakeGeo:
    def __init__(self, known=None, fail=False):
        self.known, self.fail, self.calls = known or {}, fail, []

    def search(self, q):
        self.calls.append(q)
        if self.fail:
            raise GeocodeError("offline")
        hit = self.known.get(q)
        return Place(name=q, lat=hit[0], lon=hit[1], display_name=q) if hit else None


def test_route_priorities():
    r = route(["Su", "Kurtarma", "Gıda"], urgent=True)
    assert (r.priority, r.unit, r.phone) == ("Kritik", "AFAD Arama Kurtarma", "112")
    assert r.other_units == ["Kızılay"]                                   # su + gıda → tek Kızılay
    assert route(["Güvenlik (yağma)"], True).unit == "Emniyet / Jandarma"
    assert route(["Barınma", "Giysi"], True).other_units == ["Kızılay"]
    r = route(["Kurtarma"], urgent=False)                                  # model emin değil
    assert (r.priority, r.unit) == ("İncelenecek", "Koordinasyon merkezi")
    assert route([], True).priority == "İncelenecek"


def test_summary_sentence():
    assert summary(["Kurtarma"], "Antakya / Hatay") == \
        "Antakya / Hatay konumunda enkaz / mahsur kalma (arama kurtarma) ihtiyacı olan biri var."
    assert "Konumu belirsiz" in summary([], "")


def test_analyze_uses_most_detailed_found_level():
    geo = FakeGeo({"Antakya, Hatay": (36.2, 36.16)})                       # mahalle OSM'de yok → ilçe
    a = analyze("Antakya Cumhuriyet Mahallesi enkaz altında ses var", probs(Kurtarma=0.97), geo)
    assert a.urgent and a.needs == ["Kurtarma"] and a.route.unit == "AFAD Arama Kurtarma"
    assert (a.lat, a.lon, a.level) == (36.2, 36.16, "ilçe")
    assert geo.calls == ["Cumhuriyet Mahallesi, Antakya, Hatay", "Cumhuriyet, Antakya, Hatay", "Antakya, Hatay"]
    assert a.place == "Cumhuriyet Mah., Antakya / Hatay" and "Antakya / Hatay" in a.summary


def test_analyze_without_location_and_offline():
    a = analyze("enkaz altındayız yardım edin", probs(Kurtarma=0.9), FakeGeo())
    assert not a.address and a.lat is None and a.level == "" and a.place == ""
    b = analyze("Defne'de insülin lazım", probs(Saglik=0.9), FakeGeo(fail=True))
    assert b.geocode_error == "offline" and b.lat is None and b.address.ilce == "Defne"


def test_user_corrected_address():
    geo = FakeGeo({"Kırıkhan, Hatay": (36.5, 36.36)})
    a = analyze("annemin ilaçları bitti", probs(Saglik=0.9), geo, address=Address(il="Hatay", ilce="Kırıkhan"))
    assert a.level == "ilçe" and a.place == "Kırıkhan / Hatay"


def test_wrong_street_is_rejected():
    class Geo(FakeGeo):
        def search(self, q):
            self.calls.append(q)
            if q.startswith("5. Sokak"):                                       # Nominatim benzer adlı başka sokak
                return Place(name=q, lat=1.0, lon=1.0, display_name="5.İpek Sokak, Cumhuriyet Mahallesi, Antakya")
            if q.startswith("Cumhuriyet Mahallesi"):
                return Place(name=q, lat=36.2, lon=36.15, display_name="Cumhuriyet Mahallesi, Antakya")
            return None
    a = analyze("Antakya Cumhuriyet Mahallesi 5. Sokak enkaz", probs(Kurtarma=0.9), Geo())
    assert (a.lat, a.level) == (36.2, "mahalle")


def test_pin_overrides_text_address():
    class Geo(FakeGeo):
        def reverse(self, lat, lon):
            return Place(name="", lat=lat, lon=lon, display_name="…",
                         address={"suburb": "Barış Mahallesi", "road": "Bağlar Sokak", "town": "Safranbolu",
                                  "province": "Karabük"})
    a = analyze("sel baskını yemek lazım", probs(Yemek=0.9), Geo())
    assert a.place == "" and a.lat is None and not a.exact
    apply_pin(a, 41.2466, 32.6856, "harita", Geo())
    assert a.place == "Barış Mah., Bağlar Sokak, Safranbolu / Karabük" and a.exact and a.level == "harita"
    assert (a.address.il, a.address.ilce) == ("Karabük", "Safranbolu")          # metinde yoktu → ters aramadan
    b = apply_pin(analyze("x y z w q", probs(), None), 40.0, 30.0, "gps", None)  # ağ yoksa koordinat yazılır
    assert b.place == "40.00000, 30.00000" and b.level == "gps"


def test_store_submit_dedupe_status(tmp_path):
    s = Store(str(tmp_path / "t.sqlite"))
    geo = FakeGeo({"Antakya, Hatay": (36.2, 36.16)})
    a = analyze("Antakya'da enkaz altında 3 kişi var", probs(Kurtarma=0.97), geo)
    t1, new1 = submit(s, a, zaman=100.0)
    t2, new2 = submit(s, analyze("@ekip ANTAKYA'DA enkaz altında 3 kişi var!!", probs(Kurtarma=0.97), geo))
    assert new1 and not new2 and t2.kod == t1.kod and t2.bildirim == 2   # aynı talep, iki bildirim
    assert t1.kod.startswith("TR-") and t1.durum == "Yeni" and t1.ihtiyaclar == ["Kurtarma"]
    assert s.by_code(t1.kod.lower()).id == t1.id and s.by_code("TR-0000") is None
    s.set_status(t1.id, "Çözüldü")
    with pytest.raises(ValueError):
        s.set_status(t1.id, "Bilinmeyen")
    t3, new3 = submit(s, a)                                                 # çözüldükten sonra yeni talep açılır
    assert new3 and t3.id != t1.id and s.max_id() == t3.id and len(s.all()) == 2
    s.clear(kaynak="örnek"); assert len(s.all()) == 2
    s.clear(); assert s.all() == [] and s.max_id() == 0
