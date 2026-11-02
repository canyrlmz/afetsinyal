"""demo/geocode.py — sahte Nominatim ile (ağ yok): bölgeyle sınırlı arama, önbellek, hız sınırı, hata."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))

from geocode import GeocodeError, Geocoder  # noqa: E402

HOUSTON = {"lat": "29.76", "lon": "-95.37", "display_name": "Houston, Texas, USA",
           "boundingbox": ["29.52", "30.11", "-95.91", "-95.01"]}
MEYERLAND = {"lat": "29.69", "lon": "-95.46", "display_name": "Meyerland, Houston"}


class FakeServer:
    def __init__(self):
        self.calls = []

    def __call__(self, params, endpoint="search"):
        self.calls.append(params)
        if endpoint == "reverse":
            return {"lat": str(params["lat"]), "lon": str(params["lon"]), "display_name": "Barış, Safranbolu",
                    "address": {"neighbourhood": "Barış", "town": "Safranbolu", "province": "Karabük"}}
        q = params["q"]
        if q.startswith("Houston"):
            return [HOUSTON]
        if q == "Meyerland" and params.get("bounded") == 1:
            return [MEYERLAND]
        return []


class Clock:
    def __init__(self):
        self.t, self.slept = 0.0, []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s); self.t += s


def make(tmp_path, fetch=None):
    clock = Clock()
    g = Geocoder(cache_path=str(tmp_path / "geo.json"), fetch=fetch or FakeServer(), sleep=clock.sleep, clock=clock)
    return g, clock


def test_region_and_bounded_place(tmp_path):
    g, _ = make(tmp_path)
    r = g.region("  Houston,  Texas ")
    assert r.display_name.startswith("Houston") and r.bbox == (29.52, 30.11, -95.91, -95.01)
    p = g.place("Meyerland", r)
    assert (p.lat, p.lon) == (29.69, -95.46)
    params = g.fetch.calls[-1]
    assert params["bounded"] == 1 and params["limit"] == 1
    w, n, e, s = map(float, params["viewbox"].split(","))
    assert w < -95.91 and e > -95.01 and n > 30.11 and s < 29.52        # bölge kutusu (+ pay)
    assert g.place("Atlantis", r) is None                               # bölgede yok → None
    assert g.place("Meyerland", None) is None and g.region("") is None


def test_only_place_names_are_sent(tmp_path):
    g, _ = make(tmp_path)
    g.place("Meyerland", g.region("Houston"))
    sent = json.dumps(g.fetch.calls)
    assert "trapped" not in sent and set(g.fetch.calls[1]) == {"q", "viewbox", "bounded", "format", "limit"}


def test_cache_persists_including_misses(tmp_path):
    g, _ = make(tmp_path)
    r = g.region("Houston")
    g.place("Meyerland", r); g.place("Atlantis", r)
    n = len(g.fetch.calls)
    g.place("meyerland", r); g.place("Atlantis", r)                      # büyük/küçük harf duyarsız, miss da önbellekte
    assert len(g.fetch.calls) == n
    g2, _ = make(tmp_path)                                               # diskten yüklenir
    assert g2.place("Meyerland", g2.region("Houston")).lat == 29.69 and g2.fetch.calls == []


def test_rate_limit(tmp_path):
    g, clock = make(tmp_path)
    r = g.region("Houston")
    g.place("Meyerland", r); g.place("Atlantis", r)
    assert len(clock.slept) == 2 and all(s >= 1.0 for s in clock.slept)


def test_country_search(tmp_path):
    g, _ = make(tmp_path)
    assert g.search("Meyerland") is None                                 # ülkeyle sınırlı, bounded değil → sahte sunucu boş
    params = g.fetch.calls[-1]
    assert params["countrycodes"] == "tr" and "viewbox" not in params
    assert g.search("  ") is None and len(g.fetch.calls) == 1
    g.search("meyerland"); assert len(g.fetch.calls) == 1                # önbellek


def test_reverse_short_address_and_cache(tmp_path):
    g, _ = make(tmp_path)
    p = g.reverse(41.246612, 32.685634)
    assert p.short == "Barış Mah., Safranbolu / Karabük"
    assert g.fetch.calls[0]["lat"] == 41.24661 and set(g.fetch.calls[0]) >= {"lat", "lon", "zoom", "addressdetails"}
    g.reverse(41.246613, 32.685631)                                       # 5 basamakta aynı nokta → önbellek
    assert len(g.fetch.calls) == 1
    g2, _ = make(tmp_path)
    assert g2.reverse(41.24661, 32.68563).short == p.short and g2.fetch.calls == []


def test_kinds_skip_wrong_type_and_feature_type(tmp_path):
    rows = [{"lat": "39.93", "lon": "32.84", "display_name": "Ulus durağı", "addresstype": "railway"},
            {"lat": "39.94", "lon": "32.85", "display_name": "Ulus, Altındağ", "addresstype": "quarter"}]
    calls = []

    def fetch(params, endpoint="search"):
        calls.append(params)
        return rows
    g, _ = make(tmp_path, fetch=fetch)
    p = g.search("Ulus, Ankara", kinds=frozenset({"quarter", "suburb"}))
    assert (p.lat, p.kind) == (39.94, "quarter") and calls[0]["limit"] == 5            # istasyon atlandı
    assert g.search("Ulus, Ankara", kinds=frozenset({"town"})) is None                   # uygun tür yok
    assert g.search("Ulus, Ankara").kind == "railway" and calls[-1]["limit"] == 1       # türsüz: eski davranış
    g.search("Karabük", feature="city")
    assert calls[-1]["featureType"] == "city"


def test_short_address_hides_road_numbers():
    from geocode import Place
    p = lambda road: Place(name="", lat=0, lon=0, display_name="x",
                           address={"suburb": "Köprübaşı Mahallesi", "road": road, "town": "Elbistan",
                                    "province": "Kahramanmaraş"}).short
    assert p("46-07") == "Köprübaşı Mah., Elbistan / Kahramanmaraş"
    assert p("D 400") == "Köprübaşı Mah., Elbistan / Kahramanmaraş"
    assert p("Bağlar Sokak") == "Köprübaşı Mah., Bağlar Sokak, Elbistan / Kahramanmaraş"
    assert p("1666. Sokak") == "Köprübaşı Mah., 1666. Sokak, Elbistan / Kahramanmaraş"


def test_network_error_is_raised_and_not_cached(tmp_path):
    def boom(params):
        raise GeocodeError("timeout")
    g, _ = make(tmp_path, fetch=boom)
    with pytest.raises(GeocodeError):
        g.region("Houston")
    assert g.cache == {}
