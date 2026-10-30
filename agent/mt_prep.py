"""Makine çevirisi (EN → TR) öncesi tweet temizliği.

Pilot (50 tweet) bulguları: hashtag'ler çevrilmeden kalıyor (#earthquake, #ItalyEarthquake), HumAID metinlerindeki
bozuk emoji kalıntıları (ör. "ὤFἿC") çeviriye karışıyor. Bu modül:
  - "RT @kullanıcı:" önekini ve URL'leri atar, kullanıcı adlarını "@user" yapar, &amp; → &,
  - bozuk emoji kalıntılarını (U+1F00–U+1FFF + ardından gelen tek onaltılık karakter) ve emoji/simgeleri siler,
  - hashtag'leri kelimelere ayırır: CamelCase sınırlarından, bitişik küçük harflerde ise eğitim metninden çıkarılan
    kelime sıklıklarıyla (unigram, Viterbi) böler: "#keralafloodrelief" → "kerala flood relief".
Kelime sıklıkları YALNIZCA verilen (train) metinlerden hesaplanır.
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
# Afet bağlamında yanlış çevrilen terimler (pilot: "relief" → "kabartma/rahatlama"); çeviri öncesi eş anlamlıyla değiştirilir.
GLOSSARY = [(re.compile(r"\breliefs?\b", re.I), "aid")]


class Segmenter:
    """Bitişik yazılmış küçük harfli hashtag'leri unigram olasılığıyla kelimelere ayırır."""

    def __init__(self, texts, min_count: int = 3, max_word: int = 20):
        counts = Counter()
        for t in texts:
            body = _HASHTAG.sub(" ", re.sub(r"https?://\S+|@\w+", " ", str(t).lower()))
            counts.update(w for w in _WORD.findall(body) if len(w) > 1 or w in {"a", "i"})
        self.counts = {w: c for w, c in counts.items() if c >= min_count}
        self.total = sum(self.counts.values()) or 1
        self.max_word = max_word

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
    if len(parts) > 1:                                       # CamelCase / harf-rakam sınırları
        return " ".join(parts)
    if seg is not None:
        return " ".join(seg.split(tag))
    return tag


def _drop_symbols(s: str) -> str:
    return "".join(ch for ch in s if unicodedata.category(ch) not in {"So", "Sk", "Cs", "Co", "Cn"})


def clean_for_mt(s: str, seg: Segmenter | None = None) -> str:
    s = str(s or "")
    s = re.sub(r"^\s*RT\s+@\w+\s*:?\s*", "", s)
    s = re.sub(r"https?://\S+|\bhttp\S*", "", s)
    s = re.sub(r"@\w+", "@user", s)
    s = s.replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<")
    s = _GARBLED.sub(" ", s)
    s = _INVISIBLE.sub("", s)
    s = _drop_symbols(s)
    s = re.sub(r"(?<=\w)#(?=\w)", " #", s)                   # "from#Italy" → "from #Italy"
    s = _HASHTAG.sub(lambda m: split_hashtag(m.group(1), seg), s)
    s = re.sub(r"(?<!\w)#(?!\w)", " ", s)                    # tek başına kalan "#"
    for pat, rep in GLOSSARY:
        s = pat.sub(rep, s)
    return re.sub(r"\s+", " ", s).strip()
