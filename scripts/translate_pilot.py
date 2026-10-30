"""Çeviri pilotu: HumAID train'den deprem tweet'leri seçip İngilizce → Türkçe makine çevirisi (yerel, CPU).

Amaç kaliteye bakmak; model eğitimi yok. Yalnızca train bölmesi okunur (dev ve test kullanılmaz).
Çeviri modeli: Helsinki-NLP/opus-mt-tc-big-en-tr (CC-BY-4.0), commit'e sabit.
Çıktı: --out altında YENİ klasör (pilot.csv + meta.json); mevcut dosyaların üzerine yazılmaz.

  python scripts/translate_pilot.py --out D:/HumAID/results/translation_pilot --n 50
"""
from __future__ import annotations

# Windows: pyarrow (pandas üzerinden) sentencepiece'ten önce yüklenirse süreç çöküyor (segfault, DLL çakışması);
# bu yüzden sentencepiece her şeyden önce içe aktarılır.
import sentencepiece  # noqa: F401  isort: skip

import argparse
import os
import re
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.checkpoint import atomic_write_bytes, atomic_write_json   # noqa: E402

MT_MODEL = "Helsinki-NLP/opus-mt-tc-big-en-tr"
MT_REVISION = "e539fc16a8"            # kısa commit; tam hash meta.json'a yazılır
QUAKE = re.compile(r"earthquake|quake|#deprem|terremoto|sismo|temblor", re.I)
URGENT = "requests_or_urgent_needs"


def clean_for_mt(s: str) -> str:
    """Çeviri öncesi: RT öneki ve URL'ler atılır, kullanıcı adları maskelenir, &amp; düzeltilir."""
    s = re.sub(r"^\s*RT\s+@\w+\s*:?\s*", "", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"@\w+", "@user", s)
    s = s.replace("&amp;", "&")
    return re.sub(r"\s+", " ", s).strip()


def pick(train: pd.DataFrame, n: int, seed: int = 42) -> pd.DataFrame:
    """Deprem tweet'lerinden; acil sınıfa ağırlık verilerek, sınıflara yayılmış örneklem."""
    q = train[train.tweet_text.str.contains(QUAKE)].copy()
    q["clean"] = q.tweet_text.map(clean_for_mt)
    q = q[q.clean.str.len() >= 25].drop_duplicates("clean")
    n_urg = min(n // 4, int((q.class_label == URGENT).sum()))
    urg = q[q.class_label == URGENT].sample(n_urg, random_state=seed)
    rest = q[q.class_label != URGENT]
    per = max(1, (n - n_urg) // rest.class_label.nunique())
    other = rest.groupby("class_label", group_keys=False).apply(lambda g: g.sample(min(per, len(g)), random_state=seed))
    out = pd.concat([urg, other])
    if len(out) < n:
        out = pd.concat([out, rest.drop(other.index).sample(n - len(out), random_state=seed)])
    return out.head(n), len(q)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--batch", type=int, default=8)
    a = ap.parse_args(argv)
    from huggingface_hub import HfApi, hf_hub_download
    import torch
    from transformers import MarianMTModel, MarianTokenizer
    from agent.hf_data import REPO

    out = os.path.join(a.out, time.strftime("pilot_%Y%m%d_%H%M%S"))
    if os.path.exists(out):
        raise SystemExit(f"zaten var: {out}")
    train = pd.read_parquet(hf_hub_download(REPO, "default/train/0000.parquet", repo_type="dataset",
                                            revision="refs/convert/parquet"))
    train["id"] = ["train:" + str(i).zfill(5) for i in range(len(train))]
    sample, n_quake = pick(train, a.n)
    print(f"train {len(train)} | deprem tweet'i {n_quake} | örneklem {len(sample)}")

    full_rev = HfApi().model_info(MT_MODEL, revision=MT_REVISION).sha
    tok = MarianTokenizer.from_pretrained(MT_MODEL, revision=full_rev)
    model = MarianMTModel.from_pretrained(MT_MODEL, revision=full_rev).eval()
    torch.set_num_threads(4)
    texts, tr = sample.clean.tolist(), []
    t0 = time.time()
    for i in range(0, len(texts), a.batch):
        enc = tok(texts[i:i + a.batch], return_tensors="pt", padding=True, truncation=True, max_length=256)
        with torch.no_grad():
            gen = model.generate(**enc, num_beams=4, max_new_tokens=256)
        tr += tok.batch_decode(gen, skip_special_tokens=True)
        print(f"  {min(i + a.batch, len(texts))}/{len(texts)}", flush=True)
    secs = time.time() - t0
    sample = sample.assign(tr=tr)
    os.makedirs(out)
    atomic_write_bytes(os.path.join(out, "pilot.csv"), sample[["id", "class_label", "clean", "tr"]]
                       .rename(columns={"clean": "en"}).to_csv(index=False, lineterminator="\n").encode("utf-8"))
    atomic_write_json(os.path.join(out, "meta.json"), {
        "mt_model": MT_MODEL, "mt_revision": full_rev, "split": "train", "n": len(sample),
        "n_quake_tweets_in_train": n_quake, "seconds": round(secs, 1), "sec_per_tweet": round(secs / len(sample), 3),
        "decoding": {"num_beams": 4, "max_new_tokens": 256}, "torch": torch.__version__})
    print(f"{secs:.0f} s ({secs / len(sample):.2f} s/tweet) → {out}")


if __name__ == "__main__":
    main()
