"""Kaggle Notebooks giriş noktası (T4). Not defteri yalnızca bu betiği çağırır.

Adımlar (her biri başarısızsa DURUR):
  1) /kaggle/input altında aktarım paketini bul (MANIFEST.sha256 + BUNDLE_INFO.json); birden fazla aday → dur.
  2) Paketi çalışma klasörüne kopyala (varsa yalnızca doğrula) ve SHA-256 manifestosunu doğrula.
  3) Önceki bir sürümün çıktısı girdi olarak eklendiyse experiments/<ad> klasörünü devam için kopyala
     (kendi manifestosu varsa doğrulanır; mevcut klasörün üzerine yazılmaz).
  4) Paket kurulumu (requirements-gpu.txt), check_data.py (baseline SHA-256 + dev-A metin SHA-1) ve pytest.
  5) --mode smoke | full ise: Qwen çalıştırması (colab.py run). --mode check modelsizdir (varsayılan).
  6) Çalıştırma sonrası experiments/<ad>/MANIFEST.sha256 yazılır (geri indirme doğrulaması için).

Model önbelleği /kaggle/working DIŞINDA tutulur (çıktıya 3 GB model girmesin). Test kümesi hiçbir adımda okunmaz.

  python kaggle_run.py --mode check
  python kaggle_run.py --mode smoke --name devA_v04_t4_smoke
  python kaggle_run.py --mode full  --name devA_v04_t4 --revision <smoke'ta kaydedilen model_commit>
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import manifest                                                   # noqa: E402


def stop(msg: str):
    print(f"\n⛔ DURDU: {msg}", flush=True)
    sys.exit(2)


def sh(args, env=None, cwd=None) -> int:
    print("$", " ".join(args), flush=True)
    return subprocess.run(args, env=env, cwd=cwd).returncode


def find_bundle(input_root: str) -> str:
    cands = sorted({os.path.dirname(p) for p in glob.glob(os.path.join(input_root, "**", "BUNDLE_INFO.json"), recursive=True)
                    if os.path.exists(os.path.join(os.path.dirname(p), "MANIFEST.sha256"))})
    if not cands:
        stop(f"{input_root} altında aktarım paketi (BUNDLE_INFO.json + MANIFEST.sha256) bulunamadı. "
             "Kaggle'da 'Add Input' ile özel dataset'i ekleyin.")
    if len(cands) > 1:
        stop("Birden fazla paket bulundu; yalnızca birini girdi olarak ekleyin:\n  " + "\n  ".join(cands))
    return cands[0]


def install_bundle(src: str, work: str) -> dict:
    info = json.load(open(os.path.join(src, "BUNDLE_INFO.json"), encoding="utf-8"))
    if os.path.exists(work):
        old = os.path.join(work, "BUNDLE_INFO.json")
        if not os.path.exists(old) or json.load(open(old, encoding="utf-8")).get("commit") != info.get("commit"):
            stop(f"{work} başka bir paketle dolu. Yeni oturum açın veya farklı --work verin.")
        print(f"Paket zaten kurulu: {work}")
    else:
        tmp = work + ".tmp-copy"
        if os.path.exists(tmp):
            stop(f"Yarım kalmış kopya var: {tmp}. Elle inceleyin.")
        shutil.copytree(src, tmp)
        os.replace(tmp, work)
    problems = manifest.verify(work, os.path.join(work, "MANIFEST.sha256"), allow_extra=True)
    if problems:
        stop("Paket manifestosu doğrulanamadı:\n  " + "\n  ".join(problems[:20]))
    print(f"Paket DOĞRULANDI — commit {info.get('commit')} ({info.get('created_utc')})")
    return info


def resume_previous(input_root: str, runs: str, name: str) -> None:
    dst = os.path.join(runs, name)
    prev = [os.path.dirname(p) for p in glob.glob(os.path.join(input_root, "**", "experiments", name, "run_config.json"),
                                                  recursive=True)]
    if not prev:
        return
    if len(prev) > 1:
        stop("Önceki çıktılarda aynı adlı birden fazla deney var:\n  " + "\n  ".join(prev))
    if os.path.exists(dst):
        print(f"Devam: {dst} zaten var; önceki çıktı kopyalanmadı ({prev[0]}).")
        return
    man = os.path.join(prev[0], "MANIFEST.sha256")
    if os.path.exists(man):
        problems = manifest.verify(prev[0], man, allow_extra=True)
        if problems:
            stop("Önceki çıktının manifestosu tutmuyor:\n  " + "\n  ".join(problems[:20]))
    os.makedirs(runs, exist_ok=True)
    shutil.copytree(prev[0], dst, ignore=shutil.ignore_patterns("MANIFEST.sha256"))
    print(f"Devam için önceki çıktı kopyalandı: {prev[0]} → {dst}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["check", "smoke", "full", "translate"], default="check")
    ap.add_argument("--name", default=None, help="deney adı (smoke/full için zorunlu)")
    ap.add_argument("--prompt", default="v0.4")
    ap.add_argument("--revision", default=None, help="model commit'i (full çalıştırmada önerilir)")
    ap.add_argument("--chunk", type=int, default=10)
    ap.add_argument("--budget_max", type=float, default=None, help="R1 havuz bütçesi (verilmezse colab.py varsayılanı 0.20)")
    ap.add_argument("--budgets", default=None, help="raporlanan bütçeler, ör. 0.01,0.02 (budget_max'ı aşmamalı)")
    ap.add_argument("--include_r2", action="store_true", help="ML'in acil dediği dev-A mesajlarını da LLM'e doğrulat")
    ap.add_argument("--model", default=None, help="verilmezse Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--quant", default=None, choices=["4bit"])
    ap.add_argument("--input_root", default="/kaggle/input")
    ap.add_argument("--work", default="/kaggle/working/HumAID")
    ap.add_argument("--hf_home", default="/tmp/hf_cache", help="model/veri önbelleği (çıktı klasörü dışında)")
    ap.add_argument("--no_install", action="store_true")
    ap.add_argument("--skip_tests", action="store_true")
    a = ap.parse_args(argv)
    if a.mode != "check" and not a.name:
        stop("--mode smoke/full için --name gerekli")

    src = find_bundle(a.input_root)
    install_bundle(src, a.work)
    project = os.path.join(a.work, "humaid_agent")
    results = os.path.join(a.work, "results", "baseline_v2")
    runs = os.path.join(a.work, "experiments")
    env = dict(os.environ, HUMAID_ROOT=a.work, HUMAID_RESULTS_DIR=results, HUMAID_RUNS_DIR=runs, HF_HOME=a.hf_home,
               HF_HUB_DISABLE_TELEMETRY="1", PYTHONUTF8="1", TOKENIZERS_PARALLELISM="false")
    if a.name:
        resume_previous(a.input_root, runs, a.name)

    if not a.no_install and sh([sys.executable, "-m", "pip", "install", "-q", "-r",
                                os.path.join(project, "requirements-gpu.txt")], env) != 0:
        stop("paket kurulumu başarısız (Kaggle'da Settings → Internet açık mı?)")
    if sh([sys.executable, os.path.join(project, "scripts", "check_data.py"), "--results_dir", results], env) != 0:
        stop("veri kontrolü başarısız")
    # cwd ve rootdir proje klasörü: Windows'ta farklı sürücüden çağrıldığında pytest'in sürücü kökünü taraması önlenir.
    if not a.skip_tests and sh([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", project,
                                os.path.join(project, "tests")], env, cwd=project) != 0:
        stop("testler başarısız")
    if a.mode == "check":
        print("\n✅ Kontrol tamam (model çalıştırılmadı).")
        return 0

    sh(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv"], env)
    if a.mode == "translate":                       # HumAID train+dev → Türkçe (test indirilmez)
        args = [sys.executable, os.path.join(project, "scripts", "translate_dataset.py"), "--out", os.path.join(runs, a.name),
                "--splits", "train,dev", "--fp16", "--batch", "64", "--chunk", "2048"]
        return finish(sh(args, env), os.path.join(runs, a.name))
    args = [sys.executable, os.path.join(project, "scripts", "colab.py"), "run", a.name, "--prompt", a.prompt,
            "--dtype", "float16", "--chunk", str(a.chunk)]
    if a.mode == "smoke":
        args.append("--smoke")
    if a.revision:
        args += ["--revision", a.revision]
    if a.budget_max is not None and a.mode == "full":
        args += ["--budget_max", str(a.budget_max)]
    if a.budgets and a.mode == "full":
        args += ["--budgets", a.budgets]
    if a.include_r2:
        args.append("--include_r2")
    if a.model:
        args += ["--model", a.model]
    if a.quant:
        args += ["--quant", a.quant]
    return finish(sh(args, env), os.path.join(runs, a.name))


def finish(rc: int, run_dir: str) -> int:
    if os.path.isdir(run_dir):
        n = manifest.make(run_dir, os.path.join(run_dir, "MANIFEST.sha256"))
        print(f"Deney manifestosu yazıldı ({n} dosya): {run_dir}/MANIFEST.sha256")
        cfg = os.path.join(run_dir, "run_config.json")
        if os.path.exists(cfg):
            c = json.load(open(cfg, encoding="utf-8"))
            print(f"cihaz={c.get('device')} model_commit={c.get('model_commit')} dtype={c.get('dtype')}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
