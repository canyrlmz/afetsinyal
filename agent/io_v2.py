"""baseline v2 çıktılarının (results_baseline_v2/) şema doğrulamasıyla okunması.

Beklenen dosyalar ve sütunlar (humaid_baseline_v2.ipynb'nin yazdığı biçim):
  dev_predictions.csv     : id, text_sha1, part, true, pred
  dev_decision_scores.csv : id, part, score_<sınıf> ...
  dev_split_A_B.csv       : id, text_sha1, part
Şema uymazsa açık hata verilir; içerik varsayılmaz.

Dev-B yalnızca allow_devB=True ile okunabilir (ajan tasarımı dondurulduktan sonra).
Metinler v2 çıktılarında yoktur; attach_texts ile eklenir ve her satırda SHA-1 özeti doğrulanır.
"""
from __future__ import annotations

import hashlib
import os

import pandas as pd

from . import URGENT_LABEL
from .router import urgent_margin

EXPECTED = {
    "dev_predictions.csv": ["id", "text_sha1", "part", "true", "pred"],
    "dev_decision_scores.csv": ["id", "part"],
    "dev_split_A_B.csv": ["id", "text_sha1", "part"],
}


def _read(results_dir: str, name: str) -> pd.DataFrame:
    path = os.path.join(results_dir, name)
    if not os.path.exists(path):
        raise FileNotFoundError(f"eksik dosya: {path}")
    df = pd.read_csv(path, dtype={"id": str, "part": str, "text_sha1": str})
    miss = [c for c in EXPECTED[name] if c not in df.columns]
    if miss:
        raise ValueError(f"{name}: eksik sütun(lar) {miss}; bulunan: {list(df.columns)}")
    if df["id"].duplicated().any():
        raise ValueError(f"{name}: yinelenen kimlik var")
    return df


def load_part(results_dir: str, part: str, allow_devB: bool = False, urgent_label: str = URGENT_LABEL):
    """Dönüş: (DataFrame[id, text_sha1, part, true, ml_pred, urgent_margin], sınıf listesi)."""
    if part not in {"A", "B"}:
        raise ValueError("part 'A' veya 'B' olmalı")
    if part == "B" and not allow_devB:
        raise PermissionError("Dev-B yalnızca ajan tasarımı dondurulduktan sonra allow_devB=True ile okunabilir.")
    pred = _read(results_dir, "dev_predictions.csv")
    sc = _read(results_dir, "dev_decision_scores.csv")
    sp = _read(results_dir, "dev_split_A_B.csv")
    score_cols = [c for c in sc.columns if c.startswith("score_")]
    if not score_cols:
        raise ValueError("dev_decision_scores.csv: score_<sınıf> sütunu yok")
    classes = [c[len("score_"):] for c in score_cols]
    if set(pred["id"]) != set(sc["id"]) or set(pred["id"]) != set(sp["id"]):
        raise ValueError("üç dosyanın kimlik kümeleri aynı değil")
    m = pred.merge(sp[["id", "part"]].rename(columns={"part": "part_split"}), on="id", validate="one_to_one")
    if (m["part"] != m["part_split"]).any():
        raise ValueError("dev_predictions.csv ile dev_split_A_B.csv parça atamaları uyuşmuyor")
    m = m.merge(sc[["id"] + score_cols], on="id", validate="one_to_one")
    m = m[m["part"] == part].reset_index(drop=True)
    m["urgent_margin"] = urgent_margin(m[score_cols].values, classes, urgent_label)
    out = m[["id", "text_sha1", "part", "true", "pred", "urgent_margin"]].rename(columns={"pred": "ml_pred"})
    return out, classes


def attach_texts(df: pd.DataFrame, texts: pd.DataFrame) -> pd.DataFrame:
    """texts: [id, tweet_text]. Her satırda SHA-1 (ilk 12 karakter) eşleşmeli; aksi hâlde hata."""
    if not {"id", "tweet_text"} <= set(texts.columns):
        raise ValueError("texts için 'id' ve 'tweet_text' sütunları gerekli")
    m = df.merge(texts[["id", "tweet_text"]], on="id", how="left", validate="one_to_one")
    if m["tweet_text"].isna().any():
        raise ValueError(f"metni bulunamayan kimlik: {int(m['tweet_text'].isna().sum())}")
    sha = m["tweet_text"].map(lambda t: hashlib.sha1(str(t).encode("utf-8")).hexdigest()[:12])
    bad = int((sha != m["text_sha1"]).sum())
    if bad:
        raise ValueError(f"metin özeti uyuşmayan satır: {bad}")
    return m.rename(columns={"tweet_text": "text"})
