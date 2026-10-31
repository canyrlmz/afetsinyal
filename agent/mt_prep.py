"""Makine çevirisi (EN → TR) öncesi tweet temizliği.

Pilot (50 tweet) bulguları: hashtag'ler çevrilmeden kalıyor (#earthquake, #ItalyEarthquake), HumAID metinlerindeki
bozuk emoji kalıntıları (ör. "ὤFἿC") çeviriye karışıyor. Bu modül:
  - "RT @kullanıcı:" önekini ve URL'leri atar, kullanıcı adlarını "@user" yapar, &amp; → &,
  - bozuk emoji kalıntılarını (U+1F00–U+1FFF + ardından gelen tek onaltılık karakter) ve emoji/simgeleri siler,
  - hashtag'leri kelimelere ayırır: CamelCase sınırlarından, bitişik küçük harflerde ise eğitim metninden çıkarılan
    kelime sıklıklarıyla (unigram, Viterbi) böler: "#keralafloodrelief" → "kerala flood relief",
  - hashtag'den çıkan yaygın kelimeleri küçük harfe çevirir ("#IrmaHurricane" → "Irma hurricane"),
  - BÜYÜK HARFLE YAZILMIŞ 3+ kelimelik dizileri normal yazıma çevirir (özel isimlerin baş harfi büyük kalır).
Kelime sıklıkları ve küçük harf oranları YALNIZCA verilen (train) metinlerden hesaplanır.

Tam çeviri v1 (mt_tr_full) bulguları: satırların ~%6'sında hashtag kaynaklı "Hurricane"/"Flood" çevrilmeden kaldı,
tamamı büyük harfli 22 tweet tekrar döngüsüne girdi; son iki madde bunun için eklendi.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

_GARBLED = re.compile(r"[\u1F00-\u1FFF][0-9A-Fa-f]?")
_INVISIBLE = re.compile(r"[\u200b-\u200f\u2066-\u2069\ufe0e\ufe0f]")
_HASHTAG = re.compile(r"#(\w+)")
_WORD = re.compile(r"[a-z]+")
# Cümle başında olmayan kelimeler (cümle başı her zaman büyük harfle yazıldığından oranı bozar).
_CASED_WORD = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Za-z]+\b")
_CAPS_RUN = re.compile(r"\b[A-Z][A-Z']*\b(?:[\s,.!?;:\d-]+\b[A-Z][A-Z']*\b){2,}")
COMMON_LOWER_RATIO = 0.15
# Afet bağlamında yanlış çevrilen terimler (pilot: "relief" → "kabartma/rahatlama"); çeviri öncesi eş anlamlıyla değiştirilir.
GLOSSARY = [(re.compile(r"\breliefs?\b", re.I), "aid")]
# "Hurricane Harvey" → "Harvey hurricane". Yerel deneme (6 bağlam × 4 yazım): yalnızca "Harvey hurricane" her bağlamda
# "Harvey kasırgası" verdi; "Hurricane Harvey" başlıklarda çevrilmeden kaldı, "hurricane Harvey" ise (v2 tam çeviri,
# 0.6.1) "kasırga Harvey" sırasına kaydı (13.535 "X Kasırgası" → 226).
_STORM_NAME = re.compile(r"\b((?i:hurricane|cyclone|typhoon|tropical storm|super typhoon))\s+([A-Z][a-z]+)\b")
_MENTION_RUN = re.compile(r"@user(?:[\s,]*@user)+")


class Segmenter:
    """Bitişik yazılmış küçük harfli hashtag'leri unigram olasılığıyla kelimelere ayırır.

    Ayrıca her kelimenin metin içinde (cümle başı ve TAMAMI BÜYÜK yazımlar hariç) küçük harfle yazılma oranını tutar:
    özel isimler (Kerala, Harvey, Haiti) ≤ %7, yaygın kelimeler (hurricane %22, flood %80) daha yüksek.
    """

    def __init__(self, texts, min_count: int = 3, max_word: int = 20):
        counts, low, seen = Counter(), Counter(), Counter()
        for t in texts:
            raw = _HASHTAG.sub(" ", re.sub(r"https?://\S+|@\w+", " ", str(t)))
            counts.update(w for w in _WORD.findall(raw.lower()) if len(w) > 1 or w in {"a", "i"})
            for m in _CASED_WORD.finditer(raw):
                w = m.group(0)
                if not (w.isupper() and len(w) > 1):
                    seen[w.lower()] += 1
                    low[w.lower()] += w.islower()
        self.counts = {w: c for w, c in counts.items() if c >= min_count}
        self.lower_ratio = {w: low[w] / seen[w] for w in self.counts if seen[w] >= min_count}
        self.total = sum(self.counts.values()) or 1
        self.max_word = max_word

    def is_common(self, word: str) -> bool:
        """Yaygın (özel isim olmayan) kelime mi? Bilinmeyen kelimeler için False (yazımına dokunulmaz)."""
        return self.lower_ratio.get(word.lower(), 0.0) >= COMMON_LOWER_RATIO

    def _cost(self, w: str) -> float:
        c = self.counts.get(w)
        if c:
            return -math.log(c / self.total)
        return -math.log(1 / self.total) + 2.0 * len(w)          # bilinmeyen kelime: uzunlukla artan ceza

    def split(self, token: str) -> list:
        s = token.lower()
        if not s.isalpha() or s in self.counts or len(s) < 6:
            return [token]
        best = [0.0] + [math.inf] * len(s)
        back = [0] * (len(s) + 1)
        for i in range(1, len(s) + 1):
            for j in range(max(0, i - self.max_word), i):
                c = best[j] + self._cost(s[j:i])
                if c < best[i]:
                    best[i], back[i] = c, j
        out, i = [], len(s)
        while i > 0:
            out.append(s[back[i]:i]); i = back[i]
        return out[::-1]


def split_hashtag(tag: str, seg: Segmenter | None = None) -> str:
    parts = re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", tag)
    if len(parts) <= 1:
        parts = seg.split(tag) if seg is not None else [tag]
    if seg is not None:
        # "#KeralaFloodRelief" → "Kerala flood relief": büyük harfli yaygın kelimeyi model özel isim sanıp çevirmiyor
        # (pilot: "Irma Hurricane" → "Irma Hurricane", "Irma hurricane" → "Irma kasırgası").
        parts = [p.lower() if seg.is_common(p) and not p.isupper() else p for p in parts]
    return " ".join(parts)


def _decap_run(m: re.Match, seg: Segmenter | None) -> str:
    """BÜYÜK HARFLE YAZILMIŞ 3+ kelimelik dizi: yaygın kelimeler küçük, özel isimler baş harfi büyük yazılır
    (pilot: tamamı büyük harfli tweet'lerde model "LÜTFEN LÜTFEN LÜTFEN…" döngüsüne giriyor)."""
    def fix(w: re.Match) -> str:
        s = w.group(0)
        if s == "I" or (seg is not None and s.lower() in seg.lower_ratio and not seg.is_common(s)):
            return s.capitalize()
        return s.lower()
    return re.sub(r"[A-Za-z']+", fix, m.group(0))


def _decase_title(s: str, seg: Segmenter | None) -> str:
    """Başlık Biçiminde Yazılmış Tweet ("Comfort Dogs to Visit Hurricane Harvey Evacuees"): yaygın kelimeler küçük
    harfe çevrilir, ilk kelime ve özel isimler korunur (model büyük harfli yaygın kelimeleri çevirmeden bırakıyor)."""
    if seg is None:
        return s
    body = re.sub(r"#\w+|@user", " ", s)
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z']+", body) if not w.isupper()]
    if len(words) < 4 or sum(w[0].isupper() for w in words) < 0.75 * len(words):
        return s
    first = re.search(r"[A-Za-z]", s)
    start = first.start() if first else 0

    def fix(m: re.Match) -> str:
        w = m.group(0)
        if m.start() == start or w.isupper() or not seg.is_common(w):
            return w
        return w.lower()
    return re.sub(r"(?<![#\w])[A-Za-z][A-Za-z']+", fix, s)


def _drop_symbols(s: str) -> str:
    return "".join(ch for ch in s if unicodedata.category(ch) not in {"So", "Sk", "Cs", "Co", "Cn"})


def clean_for_mt(s: str, seg: Segmenter | None = None) -> str:
    s = str(s or "")
    s = re.sub(r"^\s*RT\s+@\w+\s*:?\s*", "", s)
    s = re.sub(r"https?://\S+|\bhttp\S*", "", s)
    s = re.sub(r"@\w+", "@user", s)
    # Art arda kullanıcı adları teke indirilir (v2: tekrar engeli "@user @user…" dizisini "@kullanıcı #user" diye bozdu).
    s = _MENTION_RUN.sub("@user", s)
    s = s.replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<")
    s = _GARBLED.sub(" ", s)
    s = _INVISIBLE.sub("", s)
    s = _drop_symbols(s)
    s = _CAPS_RUN.sub(lambda m: _decap_run(m, seg), s)
    s = _decase_title(s, seg)
    s = re.sub(r"(?<=\w)#(?=\w)", " #", s)                  # "from#Italy" → "from #Italy"
    s = _HASHTAG.sub(lambda m: split_hashtag(m.group(1), seg), s)
    s = re.sub(r"(?<!\w)#(?!\w)", " ", s)                    # tek başına kalan "#"
    for pat, rep in GLOSSARY:
        s = pat.sub(rep, s)
    s = _STORM_NAME.sub(lambda m: m.group(0) if seg is not None and seg.is_common(m.group(2))
                        else f"{m.group(2)} {m.group(1).lower()}", s)
    s = re.sub(r"\s+", " ", s).strip()
    # Baş harf en sonda: tweet başındaki hashtag'den gelen küçük harfli kelime de büyütülür.
    return re.sub(r"^[a-z]", lambda m: m.group(0).upper(), s)


def has_word_loop(s: str, n: int = 4) -> bool:
    """Aynı kelime art arda en az n kez geçiyor mu (büyük/küçük harf duyarsız)? Çeviri tekrar döngüsünü yakalar."""
    words = re.findall(r"\w+", str(s).lower())
    run = 1
    for a, b in zip(words, words[1:]):
        run = run + 1 if a == b else 1
        if run >= n:
            return True
    return False
