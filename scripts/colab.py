"""Colab için tek giriş noktası. Kalıcı dosyalar Google Drive'da tutulur.

Klasör düzeni (HUMAID_ROOT, varsayılan /content/drive/MyDrive/humaid):
  humaid_agent/          proje kodu (bu depo)
  results_baseline_v2/   baseline v2 çıktıları (dev_predictions.csv, dev_decision_scores.csv, dev_split_A_B.csv, ...)
  agent_runs/<ad>/       her deney ayrı klasörde; mevcut bir klasöre farklı yapılandırmayla yazılamaz

Komutlar:
  python scripts/colab.py check                       ortam, GPU, dosyalar ve testler
  python scripts/colab.py diagnose <ad>               kayıtlı çalıştırmayı yeniden puanla (model çağrısı yok)
  python scripts/colab.py run <ad> --prompt v0.4      dev-A tam havuz deneyi (+ ardından otomatik tanı)
  python scripts/colab.py run <ad> --prompt v0.4 --smoke    23 mesajlık duman testi
  python scripts/colab.py list                        deneyleri listele
Test kümesi ve dev-B hiçbir komutta okunmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
ROOT = os.environ.get("HUMAID_ROOT", os.path.dirname(PROJECT))
# Yerel/bulut düzeni farklıysa (ör. D:/HumAID/results/baseline_v2, D:/HumAID/experiments) ortam değişkeniyle verilir.
RESULTS = os.environ.get("HUMAID_RESULTS_DIR", os.path.join(ROOT, "results_baseline_v2"))
RUNS = os.environ.get("HUMAID_RUNS_DIR", os.path.join(ROOT, "agent_runs"))
NEEDED = ["dev_predictions.csv", "dev_decision_scores.csv", "dev_split_A_B.csv"]


def sh(args):
    print("$", " ".join(args), flush=True)
    return subprocess.run(args).returncode


def check(_):
    print(f"Python {sys.version.split()[0]} | proje: {PROJECT} | kök: {ROOT}")
    try:
        import torch
        print("GPU:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "YOK (Runtime → Change runtime type → T4 GPU)")
    except ImportError:
        print("torch yüklü değil (yalnızca model çalıştırmak için gerekir)")
    miss = [f for f in NEEDED if not os.path.exists(os.path.join(RESULTS, f))]
    print("results_baseline_v2:", "tamam" if not miss else f"EKSİK {miss} → {RESULTS}")
    import importlib.util
    if importlib.util.find_spec("pytest") is None:
        sh([sys.executable, "-m", "pip", "install", "-q", "pytest"])
    rc = sh([sys.executable, "-m", "pytest", "-q", os.path.join(PROJECT, "tests")])
    print("Testler:", "GEÇTİ" if rc == 0 else "BAŞARISIZ — çıktıyı gönderin")
    return rc


LOCAL_HF = os.environ.get("HUMAID_LOCAL_HF_DIR")       # yalnızca testler: dev metinleri yerel parquet klasöründen


def diagnose(a):
    run_dir = os.path.join(RUNS, a.name)
    if not os.path.exists(os.path.join(run_dir, "records.csv")):
        sys.exit(f"Bulunamadı: {run_dir}/records.csv")
    args = [sys.executable, os.path.join(HERE, "diagnose_run.py"), "--run_dir", run_dir]
    if all(os.path.exists(os.path.join(RESULTS, f)) for f in NEEDED):
        args += ["--results_dir", RESULTS]
        if getattr(a, "budgets", None):
            args += ["--budgets", a.budgets]
        if LOCAL_HF:
            args += ["--local_hf_dir", LOCAL_HF]
    return sh(args)


def run(a):
    out = os.path.join(RUNS, a.name)
    args = [sys.executable, os.path.join(HERE, "run_devA_pool.py"), "--results_dir", RESULTS, "--out", out,
            "--prompt", a.prompt, "--model", a.model]
    if a.smoke:
        args += ["--budget_max", "0.006", "--budgets", "0.005"]
    else:
        args += ["--budget_max", str(a.budget_max)]
    for flag in ["rule", "schema"]:
        if getattr(a, flag):
            args += [f"--{flag}", getattr(a, flag)]
    for flag in ["dtype", "device", "revision", "threads", "chunk", "budgets", "quant"]:
        if getattr(a, flag) is not None:
            args += [f"--{flag}", str(getattr(a, flag))]
    if a.include_r2:
        args.append("--include_r2")
    if a.mock:
        args.append("--mock")
    if LOCAL_HF:
        args += ["--local_hf_dir", LOCAL_HF]
    rc = sh(args)
    if rc == 0 and not a.smoke:
        rc = diagnose(a)
    return rc


def list_runs(_):
    if not os.path.isdir(RUNS):
        print("Henüz deney yok:", RUNS); return 0
    for n in sorted(os.listdir(RUNS)):
        p = os.path.join(RUNS, n, "run_config.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                c = json.load(f)
            print(f"{n:28s} prompt={c.get('prompt_version')} rule={c.get('rule')} schema={c.get('schema_mode', 'strict')} "
                  f"havuz={c.get('pool_size')} model={c.get('backend')}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("check").set_defaults(fn=check)
    sp.add_parser("list").set_defaults(fn=list_runs)
    d = sp.add_parser("diagnose"); d.add_argument("name"); d.add_argument("--budgets", default=None); d.set_defaults(fn=diagnose)
    r = sp.add_parser("run"); r.add_argument("name"); r.add_argument("--prompt", default="v0.4")
    r.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct"); r.add_argument("--budget_max", type=float, default=0.20)
    r.add_argument("--rule", default=None); r.add_argument("--schema", default=None)
    r.add_argument("--include_r2", action="store_true"); r.add_argument("--smoke", action="store_true")
    r.add_argument("--dtype", default=None, choices=["float16", "bfloat16", "float32"]); r.add_argument("--device", default=None)
    r.add_argument("--revision", default=None, help="model commit'i (sabitlemek için)")
    r.add_argument("--quant", default=None, choices=["4bit"])
    r.add_argument("--threads", type=int, default=None); r.add_argument("--chunk", type=int, default=None)
    r.add_argument("--budgets", default=None, help="raporlanan bütçeler (budget_max'ı aşmamalı), ör. 0.01,0.02")
    r.add_argument("--mock", action="store_true", help="MockLLM (yalnızca yazılım testi; gerçek sonuç değildir)")
    r.set_defaults(fn=run)
    a = ap.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
