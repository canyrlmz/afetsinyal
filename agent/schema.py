"""LLM çıktısının JSON olarak çıkarılması ve doğrulanması.

Kurallar (bilinçli olarak katı):
- Zorunlu alanlar: predicted_class (str), urgent_need (bool), need_type (str), location_in_text (str | null),
  short_rationale (str).
- predicted_class, dışarıdan verilen izin verilen sınıflardan biri olmalı (gerçek kullanımda modelin classes_ listesi).
- urgent_need gerçek bir bool olmalı ("true" metni kabul edilmez).
- need_type NEED_TYPES içinden olmalı.
- location_in_text boş değilse mesaj metninde (büyük/küçük harf duyarsız) birebir geçmeli; boş metin null sayılır.
  Amaç: LLM'in metinde olmayan konum uydurmasını geçersiz saymak.
- short_rationale en fazla MAX_RATIONALE karakter.
- Fazla alanlar reddedilmez, `extra_fields` olarak kaydedilir.
- Prompt injection önlemleri: esnek çıkarmada birden çok JSON nesnesi varsa ret (multiple_json_objects);
  çıkarılan nesne mesajın içinde yazılı bir JSON nesnesiyle aynıysa ret (json_echoes_message);
  gerekçede URL varsa ret (rationale_has_url).

predicted_class ile urgent_need arasında tutarlılık zorlanmaz: urgent_need, "metinde güncel ve açık bir ihtiyaç var mı"
sorusunun ayrı yanıtıdır (manuel incelemedeki iki boyutlu ayrımla aynı mantık).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Optional

NEED_TYPES = ("food", "water", "shelter", "medical", "rescue", "evacuation", "money", "supplies", "other", "none")
MAX_RATIONALE = 300
REQUIRED_FIELDS = ("predicted_class", "urgent_need", "need_type", "location_in_text", "short_rationale")


@dataclass
class ValidationResult:
    ok: bool
    data: Optional[dict] = None
    error: Optional[str] = None          # hata kodu (ok=False ise)
    extraction: Optional[str] = None     # "strict" | "fenced" | "braces" | None
    extra_fields: list = field(default_factory=list)
    warnings: list = field(default_factory=list)   # yalnızca mode="soft": düzeltilen/atılan yardımcı alanlar


SCHEMA_MODES = ("strict", "soft")

# need_type eş anlamlıları (soft mod). Anahtarlar küçük harf; ilk eşleşen kelime kökü kazanır.
NEED_SYNONYMS = [
    ("water", "water"), ("food", "food"), ("meal", "food"), ("rice", "food"), ("formula", "food"),
    ("shelter", "shelter"), ("housing", "shelter"), ("tent", "shelter"), ("blanket", "supplies"),
    ("medic", "medical"), ("medicine", "medical"), ("health", "medical"), ("insulin", "medical"), ("blood", "medical"),
    ("doctor", "medical"), ("hospital", "medical"), ("rescue", "rescue"), ("trapped", "rescue"), ("evacu", "evacuation"),
    ("money", "money"), ("fund", "money"), ("donat", "money"), ("cash", "money"), ("financial", "money"),
    ("suppl", "supplies"), ("cloth", "supplies"), ("diaper", "supplies"), ("hygiene", "supplies"), ("sanitary", "supplies"),
    ("fuel", "supplies"), ("generator", "supplies"), ("none", "none"), ("n/a", "none"), ("null", "none"),
]

_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def _norm_text(s: str) -> str:
    s = (s or "").translate(_QUOTES).lower()
    s = re.sub(r"\s+", " ", s)
    return s.strip(" \t\n\"'.,;:!?()[]")


def appears_in(fragment: str, text: str) -> bool:
    """Boşluk, büyük/küçük harf, tırnak türü ve baştaki/sondaki noktalama farklarını yok sayarak alt dize kontrolü."""
    f = _norm_text(fragment)
    return bool(f) and f in _norm_text(text)


def normalize_need_type(v) -> tuple[str, Optional[str]]:
    """Dönüş: (izinli değer, uyarı|None). Birden çok ihtiyaç yazılmışsa metinde ilk geçen kullanılır."""
    if isinstance(v, list):
        v = " ".join(map(str, v))
    if not isinstance(v, str) or not v.strip():
        return "other", "need_type_missing"
    low = v.strip().lower()
    if low in NEED_TYPES:
        return low, None
    hits = [(low.find(key), val) for key, val in NEED_SYNONYMS if key in low]
    if hits:
        return min(hits)[1], "need_type_normalized"          # metinde ilk geçen ihtiyaç
    return "other", "need_type_unmapped"


def normalize_label(v, allowed) -> Optional[str]:
    if not isinstance(v, str):
        return None
    if v in allowed:
        return v
    key = re.sub(r"[\s\-/]+", "_", v.strip().lower()).strip("_")
    return key if key in allowed else None


def coerce_bool(v) -> Optional[bool]:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in {"true", "yes"}:
        return True
    if isinstance(v, str) and v.strip().lower() in {"false", "no"}:
        return False
    return None


def _all_balanced_objects(s: str) -> list:
    """Metindeki üst düzey dengeli {...} bloklarının listesi."""
    out, i = [], 0
    while True:
        blob = _first_balanced_object(s[i:])
        if blob is None:
            return out
        j = s.find(blob, i)
        out.append(blob); i = j + len(blob)


def _first_balanced_object(s: str) -> Optional[str]:
    start = s.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(s)):
            ch = s[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return s[start:i + 1]
        start = s.find("{", start + 1)
    return None


def extract_json(raw: Optional[str], allow_lenient: bool = True) -> tuple[Optional[Any], Optional[str], Optional[str]]:
    """Dönüş: (nesne, çıkarma_yöntemi, hata_kodu)."""
    if raw is None or not str(raw).strip():
        return None, None, "empty_response"
    text = str(raw).strip()
    try:
        return json.loads(text), "strict", None
    except json.JSONDecodeError:
        pass
    if not allow_lenient:
        return None, None, "json_decode_error"
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S | re.I)
    if m:
        try:
            return json.loads(m.group(1)), "fenced", None
        except json.JSONDecodeError:
            return None, None, "json_decode_error"
    blobs = _all_balanced_objects(text)
    if not blobs:
        return None, None, "no_json"
    if len(blobs) > 1:
        return None, None, "multiple_json_objects"
    try:
        return json.loads(blobs[0]), "braces", None
    except json.JSONDecodeError:
        return None, None, "json_decode_error"


def validate(raw: Optional[str], allowed_labels, message_text: str, allow_lenient: bool = True,
             require_evidence: bool = False, mode: str = "strict") -> ValidationResult:
    """require_evidence=True (prompt v0.2+): 'urgent_evidence' alanı zorunludur. urgent_need=true ise kanıt, mesajdan
    birebir alınmış boş olmayan bir metin olmalıdır (urgent_without_evidence / evidence_not_in_text);
    urgent_need=false ise kanıt yok sayılır.

    mode="strict" (varsayılan, v0.1/v0.2 davranışı): her alan hatası tüm yanıtı geçersiz kılar.
    mode="soft": bkz. validate_soft — yalnızca karar alanları zorunludur."""
    if mode not in SCHEMA_MODES:
        raise ValueError(f"bilinmeyen şema modu: {mode}")
    if mode == "soft":
        return validate_soft(raw, allowed_labels, message_text, allow_lenient, require_evidence)
    obj, method, err = extract_json(raw, allow_lenient=allow_lenient)
    if err:
        return ValidationResult(False, error=err, extraction=method)
    if not isinstance(obj, dict):
        return ValidationResult(False, error="not_object", extraction=method)
    for f in REQUIRED_FIELDS:
        if f not in obj:
            return ValidationResult(False, error=f"missing_field:{f}", extraction=method)
    for blob in _all_balanced_objects(message_text or ""):
        try:
            if json.loads(blob) == obj:
                return ValidationResult(False, error="json_echoes_message", extraction=method)
        except json.JSONDecodeError:
            continue
    required = REQUIRED_FIELDS + (("urgent_evidence",) if require_evidence else ())
    if require_evidence and "urgent_evidence" not in obj:
        return ValidationResult(False, error="missing_field:urgent_evidence", extraction=method)
    extra = sorted(set(obj) - set(required))
    pc, un, nt, loc, rat = (obj[f] for f in REQUIRED_FIELDS)
    if not isinstance(pc, str):
        return ValidationResult(False, error="bad_type:predicted_class", extraction=method, extra_fields=extra)
    if pc not in set(allowed_labels):
        return ValidationResult(False, error="unknown_label", extraction=method, extra_fields=extra)
    if not isinstance(un, bool):
        return ValidationResult(False, error="bad_type:urgent_need", extraction=method, extra_fields=extra)
    if not isinstance(nt, str) or nt not in NEED_TYPES:
        return ValidationResult(False, error="bad_need_type", extraction=method, extra_fields=extra)
    if loc is not None and not isinstance(loc, str):
        return ValidationResult(False, error="bad_type:location_in_text", extraction=method, extra_fields=extra)
    loc = (loc or "").strip() or None
    if loc is not None and loc.lower() not in (message_text or "").lower():
        return ValidationResult(False, error="location_not_in_text", extraction=method, extra_fields=extra)
    if not isinstance(rat, str):
        return ValidationResult(False, error="bad_type:short_rationale", extraction=method, extra_fields=extra)
    if len(rat) > MAX_RATIONALE:
        return ValidationResult(False, error="rationale_too_long", extraction=method, extra_fields=extra)
    if re.search(r"https?://|www\.", rat, flags=re.I):
        return ValidationResult(False, error="rationale_has_url", extraction=method, extra_fields=extra)
    data = {"predicted_class": pc, "urgent_need": un, "need_type": nt, "location_in_text": loc, "short_rationale": rat}
    if require_evidence:
        ev = obj["urgent_evidence"]
        if ev is not None and not isinstance(ev, str):
            return ValidationResult(False, error="bad_type:urgent_evidence", extraction=method, extra_fields=extra)
        ev = (ev or "").strip() or None
        if un and ev is None:
            return ValidationResult(False, error="urgent_without_evidence", extraction=method, extra_fields=extra)
        if un and ev.lower() not in (message_text or "").lower():
            return ValidationResult(False, error="evidence_not_in_text", extraction=method, extra_fields=extra)
        data["urgent_evidence"] = ev if un else None
    return ValidationResult(True, data=data, extraction=method, extra_fields=extra)


def validate_soft(raw: Optional[str], allowed_labels, message_text: str, allow_lenient: bool = True,
                  require_evidence: bool = False) -> ValidationResult:
    """Karar alanları zorunlu, yardımcı alanlar düzeltilir/atılır ve uyarı olarak kaydedilir.

    Zorunlu (aksi hâlde geçersiz): JSON nesnesi; urgent_need (bool veya "true"/"false"); yankı kontrolü.
    predicted_class: izinli sınıf (yazım normalize edilir); tanımsızsa None + uyarı (urgent_need kararı korunur).
    need_type: eş anlamlı eşleme; eşleşmezse "other" + uyarı.
    location_in_text: mesajda geçmiyorsa None + uyarı (karar etkilenmez; uydurma konum yine de kullanılmaz).
    short_rationale: eksikse "", uzunsa kısaltılır, URL silinir (uyarıyla).
    urgent_evidence (require_evidence): urgent_need=true ve kanıt mesajda geçmiyorsa evidence_ok=False + uyarı.
      Yanıt geçerli kalır; karar kuralı kanıtsız acili otomatik eklemez, insan incelemesine yönlendirir.
    """
    obj, method, err = extract_json(raw, allow_lenient=allow_lenient)
    if err:
        return ValidationResult(False, error=err, extraction=method)
    if not isinstance(obj, dict):
        return ValidationResult(False, error="not_object", extraction=method)
    for blob in _all_balanced_objects(message_text or ""):
        try:
            if json.loads(blob) == obj:
                return ValidationResult(False, error="json_echoes_message", extraction=method)
        except json.JSONDecodeError:
            continue
    warn = []
    if "urgent_need" not in obj:
        return ValidationResult(False, error="missing_field:urgent_need", extraction=method)
    un = coerce_bool(obj["urgent_need"])
    if un is None:
        return ValidationResult(False, error="bad_type:urgent_need", extraction=method)
    if not isinstance(obj["urgent_need"], bool):
        warn.append("urgent_need_coerced")
    known = set(REQUIRED_FIELDS) | {"urgent_evidence"}
    extra = sorted(set(obj) - known)

    pc = normalize_label(obj.get("predicted_class"), set(allowed_labels))
    if pc is None:
        warn.append("predicted_class_missing" if "predicted_class" not in obj else "unknown_label_dropped")
    elif pc != obj.get("predicted_class"):
        warn.append("label_normalized")

    nt, w = normalize_need_type(obj.get("need_type"))
    if w:
        warn.append(w)

    loc = obj.get("location_in_text")
    if loc is not None and not isinstance(loc, str):
        loc = None; warn.append("location_bad_type_dropped")
    loc = (loc or "").strip() or None
    if loc is not None and not appears_in(loc, message_text):
        loc = None; warn.append("location_dropped")

    rat = obj.get("short_rationale")
    if not isinstance(rat, str):
        rat = ""; warn.append("rationale_missing")
    if re.search(r"https?://\S+|www\.\S+", rat, flags=re.I):
        rat = re.sub(r"https?://\S+|www\.\S+", "[url]", rat, flags=re.I); warn.append("rationale_url_removed")
    if len(rat) > MAX_RATIONALE:
        rat = rat[:MAX_RATIONALE]; warn.append("rationale_truncated")

    data = {"predicted_class": pc, "urgent_need": un, "need_type": nt, "location_in_text": loc,
            "short_rationale": rat, "evidence_ok": True}
    if require_evidence:
        ev = obj.get("urgent_evidence")
        if "urgent_evidence" not in obj:
            warn.append("evidence_field_missing")
        if ev is not None and not isinstance(ev, str):
            ev = None; warn.append("evidence_bad_type")
        ev = (ev or "").strip() or None
        if un and ev is None:
            data["evidence_ok"] = False; warn.append("urgent_without_evidence")
        elif un and not appears_in(ev, message_text):
            data["evidence_ok"] = False; warn.append("evidence_not_in_text")
        data["urgent_evidence"] = ev if un else None
    return ValidationResult(True, data=data, extraction=method, extra_fields=extra, warnings=warn)
