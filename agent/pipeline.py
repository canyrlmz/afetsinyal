"""Akış: ML sonucu → yönlendirme → (gerekirse) LLM → doğrulama → karar → kayıt.

Her hata (istisna, zaman aşımı, boş yanıt, geçersiz JSON, tanımsız sınıf) güvenli biçimde ML kararına döner.
ML sonucu, LLM ham yanıtı, doğrulanmış alanlar ve nihai karar ayrı sütunlarda saklanır. JSONL kaydında mesaj
metni yer almaz (yalnızca kimlik).
"""
from __future__ import annotations

import json
import time
from typing import Callable, Optional

import pandas as pd

from . import URGENT_LABEL
from .decision import DEFAULT_RULE, consistency, decide, review_reason
from .llm_backends import LLMBackend, LLMResponse
from .prompt import build_prompt, check_labels, has_injection_pattern
from .router import RouterConfig, route
from .schema import validate

REQUIRED_COLUMNS = ("id", "text", "ml_pred", "urgent_margin")


def run_pipeline(df: pd.DataFrame, backend: LLMBackend, router_cfg: RouterConfig, labels, rule: str = DEFAULT_RULE,
                 log_path: Optional[str] = None, prompt_fn: Callable = build_prompt,
                 urgent_label: str = URGENT_LABEL, require_evidence: bool = False,
                 schema_mode: str = "strict") -> pd.DataFrame:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"eksik sütun(lar): {missing}")
    if df["id"].duplicated().any():
        raise ValueError("kimlikler benzersiz değil")
    labels = check_labels(labels)
    reasons = route(df["urgent_margin"].values, df["ml_pred"].values, router_cfg)
    records = []
    for (_, row), reason in zip(df.iterrows(), reasons):
        rec = {"id": row["id"], "ml_pred": row["ml_pred"], "urgent_margin": float(row["urgent_margin"]),
               "route_reason": reason, "message_has_injection_pattern": has_injection_pattern(row["text"]), "llm_called": False, "llm_error": None, "llm_raw": None, "valid": None,
               "error_code": None, "extraction": None, "llm_class": None, "llm_urgent_need": None,
               "need_type": None, "location_in_text": None, "rationale": None, "urgent_evidence": None, "evidence_ok": None, "warnings": None, "consistency": None, "latency_s": None,
               "backend_latency_s": None,
               "prompt_tokens": None, "completion_tokens": None, "backend": backend.name, "backend_is_mock": backend.is_mock}
        parsed = None
        if reason:
            rec["llm_called"] = True
            t0 = time.perf_counter()
            try:
                resp = backend.generate(prompt_fn(row["text"], labels), row["id"], row["text"])
            except Exception as e:                                    # güvenli geri dönüş
                resp = LLMResponse(text=None, error=f"exception:{type(e).__name__}")
            rec["latency_s"] = round(time.perf_counter() - t0, 6)          # duvar saati (her zaman ölçülür)
            rec["backend_latency_s"] = resp.latency_s
            rec.update(llm_raw=resp.text, prompt_tokens=resp.prompt_tokens, completion_tokens=resp.completion_tokens)
            if resp.error or resp.text is None:
                rec.update(llm_error=resp.error or "empty_response", valid=False, error_code=resp.error or "empty_response")
            else:
                v = validate(resp.text, labels, row["text"], require_evidence=require_evidence, mode=schema_mode)
                rec.update(valid=v.ok, error_code=v.error, extraction=v.extraction,
                           warnings=";".join(v.warnings) if v.warnings else None)
                if v.ok:
                    parsed = v.data
                    rec.update(llm_class=parsed["predicted_class"], llm_urgent_need=parsed["urgent_need"],
                               need_type=parsed["need_type"], location_in_text=parsed["location_in_text"],
                               rationale=parsed["short_rationale"], urgent_evidence=parsed.get("urgent_evidence"),
                               evidence_ok=parsed.get("evidence_ok"),
                               consistency=consistency(parsed, urgent_label))
        final, source = decide(row["ml_pred"], reason, parsed, rule=rule, urgent_label=urgent_label)
        rec.update(final_pred=final, final_source=source, rule=rule, schema_mode=schema_mode,
                   review_reason=review_reason(reason, parsed, rec["llm_called"]))
        records.append(rec)
    out = pd.DataFrame(records)
    if log_path:
        with open(log_path, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    return out
