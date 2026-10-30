"""run_devA_pool.py uçtan uca testi — sentetik v2 dosyaları + yerel dev parquet + MockLLM. Gerçek performans değildir."""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U = "requests_or_urgent_needs"
LABELS = ["caution_and_advice", "displaced_people_and_evacuations", "infrastructure_and_utility_damage",
          "injured_or_dead_people", "missing_or_found_people", "not_humanitarian", "other_relevant_information",
          U, "rescue_volunteering_or_donation_effort", "sympathy_and_support"]


def make(tmp, n=400):
    rng = np.random.default_rng(5)
    true = rng.choice(LABELS, size=n, p=[.08, .06, .1, .09, .02, .05, .18, .08, .22, .12])
    texts = [(f"need water urgently {i}" if t == U and i % 2 else f"report number {i}") for i, t in enumerate(true)]
    scores = rng.normal(size=(n, len(LABELS)))
    scores[:, LABELS.index(U)] += np.where(true == U, 1.2, 0)
    pred = np.array([LABELS[j] for j in scores.argmax(1)])
    ids = [f"dev:{i:05d}" for i in range(n)]
    sha = [hashlib.sha1(t.encode()).hexdigest()[:12] for t in texts]
    part = np.where(np.arange(n) % 2 == 0, "A", "B")
    res = tmp / "results_baseline_v2"; res.mkdir()
    pd.DataFrame({"id": ids, "text_sha1": sha, "part": part, "true": true, "pred": pred}).to_csv(res / "dev_predictions.csv", index=False)
    sc = pd.DataFrame(scores, columns=[f"score_{c}" for c in LABELS]); sc.insert(0, "id", ids); sc.insert(1, "part", part)
    sc.to_csv(res / "dev_decision_scores.csv", index=False)
    pd.DataFrame({"id": ids, "text_sha1": sha, "part": part}).to_csv(res / "dev_split_A_B.csv", index=False)
    hf = tmp / "hf" / "default"; hf.mkdir(parents=True)
    pd.DataFrame({"tweet_text": texts, "class_label": true}).to_parquet(hf / "dev.parquet")
    (hf / "test.parquet").write_bytes(b"NOT A PARQUET")              # okunursa hata
    return res, tmp / "hf", ids, part


def run(res, hf, out, *extra):
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "run_devA_pool.py"), "--results_dir", str(res),
                           "--local_hf_dir", str(hf), "--out", str(out), "--mock", "--chunk", "7", *extra],
                          capture_output=True, text=True)


def test_end_to_end_mock_pool(tmp_path):
    res, hf, ids, part = make(tmp_path)
    out = tmp_path / "run"
    p = run(res, hf, out, "--include_r2")
    assert p.returncode == 0, p.stderr[-2000:]
    rec = pd.read_csv(out / "records.csv"); cfg = json.load(open(out / "run_config.json"))
    devA_ids = {i for i, pt in zip(ids, part) if pt == "A"}
    assert set(rec.id) <= devA_ids                                   # dev-B hiç işlenmedi
    assert rec.id.is_unique and cfg["backend_is_mock"] is True and cfg["split"] == "devA"
    assert (rec.route_reason == "R1").sum() == cfg["pool_size"] == round(200 * 0.20)
    t = pd.read_csv(out / "devA_budget_table.csv")
    assert list(t.budget) == [0.0, 0.02, 0.05, 0.10, 0.20] and (t.routed.diff().dropna() >= 0).all()
    assert "MockLLM" in p.stdout

def test_resume_skips_done_and_rejects_changed_config(tmp_path):
    res, hf, _, _ = make(tmp_path)
    out = tmp_path / "run"
    assert run(res, hf, out).returncode == 0
    n1 = len(pd.read_csv(out / "records.csv"))
    p2 = run(res, hf, out)
    assert p2.returncode == 0 and "kalan: 0" in p2.stdout and len(pd.read_csv(out / "records.csv")) == n1
    p3 = run(res, hf, out, "--prompt", "v0.1")
    assert p3.returncode != 0 and "farklı yapılandırma" in (p3.stdout + p3.stderr)
