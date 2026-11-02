"""Tek bir yardım mesajını uçtan uca işler: ihtiyaç (Türkçe model) → adres → koordinat → birim → kayıt."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from geocode import GeocodeError
from report import normalize
from routing import Route, route, summary
from tr import PRIORITY, Address, extract_address, needs_from_prediction, to_prediction, tr_lower


@dataclass
class Analysis:
    text: str
    needs: list
    urgent: bool
    probability: float                   # en olası ihtiyacın olasılığı
    address: Address
    route: Route
    lat: float | None = None
    lon: float | None = None
    level: str = ""                      # mahalle | ilçe | il | "" (bulunamadı)
    geocode_error: str = ""
    pinned: str = ""                     # kullanıcının haritada işaretlediği / GPS noktasının adresi
    notes: list = field(default_factory=list)

    @property
    def place(self) -> str:
        return self.pinned or (self.address.label if self.address else "")

    @property
    def exact(self) -> bool:
        """Konum ekiplerin bulabileceği kadar ayrıntılı mı (sokak/mahalle ya da kullanıcı işaretledi)."""
        return self.level in ("sokak", "mahalle", "harita", "gps")

    @property
    def summary(self) -> str:
        return summary(self.needs, self.place)


def _same_name(a: str, b: str) -> bool:
    key = lambda s: re.sub(r"[\W_]+", "", tr_lower(s))
    return key(a) == key(b)


def locate(address: Address, geocoder):
    """(lat, lon, düzey, hata). En ayrıntılı bulunan düzey kullanılır. Sokak düzeyinde Nominatim benzer adlı başka
    bir sokak döndürebildiği için (ör. "5. Sokak" → "5.İpek Sokak") ad birebir tutmuyorsa sonuç kullanılmaz."""
    if not address or geocoder is None:
        return None, None, "", ""
    try:
        for q, level in address.queries():
            p = geocoder.search(q)
            if p and level == "sokak" and not _same_name(p.display_name.split(",")[0], q.split(",")[0]):
                continue
            if p:
                return p.lat, p.lon, level, ""
    except GeocodeError as e:
        return None, None, "", str(e)
    return None, None, "", ""


def analyze(text: str, probs: dict, geocoder=None, address: Address | None = None) -> Analysis:
    """probs: Türkçe modelin bu mesaj için olasılıkları. address verilirse (kullanıcı düzeltmesi) o kullanılır."""
    p = to_prediction(probs)
    needs = needs_from_prediction(p)
    addr = address if address is not None else extract_address(text)
    a = Analysis(text=text, needs=needs, urgent=p.is_urgent,
                 probability=max(probs.get(k, 0.0) for k in PRIORITY), address=addr, route=route(needs, p.is_urgent))
    a.lat, a.lon, a.level, a.geocode_error = locate(addr, geocoder)
    return a


def apply_pin(a: Analysis, lat: float, lon: float, source: str, geocoder=None) -> Analysis:
    """Kullanıcının haritada işaretlediği (source="harita") ya da GPS (source="gps") noktasını uygular. Adres ters
    aramayla bulunur; bulunamazsa koordinat yazılır. Metinden il/ilçe çıkmadıysa ters aramadakiler kullanılır."""
    a.lat, a.lon, a.level = float(lat), float(lon), source
    a.pinned = f"{a.lat:.5f}, {a.lon:.5f}"
    if geocoder is not None:
        try:
            p = geocoder.reverse(a.lat, a.lon)
        except GeocodeError as e:
            a.geocode_error = str(e)
            p = None
        if p:
            a.pinned = p.short
            if not a.address.il:
                ad = p.address
                a.address = Address(il=ad.get("province") or ad.get("state") or "",
                                    ilce=ad.get("town") or ad.get("county") or ad.get("city_district") or "")
    return a


def submit(store, a: Analysis, kaynak: str = "vatandaş", zaman=None):
    """(Talep, yeni_mi)"""
    return store.add(mesaj=a.text, norm=normalize(a.text), ihtiyaclar=a.needs, oncelik=a.route.priority,
                     olasilik=a.probability, birim=a.route.unit, diger_birimler=a.route.other_units,
                     adres=a.place, il=a.address.il, ilce=a.address.ilce, lat=a.lat, lon=a.lon,
                     konum_duzeyi=a.level, kaynak=kaynak, zaman=zaman)
