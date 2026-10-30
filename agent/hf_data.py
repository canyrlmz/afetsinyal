"""Dev metinlerinin yüklenmesi (Colab). Yalnızca dev dosyaları indirilir; train ve test indirilmez.

humaid_baseline_v2.ipynb ile aynı kimlik kuralı: dosyalar sıralı listelenir, dev dosyaları sırayla birleştirilir,
kimlik = "dev:" + 5 haneli sıra. Doğruluk, io_v2.attach_texts içindeki SHA-1 kontrolüyle ayrıca güvenceye alınır.
"""
from __future__ import annotations

import glob
import os
import re

import pandas as pd

SPLIT_WORDS = {"train": "train", "dev": "dev", "validation": "dev", "valid": "dev", "test": "test"}
REPO = "QCRI/HumAID-all"


def classify(path: str) -> str:
    parts = re.split(r"[/\\._-]+", path.lower())
    found = {SPLIT_WORDS[p] for p in parts if p in SPLIT_WORDS}
    return found.pop() if len(found) == 1 else ("ambiguous" if found else "unknown")


def load_dev_texts(local_dir: str | None = None, revision: str = "refs/convert/parquet") -> pd.DataFrame:
    """local_dir verilirse oradaki *.parquet dosyaları kullanılır (test için); yoksa Hugging Face'ten yalnızca dev indirilir."""
    if local_dir:
        files = sorted(os.path.relpath(f, local_dir) for f in glob.glob(os.path.join(local_dir, "**", "*.parquet"), recursive=True))
        fetch = lambda rel: os.path.join(local_dir, rel)                       # noqa: E731
    else:
        from huggingface_hub import hf_hub_download, list_repo_files
        files = sorted(f for f in list_repo_files(REPO, repo_type="dataset", revision=revision) if f.endswith(".parquet"))
        fetch = lambda rel: hf_hub_download(REPO, rel, repo_type="dataset", revision=revision)   # noqa: E731
    kinds = {f: classify(f) for f in files}
    bad = [f for f, k in kinds.items() if k in {"ambiguous", "unknown"}]
    if bad:
        raise ValueError(f"bölmesi belirlenemeyen dosya(lar): {bad}")
    dev_files = [f for f in files if kinds[f] == "dev"]
    if not dev_files:
        raise ValueError("dev dosyası bulunamadı")
    frames = []
    for f in dev_files:                                  # train ve test dosyaları bu döngüye girmez
        d = pd.read_parquet(fetch(f)); d.columns = [str(c).strip().lower() for c in d.columns]
        frames.append(d[["tweet_text"]])
    dev = pd.concat(frames, ignore_index=True)
    dev["tweet_text"] = dev["tweet_text"].fillna("").astype(str)
    dev["id"] = ["dev:" + str(i).zfill(5) for i in range(len(dev))]
    return dev[["id", "tweet_text"]]
