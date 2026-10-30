"""Baseline v2 ML modelini (TF-IDF word 1-2 + char_wb 2-5, LinearSVC C=0.1, balanced) yeniden eğitip kaydeder.

humaid_baseline_v2.ipynb ile birebir aynı ön işleme ve boru hattı. Yalnızca train ile eğitilir; dev yalnızca
doğrulama için okunur: yeniden eğitilen modelin 7.793 dev tahmini kayıtlı `dev_predictions.csv` ile birebir aynı ve
karar skorları `dev_decision_scores.csv` ile sayısal olarak aynı olmalıdır; değilse model KAYDEDİLMEZ.
Test dosyası indirilmez.

  python scripts/train_baseline_model.py --results_dir D:/HumAID/results/baseline_v2 --out D:/HumAID/models/baseline_v2
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.checkpoint import atomic_write_json, sha256_file      # noqa: E402
from agent.hf_data import REPO, classify                         # noqa: E402

SEED = 42
CONFIG = {"features": "word_1_2+char_2_5", "C": 0.1, "class_weight": "balanced"}
REVISION = "refs/convert/parquet"


def preprocess(s: str) -> str:                     # humaid_baseline_v1/v2 ile birebir aynı
    s = s.lower()
    s = re.sub(r"http\S+", " httpurl ", s)
    s = re.sub(r"@\w+", " @user ", s)
    s = re.sub(r"^\s*rt\s+@user\s*:?", " ", s)
    s = s.replace("&amp;", " and ")
    return re.sub(r"\s+", " ", s).strip()


def build_pipeline():                               # humaid_baseline_v2 build_pipeline("word_1_2+char_2_5", 0.1, "balanced")
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import FeatureUnion, Pipeline
    from sklearn.svm import LinearSVC
    parts = [("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, token_pattern=r"(?u)#?\b\w\w+\b")),
             ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, sublinear_tf=True))]
    return Pipeline([("features", FeatureUnion(parts)),
                     ("svm", LinearSVC(C=CONFIG["C"], class_weight=CONFIG["class_weight"], dual=True, max_iter=5000,
                                       random_state=SEED))])


def load_train_dev(local_dir: str | None = None) -> pd.DataFrame:
    """Notebook'taki sırayla train + dev; test dosyaları listelense de indirilmez."""
    if local_dir:
        import glob
        files = sorted(os.path.relpath(f, local_dir) for f in glob.glob(os.path.join(local_dir, "**", "*.parquet"), recursive=True))
        fetch = lambda rel: os.path.join(local_dir, rel)                       # noqa: E731
    else:
        from huggingface_hub import hf_hub_download, list_repo_files
        files = sorted(f for f in list_repo_files(REPO, repo_type="dataset", revision=REVISION) if f.endswith(".parquet"))
        fetch = lambda rel: hf_hub_download(REPO, rel, repo_type="dataset", revision=REVISION)   # noqa: E731
    frames = []
    for rel in files:
        split = classify(rel)
        if split not in {"train", "dev"}:                # test (ve belirsiz) dosyalar hiç indirilmez
            continue
        d = pd.read_parquet(fetch(rel)); d.columns = [str(c).strip().lower() for c in d.columns]
        d["split"] = split; frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df["tweet_text"] = df["tweet_text"].fillna("").astype(str)
    df["class_label"] = df["class_label"].astype(str).str.strip()
    df["id"] = df["split"] + ":" + df.groupby("split").cumcount().astype(str).str.zfill(5)
    return df


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results_dir", required=True, help="baseline v2 çıktıları (doğrulama için)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--local_hf_dir", default=None, help="test: train/dev parquet klasörü")
    a = ap.parse_args(argv)
    import joblib
    import sklearn

    path = os.path.join(a.out, "model.joblib")
    if os.path.exists(path):
        raise SystemExit(f"zaten var, üzerine yazılmaz: {path}")
    df = load_train_dev(a.local_hf_dir)
    train, dev = df[df.split == "train"], df[df.split == "dev"]
    print(f"train {len(train)} | dev {len(dev)} (test indirilmedi)")
    t0 = time.time()
    model = build_pipeline().fit(train.tweet_text.map(preprocess).values, train.class_label.values)
    fit_s = round(time.time() - t0, 1)

    pred = pd.read_csv(os.path.join(a.results_dir, "dev_predictions.csv"), dtype={"id": str, "text_sha1": str})
    sc = pd.read_csv(os.path.join(a.results_dir, "dev_decision_scores.csv"), dtype={"id": str})
    dev = dev.set_index("id").loc[pred.id]
    sha = dev.tweet_text.map(lambda t: hashlib.sha1(t.encode("utf-8")).hexdigest()[:12]).values
    if (sha != pred.text_sha1.values).any():
        raise SystemExit("dev metin özetleri kayıtlı tahminlerle uyuşmuyor")
    Xdv = dev.tweet_text.map(preprocess).values
    new_pred = model.predict(Xdv)
    new_sc = model.decision_function(Xdv)
    cols = [f"score_{c}" for c in model.classes_]
    old_sc = sc.set_index("id").loc[pred.id, cols].values
    n_diff = int((new_pred != pred.pred.values).sum())
    max_abs = float(np.abs(new_sc - old_sc).max())
    print(f"dev tahmin farkı: {n_diff}/{len(pred)} | karar skoru en büyük mutlak fark: {max_abs:.2e} | eğitim {fit_s} s")
    if n_diff or max_abs > 1e-6:
        raise SystemExit("Yeniden eğitilen model baseline v2 ile birebir değil; KAYDEDİLMEDİ.")

    os.makedirs(a.out, exist_ok=True)
    tmp = path + f".tmp-{os.getpid()}"
    joblib.dump(model, tmp); os.replace(tmp, path)
    atomic_write_json(os.path.join(a.out, "model_info.json"), {
        "model": "TF-IDF (word 1-2, char_wb 2-5) + LinearSVC", "config": CONFIG, "seed": SEED,
        "classes": list(model.classes_), "trained_on": f"HumAID-all train ({len(train)})", "data_revision": REVISION,
        "verified_against": {"dev_predictions_sha256": sha256_file(os.path.join(a.results_dir, "dev_predictions.csv")),
                             "dev_prediction_mismatches": n_diff, "max_abs_score_diff": max_abs},
        "model_sha256": sha256_file(path), "fit_seconds": fit_s, "python": sys.version.split()[0],
        "platform": platform.platform(), "scikit_learn": sklearn.__version__,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    print(f"kaydedildi: {path}")


if __name__ == "__main__":
    main()
