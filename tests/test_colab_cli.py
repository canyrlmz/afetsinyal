"""scripts/colab.py testi — geçici bir HUMAID_ROOT içinde, MockLLM ve yerel sentetik veriyle. Gerçek model yok."""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_run_devA_pool import make      # noqa: E402


def cli(root, hf, *args):
    env = dict(os.environ, HUMAID_ROOT=str(root), HUMAID_LOCAL_HF_DIR=str(hf))
    for k in ("HUMAID_RESULTS_DIR", "HUMAID_RUNS_DIR"):     # env_local/kaggle_run ortamı testteki geçici köke sızmasın
        env.pop(k, None)
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "colab.py"), *args], capture_output=True, text=True, env=env)


def test_colab_run_diagnose_list(tmp_path):
    res, hf, _, _ = make(tmp_path)
    root = tmp_path / "drive"; root.mkdir(); shutil.move(str(res), root / "results_baseline_v2")
    p = cli(root, hf, "run", "devA_mock", "--prompt", "v0.4", "--mock")
    assert p.returncode == 0, p.stdout[-1500:] + p.stderr[-1500:]
    run = root / "agent_runs" / "devA_mock"
    cfg = json.load(open(run / "run_config.json"))
    assert cfg["schema_mode"] == "soft" and cfg["rule"] == "need_evidence" and cfg["backend_is_mock"] is True
    assert len(os.listdir(run / "diagnosis")) == 1                         # run sonrası otomatik tanı
    p2 = cli(root, hf, "list")
    assert "devA_mock" in p2.stdout and "need_evidence" in p2.stdout
    p3 = cli(root, hf, "run", "devA_mock", "--prompt", "v0.2", "--mock")    # aynı klasör, farklı yapılandırma
    assert p3.returncode != 0
    assert cli(root, hf, "diagnose", "yok_boyle_bir_deney").returncode != 0


def test_colab_run_r2_small_budget_with_custom_budgets(tmp_path):
    res, hf, _, _ = make(tmp_path)
    root = tmp_path / "drive"; root.mkdir(); shutil.move(str(res), root / "results_baseline_v2")
    p = cli(root, hf, "run", "r2", "--prompt", "v0.4", "--mock", "--include_r2", "--budget_max", "0.05",
            "--budgets", "0.02,0.05")
    assert p.returncode == 0, p.stdout[-1500:] + p.stderr[-1500:]
    run = root / "agent_runs" / "r2"
    s = json.load(open(run / "summary.json", encoding="utf-8"))
    cfg = json.load(open(run / "run_config.json", encoding="utf-8"))
    assert cfg["r2_size"] > 0 and s["R2"]["n"] == cfg["r2_size"] and cfg["pool_size"] == round(200 * 0.05)
    assert len(os.listdir(run / "diagnosis")) == 1                         # tanı da aynı bütçelerle çalıştı
