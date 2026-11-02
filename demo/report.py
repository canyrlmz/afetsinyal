"""Koordinatör raporu: bir mesaj akışının tahminlerinden (Predictor çıktısı) özet üretir.

Kural tabanlıdır ve yalnızca yerelde çalışır; LLM, internet veya ücretli API kullanılmaz. İhtiyaç türü ve konum
çıkarımı basit İngilizce anahtar kelime / kalıp eşlemesidir — model değildir, ölçülmüş bir başarısı yoktur. Rapor
koordinatöre okuma sırası önerir; karar vermez.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from predictor import LABELS_TR, Prediction

# Demo eşiği (kalibre edilmedi): |acil marjı| bunun altındaysa mesaj "kararsız" sayılır ve insan incelemesine düşer
REVIEW_MARGIN = 0.75

# İhtiyaç türü → İngilizce anahtar kelime / öbekler (kelime sınırıyla, küçük harf)
NEED_KEYWORDS = {
    "Kurtarma": ["trapped", "stuck", "rescue", "rubble", "under the debris", "buried", "rooftop", "send a boat",
                 "can't get out", "cannot get out", "attic", "water rising", "water is rising"],
    "Su": ["water", "drinking water", "thirsty"],
    "Gıda": ["food", "meal", "meals", "hungry", "bread", "baby formula", "formula"],
    "Sağlık": ["medical", "medicine", "medicines", "insulin", "doctor", "ambulance", "injured", "first aid",
               "hospital", "bleeding"],
    "Barınma": ["shelter", "tent", "tents", "blanket", "blankets", "homeless", "place to stay"],
    "Giysi": ["clothes", "clothing", "jacket", "jackets", "diapers"],
    "Elektrik / iletişim": ["power", "electricity", "generator", "charger", "phone battery", "no signal"],
}
_NEED_RE = {need: re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(kws, key=len, reverse=True)) + r")\b")
            for need, kws in NEED_KEYWORDS.items()}

_PLACE_SUFFIX = (r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Way|Parkway|Freeway|Bridge|Shelter|"
                 r"Hospital|School|Center|Centre|Park|Bayou|River|Creek|Lake|Church|Mosque|Stadium|Mall|Airport|"
                 r"University|College|Apartments|Station|Square|Mahallesi|Caddesi|Sokak)")
_CAP = r"[A-Z][a-zA-Z'\-çğıöşüÇĞİÖŞÜ]+"
_LOCATION_RES = [
    re.compile(rf"\b((?:{_CAP} )+{_PLACE_SUFFIX})\b"),                       # Oak Street, Lakewood Church
    re.compile(r"\b((?:Route|Highway|Hwy|Interstate|I-)\s?\d+)\b"),           # Route 9, Interstate 10
    re.compile(rf"\b(?:in|near|at|from|around|along|outside) ((?:{_CAP})(?: {_CAP}){{0,2}})"),  # in Meyerland
]
_NOT_PLACE = {"The", "This", "That", "Our", "My", "We", "Please", "Help", "All", "Everyone", "Night", "Today",
              "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "I", "It", "Red"}


@dataclass
class Item:
    text: str
    pred: Prediction
    needs: list
    locations: list
    count: int = 1                       # aynı (normalleştirilmiş) mesajın akıştaki tekrar sayısı


@dataclass
class Report:
    total: int                           # akıştaki mesaj sayısı (tekrarlar dahil)
    unique: int
    urgent: list                         # acil mesajlar, acil marjına göre azalan
    review: list                         # kararsız mesajlar (|marj| < eşik), acil olmayanlar
    needs: Counter                       # ihtiyaç türü → mesaj sayısı (tekrarlar dahil, yalnızca acil + inceleme)
    locations: Counter                   # konum → mesaj sayısı (aynı kapsam)
    classes: Counter = field(default_factory=Counter)  # sınıf → mesaj sayısı (tüm akış)
    items: list = field(default_factory=list)          # tüm (tekilleştirilmiş) mesajlar, akış sırasıyla


def normalize(text: str) -> str:
    t = re.sub(r"https?://\S+|@\w+", " ", text.lower())
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


def extract_needs(text: str) -> list:
    low = text.lower()
    return [need for need, rx in _NEED_RE.items() if rx.search(low)]


def extract_locations(text: str) -> list:
    found = []
    for rx in _LOCATION_RES:
        for m in rx.finditer(text):
            loc = m.group(1).strip()
            if loc.split()[0] in _NOT_PLACE or any(loc in f for f in found):
                continue
            found = [f for f in found if f not in loc] + [loc]    # daha uzun eşleşme kısa olanı kapsar
    return found


def build_report(texts, predict, review_margin: float = REVIEW_MARGIN, needs_fn=None, locations_fn=None) -> Report:
    """texts: mesaj listesi; predict: metin → Prediction (ör. Predictor.predict).
    needs_fn(metin, Prediction) ve locations_fn(metin) verilmezse İngilizce anahtar kelime / kalıp eşlemesi kullanılır."""
    needs_fn = needs_fn or (lambda t, p: extract_needs(t))
    locations_fn = locations_fn or extract_locations
    groups = {}
    for t in (t.strip() for t in texts):
        if not t:
            continue
        key = normalize(t)
        if key in groups:
            groups[key].count += 1
        else:
            p = predict(t)
            groups[key] = Item(text=t, pred=p, needs=needs_fn(t, p), locations=locations_fn(t))
    items = list(groups.values())
    urgent = sorted((i for i in items if i.pred.is_urgent), key=lambda i: -i.pred.urgent_margin)
    review = sorted((i for i in items if not i.pred.is_urgent and abs(i.pred.urgent_margin) < review_margin),
                    key=lambda i: abs(i.pred.urgent_margin))
    needs, locations, classes = Counter(), Counter(), Counter()
    for i in urgent + review:
        needs.update({n: i.count for n in i.needs})
        locations.update({loc: i.count for loc in i.locations})
    for i in items:
        classes[i.pred.label] += i.count
    return Report(total=sum(i.count for i in items), unique=len(items), urgent=urgent, review=review,
                  needs=needs, locations=locations, classes=classes, items=items)


def status(i: Item, r: Report) -> str:
    """Harita ve tablolar için: 'acil' | 'inceleme' | 'diğer'."""
    return "acil" if i.pred.is_urgent else "inceleme" if any(i is x for x in r.review) else "diğer"


def _line(i: Item) -> str:
    extra = []
    if i.needs:
        extra.append("ihtiyaç: " + ", ".join(i.needs))
    if i.locations:
        extra.append("konum: " + ", ".join(i.locations))
    if i.count > 1:
        extra.append(f"{i.count} kez")
    tail = f" ({'; '.join(extra)})" if extra else ""
    return f"- [marj {i.pred.urgent_margin:+.2f}] {i.text}{tail}"


def to_markdown(r: Report, top: int = 10, labels: dict = LABELS_TR, note: str = "") -> str:
    out = ["# Koordinatör raporu", "",
           f"**{r.total} mesaj** ({r.unique} farklı) · **{len(r.urgent)} acil** · **{len(r.review)} kararsız** "
           "(insan incelemesi önerilir)", ""]
    if r.needs:
        out += ["## En çok istenen ihtiyaçlar", ", ".join(f"{n} ({c})" for n, c in r.needs.most_common()), ""]
    if r.locations:
        out += ["## Öne çıkan konumlar", ", ".join(f"{loc} ({c})" for loc, c in r.locations.most_common(top)), ""]
    out += ["## Acil mesajlar (modelin en emin olduğundan başlayarak)"]
    out += [_line(i) for i in r.urgent[:top]] or ["- yok"]
    if len(r.urgent) > top:
        out.append(f"- … ve {len(r.urgent) - top} acil mesaj daha")
    out += ["", "## İnsan incelemesi: model kararsız (acil olabilir)"]
    out += [_line(i) + f" — {labels[i.pred.label]}" for i in r.review[:top]] or ["- yok"]
    out += ["", "## Sınıf dağılımı"]
    out += [f"- {labels[c]}: {n}" for c, n in r.classes.most_common()]
    out += ["", note or "_Kural tabanlı, otomatik özet. İhtiyaç ve konum çıkarımı anahtar kelime eşlemesidir; model "
                        "acil mesajların yaklaşık üçte birini kaçırır. Tek başına karar aracı değildir._"]
    return "\n".join(out)
