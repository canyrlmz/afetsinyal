"""Yardım talebi → öncelik ve ilgili birim (demo yönlendirme kuralları).

Birim adları Türkiye'deki gerçek görev dağılımına göre seçildi (arama kurtarma AFAD, sağlık 112, su/gıda/giysi
Kızılay, güvenlik Emniyet/Jandarma). Demo hiçbir kuruma gerçek bildirim göndermez; yalnızca yöneticinin ekranında
"şu birime yönlendir" önerisi olarak görünür.
"""
from __future__ import annotations

from dataclasses import dataclass

from hazards import units as hazard_units

# İhtiyaç (ekran adı) → (birim, acil hat, öncelik)
UNITS = {
    "Kurtarma": ("AFAD Arama Kurtarma", "112", "Kritik"),
    "Sağlık": ("112 Acil Sağlık", "112", "Kritik"),
    "Güvenlik (yağma)": ("Emniyet / Jandarma", "112", "Yüksek"),
    "Su": ("Kızılay", "168", "Yüksek"),
    "Gıda": ("Kızılay", "168", "Yüksek"),
    "Barınma": ("AFAD Barınma", "122", "Yüksek"),
    "Giysi": ("Kızılay", "168", "Normal"),
    "Elektrik / iletişim": ("AFAD Lojistik", "122", "Normal"),
    "Lojistik": ("AFAD Lojistik", "122", "Normal"),
}
# Afet/acil durum kataloğundaki ihtiyaçlar (yangın, sel, heyelan, gaz kaçağı …); vatandaş için hepsi 112
UNITS.update({k: v for k, v in hazard_units().items() if k not in UNITS})
REVIEW_UNIT = ("Koordinasyon merkezi", "", "İncelenecek")
PRIORITY_ORDER = ["Kritik", "Yüksek", "Normal", "İncelenecek"]

# Yöneticiye giden özet cümlesinde ihtiyacın okunuşu
NEED_PHRASE = {
    "Yangın": "yangın", "Sel / su baskını": "sel / su baskını", "Gaz kaçağı": "gaz kaçağı",
    "Kurtarma": "enkaz / mahsur kalma (arama kurtarma)", "Sağlık": "sağlık", "Güvenlik (yağma)": "güvenlik",
    "Su": "su", "Gıda": "gıda", "Barınma": "barınma (çadır, battaniye)", "Giysi": "giysi",
    "Elektrik / iletişim": "elektrik / iletişim", "Lojistik": "ulaşım / lojistik",
}


@dataclass
class Route:
    priority: str                        # Kritik | Yüksek | Normal | İncelenecek
    unit: str                            # birincil birim
    phone: str                           # birimin acil hattı (vatandaşa gösterilir)
    other_units: list                    # diğer ihtiyaçlar için ek birimler


def route(needs: list, urgent: bool) -> Route:
    """needs: öncelik sırasıyla ihtiyaç adları (tr.needs_from_prediction). Model emin değilse koordinasyon merkezi."""
    known = [n for n in needs if n in UNITS]
    if not urgent or not known:
        return Route(REVIEW_UNIT[2], REVIEW_UNIT[0], REVIEW_UNIT[1], [])
    ranked = sorted(known, key=lambda n: PRIORITY_ORDER.index(UNITS[n][2]))
    unit, phone, prio = UNITS[ranked[0]]
    others = list(dict.fromkeys(UNITS[n][0] for n in ranked[1:] if UNITS[n][0] != unit))
    return Route(prio, unit, phone, others)


def summary(needs: list, place: str) -> str:
    """Yöneticiye giden tek cümlelik bildirim."""
    where = place or "Konumu belirsiz bir yerde"
    if not needs:
        return f"{where} konumundan bir yardım mesajı geldi; içeriğin bir kişi tarafından okunması gerekiyor."
    what = ", ".join(NEED_PHRASE.get(n, n.lower()) for n in needs)
    return f"{where} konumunda {what} ihtiyacı olan biri var."
