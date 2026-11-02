"""Konum adı → koordinat (OpenStreetMap Nominatim), afet bölgesiyle sınırlı arama.

Gizlilik: Nominatim'e yalnızca konum adı (ör. "Meyerland") ve bölge adı gönderilir; mesaj metni hiçbir zaman
gönderilmez. Sonuçlar (yalnızca yer adı → koordinat) diskte önbelleğe alınır, aynı yer tekrar sorulmaz.
Nominatim kullanım kuralları gereği istekler arasında en az 1 sn beklenir ve tanımlayıcı User-Agent gönderilir.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import asdict, dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CACHE = os.path.join(os.path.dirname(ROOT), "cache", "geocode_nominatim.json")
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "HumAID-thesis-demo/0.7 (local research demo)"
MIN_INTERVAL = 1.1                       # sn; Nominatim kuralı en fazla 1 istek/sn


@dataclass
class Place:
    name: str                            # sorulan ad
    lat: float
    lon: float
    display_name: str                    # Nominatim'in tam adı (ör. "Meyerland, Houston, Harris County, Texas, …")
    bbox: tuple = ()                     # (güney, kuzey, batı, doğu); yalnızca bölge için kullanılır
    address: dict = field(default_factory=dict)   # yalnızca ters aramada: Nominatim adres parçaları
    kind: str = ""                       # Nominatim addresstype (suburb, quarter, town, city, railway, road …)

    @property
    def short(self) -> str:
        """Ters arama sonucunun kısa Türkçe adresi: "Barış Mah., Bağlar Sk., Safranbolu / Karabük"."""
        a = self.address
        mah = a.get("neighbourhood") or a.get("suburb") or a.get("quarter") or a.get("village") or ""
        if mah and not re.search(r"(?i)mahalle|mah\.?$", mah):
            mah += " Mah."
        mah = re.sub(r"(?i)\s*mahallesi$", " Mah.", mah)
        road = a.get("road", "")
        if re.fullmatch(r"[A-Z]?\s?[\d\s\-.]+", road):      # "46-07", "D 400" gibi yol numaraları okuyana anlamsız
            road = ""
        ilce = a.get("town") or a.get("city_district") or a.get("county") or a.get("district") or ""
        il = a.get("province") or a.get("state") or a.get("city") or ""
        city = " / ".join(x for x in dict.fromkeys((ilce, il)) if x)
        return ", ".join(x for x in (mah, road, city) if x) or self.display_name


class GeocodeError(RuntimeError):
    """Ağ/sunucu hatası (bulunamadı değil)."""


def _http_fetch(params: dict, endpoint: str = "search"):
    import requests
    if os.environ.get("HUMAID_NOMINATIM_EMAIL"):
        params = {**params, "email": os.environ["HUMAID_NOMINATIM_EMAIL"]}
    url = NOMINATIM_URL if endpoint == "search" else NOMINATIM_URL.rsplit("/", 1)[0] + "/" + endpoint
    try:
        r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT, "Accept-Language": "tr"}, timeout=10)
        r.raise_for_status()
        return r.json()
    except (requests.RequestException, ValueError) as e:
        raise GeocodeError(str(e)) from e


class Geocoder:
    def __init__(self, cache_path: str = DEFAULT_CACHE, fetch=_http_fetch, min_interval: float = MIN_INTERVAL,
                 sleep=time.sleep, clock=time.monotonic):
        self.cache_path, self.fetch, self.min_interval = cache_path, fetch, min_interval
        self.sleep, self.clock = sleep, clock
        self._lock = threading.Lock()
        self._last = None
        self.cache = {}
        if cache_path and os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as f:
                self.cache = json.load(f)

    def _query(self, key: str, params: dict, endpoint: str = "search", kinds: frozenset | None = None):
        """Önbellekli, hız sınırlı tek sorgu. Bulunamazsa None (önbelleğe de None yazılır).
        kinds verilirse ilk 5 sonuçtan türü (addresstype) bu kümede olan ilki seçilir — ör. "Ulus, Ankara" için
        ilk sonuç bir tren durağı, semt kaydı 4. sırada."""
        with self._lock:
            if key in self.cache:
                hit = self.cache[key]
                return Place(**{**hit, "bbox": tuple(hit.get("bbox", ()))}) if hit else None
            if self._last is not None:
                wait = self.min_interval - (self.clock() - self._last)
                if wait > 0:
                    self.sleep(wait)
            try:
                if endpoint == "search":
                    res = self.fetch({**params, "format": "jsonv2", "limit": 5 if kinds else 1})
                else:
                    res = self.fetch({**params, "format": "jsonv2", "addressdetails": 1}, endpoint=endpoint)
            finally:
                self._last = self.clock()
            place = None
            if isinstance(res, list):
                r = next((x for x in res if not kinds or x.get("addresstype") in kinds), None)
            else:
                r = res if res and "lat" in res else None
            if r:
                bb = tuple(float(x) for x in r.get("boundingbox", ()))
                place = Place(name=params.get("q", ""), lat=float(r["lat"]), lon=float(r["lon"]),
                              display_name=r.get("display_name", ""), bbox=bb, address=r.get("address", {}),
                              kind=r.get("addresstype", ""))
            self.cache[key] = asdict(place) if place else None
            self._save()
            return place

    def _save(self):
        if not self.cache_path:
            return
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        tmp = self.cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.cache, f, ensure_ascii=False, indent=0)
        os.replace(tmp, self.cache_path)

    def search(self, query: str, countrycodes: str = "tr", kinds: frozenset | None = None, feature: str = ""):
        """Serbest sorgu, ülkeyle sınırlı (ör. "Cumhuriyet Mahallesi, Antakya, Hatay"). kinds: kabul edilen sonuç
        türleri; feature: Nominatim featureType (ör. "city": il adı için il sınırının ortası değil şehir merkezi)."""
        query = " ".join(query.split())
        if not query:
            return None
        params = {"q": query, "countrycodes": countrycodes}
        if feature:
            params["featureType"] = feature
        key = f"search|{countrycodes}|{query.lower()}"
        if kinds or feature:
            key += f"|{feature}|{','.join(sorted(kinds or ()))}"
        return self._query(key, params, kinds=frozenset(kinds) if kinds else None)

    def reverse(self, lat: float, lon: float):
        """Koordinat → adres (haritada işaretlenen / GPS noktası). Yalnızca koordinat gönderilir."""
        lat, lon = round(float(lat), 5), round(float(lon), 5)
        return self._query(f"reverse|{lat}|{lon}", {"lat": lat, "lon": lon, "zoom": 18}, endpoint="reverse")

    def region(self, name: str):
        """Afet bölgesi (şehir/ilçe/ülke) → Place (bbox ile)."""
        name = " ".join(name.split())
        return self._query(f"region|{name.lower()}", {"q": name}) if name else None

    def place(self, name: str, region: Place):
        """Bölgenin sınırları içinde yer adı arar; bulamazsa None. Bölge dışındaki aynı adlı yerler dönmez."""
        name = " ".join(name.split())
        if not name or region is None or len(region.bbox) != 4:
            return None
        s, n, w, e = region.bbox
        pad = 0.25                                            # şehir sınırının hemen dışını da kapsa (~25 km)
        viewbox = f"{w - pad},{n + pad},{e + pad},{s - pad}"  # Nominatim: sol,üst,sağ,alt
        return self._query(f"place|{region.name.lower()}|{name.lower()}",
                           {"q": name, "viewbox": viewbox, "bounded": 1})
