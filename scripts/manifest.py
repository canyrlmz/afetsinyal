"""Klasör SHA-256 manifestosu: aktarım öncesi oluştur, aktarım sonrası doğrula (Windows, Linux, Kaggle, RunPod).

  python scripts/manifest.py make   <klasör> --out <manifest.sha256> [--exclude .git --exclude __pycache__]
  python scripts/manifest.py verify <klasör> <manifest.sha256> [--allow_extra]

Biçim `sha256sum` ile uyumludur (`<özet> *<göreli/yol>`, yol ayırıcı her zaman '/'); Linux'ta
`sha256sum -c` ile de doğrulanabilir. Hiçbir dosyayı değiştirmez veya silmez; yalnızca --out dosyasını yazar.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.checkpoint import atomic_write_bytes, sha256_file    # noqa: E402

DEFAULT_EXCLUDE = {".git", "__pycache__", ".pytest_cache"}


def walk(root: str, exclude=DEFAULT_EXCLUDE) -> list:
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in exclude)
        for f in sorted(files):
            if ".tmp-" in f:                                     # yarım kalmış atomik yazma artığı
                continue
            out.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/"))
    return out


def make(root: str, out: str, exclude=DEFAULT_EXCLUDE) -> int:
    out_abs = os.path.abspath(out)
    rel = [r for r in walk(root, exclude) if os.path.abspath(os.path.join(root, r)) != out_abs]
    lines = [f"{sha256_file(os.path.join(root, r))} *{r}\n" for r in rel]
    atomic_write_bytes(out, "".join(lines).encode("utf-8"))
    return len(lines)


def verify(root: str, manifest: str, allow_extra: bool = False) -> list:
    expected = {}
    with open(manifest, encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                digest, name = line.rstrip("\n").split(" ", 1)
                expected[name.lstrip("*")] = digest
    problems = []
    for rel, digest in expected.items():
        p = os.path.join(root, *rel.split("/"))
        if not os.path.exists(p):
            problems.append(f"eksik: {rel}")
        elif sha256_file(p) != digest:
            problems.append(f"farklı: {rel}")
    if not allow_extra:
        man_abs = os.path.abspath(manifest)
        for rel in walk(root):
            if rel not in expected and os.path.abspath(os.path.join(root, rel)) != man_abs:
                problems.append(f"manifestoda yok: {rel}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("make"); m.add_argument("root"); m.add_argument("--out", required=True)
    m.add_argument("--exclude", action="append", default=None)
    v = sp.add_parser("verify"); v.add_argument("root"); v.add_argument("manifest"); v.add_argument("--allow_extra", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "make":
        n = make(a.root, a.out, set(a.exclude) | DEFAULT_EXCLUDE if a.exclude else DEFAULT_EXCLUDE)
        print(f"{n} dosya → {a.out}")
        return 0
    problems = verify(a.root, a.manifest, a.allow_extra)
    print("DOĞRULANDI" if not problems else "\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
