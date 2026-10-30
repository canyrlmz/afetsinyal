"""Yazılı karar kuralları, güvenli geri dönüş ve insan incelemesi.

final_source değerleri:
  ml_not_routed  — mesaj LLM'e gönderilmedi; ML kararı
  ml_fallback    — LLM çağrıldı ama yanıt yok/geçersiz; ML kararı
  ml_confirmed   — LLM yanıtı geçerli, nihai karar ML ile aynı
  llm            — LLM yanıtı nihai kararı değiştirdi

Kurallar (nihai seçim dev-A'da yapılır ve dondurulur):
  "urgent_consensus" (v0.1/v0.2 varsayılanı):
     R1: yalnızca predicted_class == acil VE urgent_need == true ise → acil; aksi hâlde ML.
     R2: yalnızca predicted_class != acil VE urgent_need == false ise → LLM sınıfı; aksi hâlde acil kalır.
  "urgent_only": urgent_need dikkate alınmaz; yalnızca predicted_class (karşılaştırma kolu).
  "llm_override": yönlendirilen her mesajda geçerli LLM sınıfı nihai karardır (karşılaştırma kolu).
  "need_evidence" (v0.4 varsayılanı):
     Acil kararı ikili görevdir ve urgent_need + kanıttan verilir; predicted_class bu karara KATILMAZ
     (10 sınıflı HumAID sınıfı ayrıca kaydedilir).
     R1: urgent_need == true VE evidence_ok → acil; aksi hâlde ML.
     R2: urgent_need == false VE LLM sınıfı tanımlı ve acil değil → LLM sınıfı; aksi hâlde acil kalır.

İnsan incelemesi (review_reason; nihai etiketi DEĞİŞTİRMEZ, ayrı bir kuyruk oluşturur):
  "unsupported_urgent" — R1'de urgent_need == true ama kanıt doğrulanamadı
  "llm_failed"         — R1'de LLM yanıtı yok/geçersiz (yüksek marjlı aday incelenmeden kalmasın)
"""
from __future__ import annotations

from typing import Optional

from . import URGENT_LABEL

RULES = ("urgent_consensus", "urgent_only", "llm_override", "need_evidence")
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
        final = llm_cls if llm_cls is not None else ml_pred
    elif rule == "urgent_only":
        if reason == "R1":
            final = urgent_label if llm_cls == urgent_label else ml_pred
        else:
            final = urgent_label if (llm_cls == urgent_label or llm_cls is None) else llm_cls
    elif rule == "need_evidence":
        if reason == "R1":
            final = urgent_label if (need and parsed.get("evidence_ok", True)) else ml_pred
        else:
            final = llm_cls if (not need and llm_cls is not None and llm_cls != urgent_label) else urgent_label
    else:  # urgent_consensus
        if reason == "R1":
            final = urgent_label if (llm_cls == urgent_label and need) else ml_pred
        else:
            final = llm_cls if (llm_cls is not None and llm_cls != urgent_label and not need) else urgent_label
    return final, ("ml_confirmed" if final == ml_pred else "llm")


def review_reason(reason: str, parsed: Optional[dict], llm_called: bool) -> Optional[str]:
    if reason != "R1" or not llm_called:
        return None
    if parsed is None:
        return "llm_failed"
    if parsed["urgent_need"] and not parsed.get("evidence_ok", True):
        return "unsupported_urgent"
    return None
