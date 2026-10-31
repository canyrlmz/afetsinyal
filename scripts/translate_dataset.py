"""HumAID train + dev → Türkçe makine çevirisi (kesintiye dayanıklı; yerel CPU veya Kaggle GPU).

- Yalnızca train ve dev (validation) indirilir; test dosyası hiç indirilmez.
- Çeviri öncesi temizlik: agent/mt_prep.clean_for_mt; hashtag bölücü YALNIZCA train metinlerinden kurulur.
- Aynı temizlenmiş metin bir kez çevrilir (yinelenenler önbellekten).
- records.csv atomik olarak parça parça yazılır; aynı komut kaldığı yerden devam eder. run_config.json'daki model
  commit'i, temizlik kodunun özeti veya çözümleme ayarları değişirse devam reddedilir.

  python scripts/translate_dataset.py --out D:/HumAID/experiments/mt_full --splits train,dev
  python scripts/translate_dataset.py --out <dir> --ids_csv <pilot.csv>      # yalnızca seçili kimlikler
"""
from __future__ import annotations

import sentencepiece  # noqa: F401  isort: skip  (Windows: pyarrow'dan önce yüklenmeli, aksi hâlde segfault)

import argparse
import hashlib
import inspect
import os
import platform
import sys
import time

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from agent import mt_prep                                              # noqa: E402
from agent.checkpoint import (CheckpointError, append_records, atomic_write_json, load_records,  # noqa: E402
                              read_json, write_progress)
from train_baseline_model import load_train_dev                        # noqa: E402

