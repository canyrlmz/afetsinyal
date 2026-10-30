"""S0 (ML) ile S1 (ML + ajan) karşılaştırması — aynı satırlar üzerinde."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from . import URGENT_LABEL


def urgent_prf(y, p, urgent_label: str = URGENT_LABEL):
    t, q = np.asarray(y) == urgent_label, np.asarray(p) == urgent_label
    tp, fp, fn = int((t & q).sum()), int((~t & q).sum()), int((t & ~q).sum())
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if (prec == prec and rec == rec and prec + rec) else float("nan")
    return {"precision": prec, "recall": rec, "f1": f1, "TP": tp, "FP": fp, "FN": fn, "support": int(t.sum())}


def compare(y_true, records: pd.DataFrame, labels, urgent_label: str = URGENT_LABEL) -> dict:
    y = np.asarray(y_true)
    ml, fin = records["ml_pred"].values, records["final_pred"].values
    if len(y) != len(records):
        raise ValueError("y_true ile kayıt sayısı uyuşmuyor")
    called = records["llm_called"].values.astype(bool)
    no_resp = called & records["llm_error"].notna().values
    invalid = called & ~no_resp & (records["valid"].values == False)  # noqa: E712
    lat = records.loc[called, "latency_s"].dropna().astype(float)
    pt = records.loc[called, "prompt_tokens"].dropna()
    ct = records.loc[called, "completion_tokens"].dropna()
    s0, s1 = urgent_prf(y, ml, urgent_label), urgent_prf(y, fin, urgent_label)
    return {
        "n": int(len(y)), "backend": str(records["backend"].iloc[0]) if len(records) else None,
        "backend_is_mock": bool(records["backend_is_mock"].iloc[0]) if len(records) else None,
        "S0_macro_f1": f1_score(y, ml, labels=list(labels), average="macro", zero_division=0),
        "S1_macro_f1": f1_score(y, fin, labels=list(labels), average="macro", zero_division=0),
        "S0_accuracy": accuracy_score(y, ml), "S1_accuracy": accuracy_score(y, fin),
        "S0_urgent": s0, "S1_urgent": s1, "urgent_FN_change": s1["FN"] - s0["FN"],
        "n_routed": int((records["route_reason"] != "").sum()),
        "n_routed_R1": int((records["route_reason"] == "R1").sum()),
        "n_routed_R2": int((records["route_reason"] == "R2").sum()),
        "n_llm_called": int(called.sum()),
        "n_changed": int((ml != fin).sum()),
        "n_corrected": int(((ml != y) & (fin == y)).sum()),
        "n_broken": int(((ml == y) & (fin != y)).sum()),
        "invalid_rate": float(invalid.sum() / called.sum()) if called.sum() else float("nan"),
        "no_response_rate": float(no_resp.sum() / called.sum()) if called.sum() else float("nan"),
        "error_codes": records.loc[called, "error_code"].dropna().value_counts().to_dict(),
        "final_source_counts": records["final_source"].value_counts().to_dict(),
        "latency_p50_s": float(lat.quantile(.5)) if len(lat) else None,
        "latency_p95_s": float(lat.quantile(.95)) if len(lat) else None,
        "prompt_tokens_total": int(pt.sum()) if len(pt) else None,
        "completion_tokens_total": int(ct.sum()) if len(ct) else None,
    }
