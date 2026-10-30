"""Yazılı karar kuralları ve güvenli geri dönüş.

final_source değerleri:
  ml_not_routed  — mesaj LLM'e gönderilmedi; ML kararı
  ml_fallback    — LLM çağrıldı ama yanıt yok/geçersiz; ML kararı
  ml_confirmed   — LLM yanıtı geçerli, nihai karar ML ile aynı
  llm            — LLM yanıtı nihai kararı değiştirdi

Kurallar (nihai seçim dev-A'da yapılır ve dondurulur):
  "urgent_consensus" (varsayılan, en muhafazakâr):
     R1 (acil ekleme): yalnızca predicted_class == acil VE urgent_need == true ise → acil; aksi hâlde ML.
     R2 (acil doğrulama): yalnızca predicted_class != acil VE urgent_need == false ise → LLM sınıfı; aksi hâlde acil kalır.
     Gerekçe: iki alan çelişirse ML kararı korunur; LLM tek başına belirsiz bir sinyalle kararı değiştiremez.
  "urgent_only": urgent_need dikkate alınmaz; yalnızca predicted_class kullanılır (karşılaştırma kolu).
  "llm_override": yönlendirilen her mesajda geçerli LLM sınıfı nihai karardır (karşılaştırma kolu).

consistency(): predicted_class ile urgent_need arasındaki ilişkiyi analiz için etiketler.
"""
from __future__ import annotations

from typing import Optional

from . import URGENT_LABEL

RULES = ("urgent_consensus", "urgent_only", "llm_override")
DEFAULT_RULE = "urgent_consensus"


def consistency(parsed: Optional[dict], urgent_label: str = URGENT_LABEL) -> Optional[str]:
    if parsed is None:
        return None
    is_urg, need = parsed["predicted_class"] == urgent_label, parsed["urgent_need"]
    if is_urg == need:
        return "consistent"
    return "urgent_class_without_need" if is_urg else "other_class_with_need"


def decide(ml_pred: str, reason: str, parsed: Optional[dict], rule: str = DEFAULT_RULE,
           urgent_label: str = URGENT_LABEL) -> tuple[str, str]:
    if rule not in RULES:
        raise ValueError(f"bilinmeyen karar kuralı: {rule}")
    if not reason:
        return ml_pred, "ml_not_routed"
    if parsed is None:
        return ml_pred, "ml_fallback"
    if reason not in {"R1", "R2"}:
        raise ValueError(f"bilinmeyen yönlendirme nedeni: {reason}")
    llm_cls, need = parsed["predicted_class"], parsed["urgent_need"]
    if rule == "llm_override":
        final = llm_cls
    elif rule == "urgent_only":
        if reason == "R1":
            final = urgent_label if llm_cls == urgent_label else ml_pred
        else:
            final = urgent_label if llm_cls == urgent_label else llm_cls
    else:  # urgent_consensus
        if reason == "R1":
            final = urgent_label if (llm_cls == urgent_label and need) else ml_pred
        else:
            final = llm_cls if (llm_cls != urgent_label and not need) else urgent_label
    return final, ("ml_confirmed" if final == ml_pred else "llm")