MT_MODEL = "Helsinki-NLP/opus-mt-tc-big-en-tr"
MT_REVISION = "e539fc16a8"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--splits", default="train,dev")
    ap.add_argument("--ids_csv", default=None, help="yalnızca bu CSV'deki 'id' sütunundaki kimlikleri çevir")
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--chunk", type=int, default=512, help="kaç benzersiz metinde bir diske yazılır")
    ap.add_argument("--beams", type=int, default=4)
    ap.add_argument("--max_new_tokens", type=int, default=256)
    ap.add_argument("--no_repeat_ngram", type=int, default=4,
                    help="aynı n-gram çıktıda iki kez üretilmez (v1: büyük harfli tweet'lerde tekrar döngüsü); 0 = kapalı")
    ap.add_argument("--device", default=None)
    ap.add_argument("--fp16", action="store_true", help="yalnızca CUDA")
    ap.add_argument("--local_hf_dir", default=None)
    a = ap.parse_args(argv)
    import torch
    from huggingface_hub import HfApi
    from transformers import MarianMTModel, MarianTokenizer

    df = load_train_dev(a.local_hf_dir)
    seg = mt_prep.Segmenter(df[df.split == "train"].tweet_text)          # bölücü yalnızca train'den
    df = df[df.split.isin(a.splits.split(","))].copy()
    if a.ids_csv:
        df = df[df.id.isin(set(pd.read_csv(a.ids_csv, dtype={"id": str}).id))]
    df["en_clean"] = df.tweet_text.map(lambda t: mt_prep.clean_for_mt(t, seg))

    device = a.device or ("cuda" if torch.cuda.is_available() else "cpu")
    revision = HfApi().model_info(MT_MODEL, revision=MT_REVISION).sha
    prep_hash = hashlib.sha256(inspect.getsource(mt_prep).encode("utf-8")).hexdigest()[:16]
    cfg = {"mt_model": MT_MODEL, "mt_revision": revision, "prep_sha": prep_hash, "splits": a.splits,
           "ids_csv": os.path.basename(a.ids_csv) if a.ids_csv else None, "n_rows": int(len(df)),
           "beams": a.beams, "max_new_tokens": a.max_new_tokens, "no_repeat_ngram": a.no_repeat_ngram, "fp16": bool(a.fp16 and device == "cuda"),
           "device": device, "segmenter_vocab": len(seg.counts)}
    os.makedirs(a.out, exist_ok=True)
    cfg_path = os.path.join(a.out, "run_config.json")
    if os.path.exists(cfg_path):
        old = read_json(cfg_path)
        diff = {k: (old.get(k), v) for k, v in cfg.items() if k != "device" and old.get(k) != v}
        if diff:
            raise SystemExit(f"Bu klasörde farklı yapılandırmayla başlamış bir çeviri var: {diff}. Yeni bir --out kullanın.")
    atomic_write_json(cfg_path, {**cfg, "python": sys.version.split()[0], "platform": platform.platform(),
                                 "torch": torch.__version__})

    rec_path = os.path.join(a.out, "records.csv")
    try:
        done_df = load_records(rec_path)
    except CheckpointError as e:
        raise SystemExit(f"Kayıt dosyası doğrulanamadı: {e}")
    cache = {} if done_df is None else dict(zip(done_df.en_clean.fillna(""), done_df.tr.fillna("")))
    done = set() if done_df is None else set(done_df.id)
    todo = df[~df.id.isin(done)]
    uniq = [t for t in dict.fromkeys(todo.en_clean) if t not in cache]
    print(f"satır {len(df)} | tamamlanmış {len(done)} | kalan {len(todo)} | çevrilecek benzersiz metin {len(uniq)} | {device}",
          flush=True)

    tok = MarianTokenizer.from_pretrained(MT_MODEL, revision=revision)
    model = MarianMTModel.from_pretrained(MT_MODEL, revision=revision).to(device).eval()
    if cfg["fp16"]:
        model = model.half()
    t0 = time.time()
    retried = set()
    for c in range(0, max(len(uniq), 1), a.chunk):
        part = uniq[c:c + a.chunk]
        # Uzunluğa göre sıralı yığınlar: dolgu (padding) azalır, GPU'da belirgin hızlanma.
        for i0 in range(0, len(part), a.batch):
            batch = sorted(part, key=len)[i0:i0 + a.batch]
            nonempty = [t for t in batch if t]
            if nonempty:
                enc = tok(nonempty, return_tensors="pt", padding=True, truncation=True, max_length=256).to(device)
                with torch.no_grad():
                    gen = model.generate(**enc, num_beams=a.beams, max_new_tokens=a.max_new_tokens,
                                         no_repeat_ngram_size=a.no_repeat_ngram)
                out = dict(zip(nonempty, tok.batch_decode(gen, skip_special_tokens=True)))
                # Kaynakta olmayan tek kelime döngüsü ("önce önce önce önce") → yalnızca o metin, 2-gram engeliyle yeniden.
                loops = [t for t in nonempty if mt_prep.has_word_loop(out[t]) and not mt_prep.has_word_loop(t, 3)]
                if loops:
                    enc = tok(loops, return_tensors="pt", padding=True, truncation=True, max_length=256).to(device)
                    with torch.no_grad():
                        gen = model.generate(**enc, num_beams=a.beams, max_new_tokens=a.max_new_tokens,
                                             no_repeat_ngram_size=2)
                    out.update(zip(loops, tok.batch_decode(gen, skip_special_tokens=True)))
                    retried.update(loops)
                cache.update(out)
            cache.update({t: "" for t in batch if not t})
        ready = todo[todo.en_clean.isin(cache) & ~todo.id.isin(done)]
        if len(ready):
            rows = ready[["id", "split", "class_label", "en_clean"]].assign(
                tr=ready.en_clean.map(cache), mt_retry=ready.en_clean.isin(retried).astype(int))
            n_done = append_records(rec_path, rows)
            done |= set(ready.id)
            write_progress(a.out, n_done, len(df), t0)
        el = time.time() - t0
        k = min(c + a.chunk, len(uniq))
        print(f"  {k}/{len(uniq)} benzersiz ({el:.0f} s, kalan ~{el / max(k, 1) * (len(uniq) - k) / 60:.0f} dk)", flush=True)
    print(f"bitti: {len(done)}/{len(df)} satır, {time.time() - t0:.0f} s, döngü nedeniyle yeniden çevrilen {len(retried)}")


if __name__ == "__main__":
    main()
