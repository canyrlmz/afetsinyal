"""Veri okuma kontrolü (model yok, deney yok, hiçbir dosya yazılmaz).

1) Baseline v2 dosyalarının SHA-256'sı `docs/baseline_v2.sha256` ile karşılaştırılır.
2) dev-A, io_v2.load_part ile şema doğrulamalı okunur (dev-B okunmaz).
3) Dev metinleri (yalnızca HumAID validation/dev parquet'i; train ve test indirilmez) yüklenir ve her dev-A satırının
   text_sha1 özeti attach_texts ile doğrulanır.

Kullanım:
  python scripts/check_data.py --results_dir D:/HumAID/results/baseline_v2 [--local_hf_dir <parquet klasörü>]
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import URGENT_LABEL                                  # noqa: E402
from agent.checkpoint import sha256_file                        # noqa: E402
from agent.hf_data import load_dev_texts                        # noqa: E402
from agent.io_v2 import attach_texts, load_part                 # noqa: E402

MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "baseline_v2.sha256")


def check_manifest(results_dir: str, manifest: str = MANIFEST) -> list:
    bad = []
    with open(manifest, encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            digest, name = line.split(maxsplit=1)
            path = os.path.join(results_dir, name.strip().lstrip("*"))
            if not os.path.exists(path):
                bad.append(f"eksik: {name.strip()}")
            elif sha256_file(path) != digest:
                bad.append(f"SHA-256 farklı: {name.strip()}")
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results_dir", required=True)
    ap.add_argument("--local_hf_dir", default=None)
    a = ap.parse_args(argv)

    bad = check_manifest(a.results_dir)
    print("baseline v2 SHA-256:", "TAMAM" if not bad else bad)
    devA, classes = load_part(a.results_dir, "A")
    print(f"dev-A: {len(devA)} satır | {len(classes)} sınıf | gerçek acil: {int((devA.true == URGENT_LABEL).sum())}")
    texts = load_dev_texts(local_dir=a.local_hf_dir)
    print(f"dev metinleri: {len(texts)} satır (yalnızca validation/dev dosyası)")
    m = attach_texts(devA, texts)
    print(f"metin eşleşmesi: {len(m)}/{len(devA)} dev-A satırında text_sha1 doğrulandı")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
