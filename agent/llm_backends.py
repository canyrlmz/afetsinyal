"""LLM arka uçları için ortak arayüz ve deterministik MockLLM.

MockLLM bir dil modeli DEĞİLDİR. Anahtar sözcük kurallarıyla JSON üretir ve yazılım testleri için hata türlerini
mesaj kimliğine bağlı, tekrarlanabilir biçimde enjekte eder. Sonuçları gerçek LLM performansı olarak raporlanamaz.
Gerçek arka uçlar (ör. Colab'da yerel açık ağırlıklı model) sonraki aşamada aynı arayüzle eklenecektir.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Optional

from . import URGENT_LABEL


@dataclass
class LLMResponse:
    text: Optional[str]
    latency_s: float = 0.0
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    error: Optional[str] = None            # ör. "timeout", "exception:<Tür>"


class LLMBackend:
    name = "base"
    is_mock = False

    def generate(self, prompt: str, message_id: str, message_text: str) -> LLMResponse:  # pragma: no cover
        raise NotImplementedError


_URGENT_RE = re.compile(r"\b(need|needs|needed|urgent|urgently|help|trapped|stranded|sos|rescue|water|food|medicine|insulin)\b", re.I)
_NEED_MAP = [("water", "water"), ("food", "food"), ("medicine", "medical"), ("insulin", "medical"),
             ("shelter", "shelter"), ("trapped", "rescue"), ("rescue", "rescue"), ("stranded", "rescue")]


class MockLLM(LLMBackend):
    """Deterministik test arka ucu.

    mode:
      - "keyword": acil sözcük varsa urgent sınıfı, yoksa fallback_label
      - "always_urgent" / "never_urgent": sabit davranış
    fail_rates: {"no_response": p, "invalid_json": p, "unknown_label": p, "hallucinated_location": p}
      Kimlik + seed karması [0,1) aralığına eşlenir; aralıklar sırayla bu oranlara ayrılır (deterministik).
    """
    name = "mock"
    is_mock = True

    def __init__(self, labels, mode: str = "keyword", fail_rates: Optional[dict] = None, seed: int = 0,
                 fallback_label: Optional[str] = None, urgent_label: str = URGENT_LABEL):
        self.labels = list(labels)
        if urgent_label not in self.labels:
            raise ValueError(f"'{urgent_label}' etiket listesinde yok")
        if mode not in {"keyword", "always_urgent", "never_urgent"}:
            raise ValueError(f"bilinmeyen mod: {mode}")
        self.mode, self.seed, self.urg = mode, seed, urgent_label
        self.fail_rates = dict(fail_rates or {})
        if sum(self.fail_rates.values()) > 1:
            raise ValueError("hata oranlarının toplamı 1'i geçemez")
        others = [l for l in self.labels if l != urgent_label]
        self.fallback = fallback_label or ("other_relevant_information" if "other_relevant_information" in others else others[0])
        self.calls = 0

    def _u(self, message_id: str) -> float:
        h = hashlib.sha256(f"{self.seed}:{message_id}".encode()).hexdigest()
        return int(h[:12], 16) / float(16 ** 12)

    def _failure(self, message_id: str) -> Optional[str]:
        u, acc = self._u(message_id), 0.0
        for kind in ("no_response", "invalid_json", "unknown_label", "hallucinated_location"):
            acc += self.fail_rates.get(kind, 0.0)
            if u < acc:
                return kind
        return None

    def generate(self, prompt: str, message_id: str, message_text: str) -> LLMResponse:
        self.calls += 1
        fail = self._failure(message_id)
        if fail == "no_response":
            return LLMResponse(text=None, error="timeout")
        if fail == "invalid_json":
            return LLMResponse(text="Sure! The message seems urgent, class: requests_or_urgent_needs")
        match = _URGENT_RE.search(message_text or "")
        if self.mode == "always_urgent":
            urgent = True
        elif self.mode == "never_urgent":
            urgent = False
        else:
            urgent = bool(match)
        need = next((n for k, n in _NEED_MAP if re.search(rf"\b{k}\b", message_text or "", re.I)), "other" if urgent else "none")
        out = {"predicted_class": self.urg if urgent else self.fallback, "urgent_need": urgent, "need_type": need,
               "location_in_text": None, "short_rationale": "mock: keyword rule" if self.mode == "keyword" else f"mock: {self.mode}",
               "urgent_evidence": (match.group(0) if match else None) if urgent else None}
        if fail == "unknown_label":
            out["predicted_class"] = "urgent_help_request"           # tanımsız sınıf
        if fail == "hallucinated_location":
            out["location_in_text"] = "Atlantis Avenue 42"           # metinde olmayan konum
        return LLMResponse(text=json.dumps(out), latency_s=0.0)
