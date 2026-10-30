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
             require_evidence: bool = False) -> ValidationResult:
    """require_evidence=True (prompt v0.2): 'urgent_evidence' alanı zorunludur. urgent_need=true ise kanıt, mesajdan
    birebir alınmış boş olmayan bir metin olmalıdır (urgent_without_evidence / evidence_not_in_text);
    urgent_need=false ise kanıt yok sayılır."""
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
