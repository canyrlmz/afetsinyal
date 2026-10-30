"""Örneklem tasarımına uygun metrikler.

1) Zenginleştirilmiş örneklem (ör. ML'in kaçırdığı tüm acil mesajlar + rastgele acil olmayan mesajlar):
   - recall_among_missed = TP / n_pos_sample  → ML'in kaçırdığı acil mesajlar içinde LLM'in yakaladığı oran.
   - false_alarm_rate    = FP / n_neg_sample  → rastgele seçilmişse, acil olmayan ML-negatifleri için tarafsız tahmin.
   - Örneklem içi precision/F1, acil oranı yapay olarak yükseltildiği için popülasyona genellenemez.
   - Popülasyon precision'ı = R·N_pos / (R·N_pos + FPR·N_neg) ile yeniden ağırlıklandırılır; GA, binom
     parametrik bootstrap ile hesaplanır.
2) Tam havuz değerlendirmesi (önerilen): marja göre en üstteki %b'lik havuzun TAMAMI LLM'e gönderilirse her bütçe
   için kesin sayılar hesaplanır; yeniden ağırlıklandırma gerekmez.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    f = 2 * p * r / (p + r) if (p == p and r == r and p + r) else float("nan")
    return p, r, f


def enriched_estimates(tp: int, n_pos_sample: int, fp: int, n_neg_sample: int, N_pos_pop: int, N_neg_pop: int,
                       ml_tp: int, ml_fp: int, support: int, B: int = 5000, seed: int = 42) -> dict:
    """LLM, ML'in acil demediği mesajların TAMAMINA uygulansaydı beklenen sonuçlar (ML acil tahminleri korunur)."""
    R, FPR = tp / n_pos_sample, fp / n_neg_sample
    add_tp, add_fp = R * N_pos_pop, FPR * N_neg_pop
    rng = np.random.default_rng(seed)
    r_b = rng.binomial(n_pos_sample, R, B) / n_pos_sample
    f_b = rng.binomial(n_neg_sample, FPR, B) / n_neg_sample
    prec_flags_b = (r_b * N_pos_pop) / np.maximum(r_b * N_pos_pop + f_b * N_neg_pop, 1e-12)
    P, Rc, F = prf(ml_tp + add_tp, ml_fp + add_fp, support - ml_tp - add_tp)
    P0, R0, F0 = prf(ml_tp, ml_fp, support - ml_tp)
    return {
        "recall_among_missed": R, "recall_among_missed_95ci": wilson(tp, n_pos_sample),
        "false_alarm_rate": FPR, "false_alarm_rate_95ci": wilson(fp, n_neg_sample),
        "expected_added_TP": add_tp, "expected_added_FP": add_fp,
        "precision_of_llm_flags_pop": add_tp / (add_tp + add_fp) if add_tp + add_fp else float("nan"),
        "precision_of_llm_flags_pop_95ci": (float(np.percentile(prec_flags_b, 2.5)), float(np.percentile(prec_flags_b, 97.5))),
        "false_alarms_per_rescued": add_fp / add_tp if add_tp else float("inf"),
        "S0": {"precision": P0, "recall": R0, "f1": F0}, "S1_projected": {"precision": P, "recall": Rc, "f1": F},
        "sample_precision_NOT_population": tp / (tp + fp) if tp + fp else float("nan"),
    }


def budget_table(pool: pd.DataFrame, n_total: int, ml_tp: int, ml_fp: int, support: int, budgets=(0.02, 0.05, 0.10, 0.20)) -> pd.DataFrame:
    """pool: ML'in acil demediği ve LLM'e TAMAMI gönderilmiş, marja göre en üstteki mesajlar.
    Sütunlar: urgent_margin, is_urgent (gerçek), llm_flag (ajan kuralına göre acil işaretlendi mi).
    Her bütçe için, havuzun en üstteki round(n_total*b) mesajı kullanılır (havuz yeterince büyük olmalı)."""
    need = {"urgent_margin", "is_urgent", "llm_flag"}               # isteğe bağlı: "review" (insan incelemesi kuyruğu)
    if not need <= set(pool.columns):
        raise ValueError(f"eksik sütun(lar): {sorted(need - set(pool.columns))}")
    pool = pool.sort_values("urgent_margin", ascending=False).reset_index(drop=True)
    rows = []
    for b in budgets:
        k = int(round(n_total * b))
        if k > len(pool):
            raise ValueError(f"bütçe %{100*b:g} için {k} mesaj gerekir; havuzda {len(pool)} var")
        sel = pool.iloc[:k]
        add_tp = int((sel.is_urgent & sel.llm_flag).sum()); add_fp = int((~sel.is_urgent & sel.llm_flag).sum())
        covered = int(sel.is_urgent.sum()); neg = int((~sel.is_urgent).sum())
        P, R, F = prf(ml_tp + add_tp, ml_fp + add_fp, support - ml_tp - add_tp)
        row = {"budget": b, "routed": k, "covered_missed_urgent": covered, "added_TP": add_tp, "added_FP": add_fp,
               "llm_recall_on_covered": add_tp / covered if covered else float("nan"),
               "false_alarm_rate_routed_neg": add_fp / neg if neg else float("nan"),
               "precision": P, "recall": R, "f1": F,
               "false_alarms_per_rescued": add_fp / add_tp if add_tp else float("inf")}
        if "review" in sel.columns:
            rv = sel.review.fillna(False).astype(bool)
            row.update(review_queue=int(rv.sum()), urgent_in_review=int((rv & sel.is_urgent).sum()))
        rows.append(row)
    P0, R0, F0 = prf(ml_tp, ml_fp, support - ml_tp)
    rows.insert(0, {"budget": 0.0, "routed": 0, "covered_missed_urgent": 0, "added_TP": 0, "added_FP": 0,
                    "llm_recall_on_covered": float("nan"), "precision": P0, "recall": R0, "f1": F0,
                    "false_alarms_per_rescued": float("nan")})
    return pd.DataFrame(rows)
