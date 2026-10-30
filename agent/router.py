"""Yönlendirme: hangi mesajların LLM incelemesine gideceği.

LinearSVC karar skorları olasılık değildir; yalnızca sıralama için kullanılır.
urgent_margin = acil sınıf skoru − diğer sınıfların en yüksek skoru (negatifse ML acil dememiştir).

R1 (kaçırma adayı): ML acil demedi ve urgent_margin ≥ τ
R2 (doğrulama, ayrı deney kolu): ML acil dedi

τ yalnızca dev-A üzerinde hesaplanır: dev-A mesajlarının `budget_fraction` kadarı, ML'in acil demediği mesajlar
arasından marja göre en üstte olanlardır. Eşitlikler nedeniyle uygulama sırasında yönlendirilen sayı bütçeyi
biraz aşabilir; bu sayı raporlanır.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from . import URGENT_LABEL

ALLOWED_FIT_SOURCES = {"devA"}


def urgent_margin(scores: np.ndarray, classes, urgent_label: str = URGENT_LABEL) -> np.ndarray:
    classes = list(classes)
    if urgent_label not in classes:
        raise ValueError(f"'{urgent_label}' sınıf listesinde yok")
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 2 or scores.shape[1] != len(classes):
        raise ValueError(f"skor matrisi biçimi {scores.shape}, sınıf sayısı {len(classes)} ile uyuşmuyor")
    ui = classes.index(urgent_label)
    return scores[:, ui] - np.max(np.delete(scores, ui, axis=1), axis=1)


@dataclass(frozen=True)
class RouterConfig:
    tau: float
    budget_fraction: float
    fitted_on: str
    n_fit: int
    n_expected_routed_on_fit: int
    route_predicted_urgent: bool = False
    urgent_label: str = URGENT_LABEL

    def to_dict(self):
        return asdict(self)


def fit_tau(margins, ml_pred, budget_fraction: float, source: str, route_predicted_urgent: bool = False,
            urgent_label: str = URGENT_LABEL, parts=None) -> RouterConfig:
    """parts verilirse (io_v2.load_part çıktısındaki 'part' sütunu) her satırın 'A' olduğu ayrıca doğrulanır.
    source etiketi tek başına çağıranın beyanıdır; gerçek veride parts ile birlikte kullanılmalıdır."""
    if source not in ALLOWED_FIT_SOURCES:
        raise ValueError(f"τ yalnızca {sorted(ALLOWED_FIT_SOURCES)} üzerinde hesaplanabilir; verilen kaynak: '{source}'")
    if parts is not None and set(np.asarray(parts, dtype=object)) != {"A"}:
        raise ValueError(f"τ için verilen satırların hepsi dev-A olmalı; bulunan parçalar: {sorted(set(np.asarray(parts, dtype=object)))}")
    if not 0 <= budget_fraction <= 1:
        raise ValueError("budget_fraction 0 ile 1 arasında olmalı")
    margins, ml_pred = np.asarray(margins, dtype=float), np.asarray(ml_pred)
    if len(margins) != len(ml_pred) or len(margins) == 0:
        raise ValueError("margins ve ml_pred aynı uzunlukta ve boş olmamalı")
    pool = np.sort(margins[ml_pred != urgent_label])[::-1]
    k = min(int(round(len(margins) * budget_fraction)), len(pool))
    tau = float(pool[k - 1]) if k > 0 else float("inf")
    return RouterConfig(tau=tau, budget_fraction=budget_fraction, fitted_on=source, n_fit=len(margins),
                        n_expected_routed_on_fit=k, route_predicted_urgent=route_predicted_urgent, urgent_label=urgent_label)


def route(margins, ml_pred, cfg: RouterConfig) -> np.ndarray:
    """Her mesaj için 'R1', 'R2' veya '' döndürür."""
    margins, ml_pred = np.asarray(margins, dtype=float), np.asarray(ml_pred)
    is_urg = ml_pred == cfg.urgent_label
    reasons = np.full(len(margins), "", dtype=object)
    reasons[(~is_urg) & (margins >= cfg.tau)] = "R1"
    if cfg.route_predicted_urgent:
        reasons[is_urg] = "R2"
    return reasons
