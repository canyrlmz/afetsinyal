"""Dev-A tam havuz değerlendirmesi.

ML'in acil demediği dev-A mesajları acil skor marjına göre sıralanır; en üstteki round(n_devA * budget_max) mesajın
TAMAMI LLM'e gönderilir (örnekleme yok). Böylece her bütçe (%2, %5, %10, %20) için kesin sayılar, yeniden
ağırlıklandırma gerekmeden hesaplanır. İsteğe bağlı olarak ML'in acil dediği dev-A mesajları (R2, doğrulama kolu) da
ayrıca değerlendirilir.

Yalnızca dev-A okunur (io_v2.load_part "A"); dev-B ve test kümesi okunmaz. Kesinti olursa aynı komut kaldığı yerden
devam eder (tamamlanan kimlikler atlanır).

Örnek (Colab):
  python scripts/run_devA_pool.py --results_dir /content/results_baseline_v2 --out /content/agent_runs/devA_v02 \
      --prompt v0.2 --rule urgent_consensus --model Qwen/Qwen2.5-1.5B-Instruct --budget_max 0.20
Test (mock, ağ yok):
  python scripts/run_devA_pool.py --results_dir <dir> --local_hf_dir <dir> --out <dir> --mock
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import URGENT_LABEL                                  # noqa: E402
from agent.decision import RULES
from agent.schema import SCHEMA_MODES                                # noqa: E402
from agent.hf_data import load_dev_texts                        # noqa: E402
from agent.io_v2 import attach_texts, load_part                 # noqa: E402
from agent.llm_backends import MockLLM                          # noqa: E402
from agent.pipeline import run_pipeline                         # noqa: E402
from agent.prompt import PROMPT_DEFAULTS, PROMPTS, REQUIRES_EVIDENCE, check_labels, prompt_hash   # noqa: E402
from agent.router import fit_tau                                # noqa: E402
from agent.sampling_eval import budget_table, prf               # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results_dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt", default="v0.2", choices=sorted(PROMPTS))
    ap.add_argument("--rule", default=None, choices=RULES, help="verilmezse prompt sürümünün önerilen kuralı")
    ap.add_argument("--schema", default=None, choices=SCHEMA_MODES, help="verilmezse prompt sürümünün önerilen modu")
    ap.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--max_new_tokens", type=int, default=160)
    ap.add_argument("--budget_max", type=float, default=0.20)
    ap.add_argument("--budgets", default="0.02,0.05,0.10,0.20")
    ap.add_argument("--include_r2", action="store_true", help="ML'in acil dediği dev-A mesajlarını da değerlendir")
    ap.add_argument("--chunk", type=int, default=25)
    ap.add_argument("--mock", action="store_true", help="MockLLM (yalnızca yazılım testi)")
    ap.add_argument("--local_hf_dir", default=None, help="test: dev metinleri yerel parquet klasöründen")
    a = ap.parse_args(argv)
    a.rule = a.rule or PROMPT_DEFAULTS[a.prompt]["rule"]
    a.schema = a.schema or PROMPT_DEFAULTS[a.prompt]["schema"]
    os.makedirs(a.out, exist_ok=True)

    devA, classes = load_part(a.results_dir, "A")                # yalnızca dev-A
    labels = check_labels(classes)
    devA = attach_texts(devA, load_dev_texts(local_dir=a.local_hf_dir))   # SHA-1 eşleşmesi zorunlu
    n = len(devA)
    is_urg_pred = devA.ml_pred == URGENT_LABEL
    ml_tp = int((is_urg_pred & (devA.true == URGENT_LABEL)).sum())
    ml_fp = int((is_urg_pred & (devA.true != URGENT_LABEL)).sum())
    support = int((devA.true == URGENT_LABEL).sum())

    cfg = fit_tau(devA.urgent_margin, devA.ml_pred, a.budget_max, source="devA", parts=devA.part,
                  route_predicted_urgent=a.include_r2)
    k = cfg.n_expected_routed_on_fit
    pool = devA[~is_urg_pred].sort_values("urgent_margin", ascending=False).iloc[:k]
    work = pd.concat([pool, devA[is_urg_pred]]) if a.include_r2 else pool

    backend = MockLLM(labels) if a.mock else __import__("agent.hf_backend", fromlist=["HFChatBackend"]).HFChatBackend(
        a.model, max_new_tokens=a.max_new_tokens)
    run_cfg = {"split": "devA", "n_devA": n, "pool_size": int(len(pool)), "r2_size": int(is_urg_pred.sum()) if a.include_r2 else 0,
               "budget_max": a.budget_max, "tau": cfg.tau, "prompt_version": a.prompt, "prompt_hash": prompt_hash(labels, a.prompt),
               "rule": a.rule, "schema_mode": a.schema, "require_evidence": REQUIRES_EVIDENCE[a.prompt],
               "ml_tp_devA": ml_tp, "ml_fp_devA": ml_fp, "support_devA": support,
               "backend": backend.name, "backend_is_mock": backend.is_mock, "max_new_tokens": a.max_new_tokens,
               "do_sample": False, "labels": labels, "python": sys.version.split()[0], "platform": platform.platform()}
    cfg_path = os.path.join(a.out, "run_config.json")
    if os.path.exists(cfg_path):
        old = json.load(open(cfg_path))
        diff = {k_: (old.get(k_), v) for k_, v in run_cfg.items() if k_ not in {"python", "platform"} and old.get(k_) != v}
        if diff:
            raise SystemExit(f"Bu klasörde farklı yapılandırmayla başlamış bir çalıştırma var: {diff}. Yeni bir --out kullanın.")
    json.dump(run_cfg, open(cfg_path, "w"), indent=2, ensure_ascii=False)

    rec_path = os.path.join(a.out, "records.csv")
    done = set(pd.read_csv(rec_path, usecols=["id"]).id) if os.path.exists(rec_path) else set()
    todo = work[~work.id.isin(done)]
    print(f"dev-A: {n} | havuz: {len(pool)} | R2: {run_cfg['r2_size']} | tamamlanmış: {len(done)} | kalan: {len(todo)}")
    route_cfg = fit_tau(devA.urgent_margin, devA.ml_pred, a.budget_max, source="devA", parts=devA.part,
                        route_predicted_urgent=a.include_r2)
    t0 = time.time()
    for i in range(0, len(todo), a.chunk):
        part = todo.iloc[i:i + a.chunk]
        rec = run_pipeline(part, backend, route_cfg, labels, rule=a.rule, prompt_fn=PROMPTS[a.prompt],
                           require_evidence=REQUIRES_EVIDENCE[a.prompt], schema_mode=a.schema)
        rec = rec.merge(part[["id", "true"]], on="id")
        rec.to_csv(rec_path, mode="a", header=not os.path.exists(rec_path), index=False)
        print(f"  {min(i + a.chunk, len(todo))}/{len(todo)} ({time.time() - t0:.0f} s)")

    rec = pd.read_csv(rec_path)
    r1 = rec[rec.route_reason == "R1"].merge(devA[["id", "urgent_margin"]], on="id", suffixes=("", "_devA"))
    r1 = r1.assign(is_urgent=r1.true == URGENT_LABEL, llm_flag=r1.final_pred == URGENT_LABEL,
                   review=r1.review_reason.notna() if "review_reason" in r1.columns else False)
    budgets = tuple(float(b) for b in a.budgets.split(","))
    table = budget_table(r1[["urgent_margin", "is_urgent", "llm_flag", "review"]], n_total=n, ml_tp=ml_tp, ml_fp=ml_fp,
                         support=support, budgets=budgets)
    table.to_csv(os.path.join(a.out, "devA_budget_table.csv"), index=False)
    called = rec[rec.llm_called]
    summary = {"backend_is_mock": backend.is_mock, "n_called": int(len(called)),
               "valid_json_rate": float(called.valid.mean()) if len(called) else None,
               "no_response_rate": float(called.llm_error.notna().mean()) if len(called) else None,
               "error_codes": called.error_code.value_counts().to_dict(),
               "consistency": called.consistency.value_counts().to_dict(),
               "warnings": (called.warnings.dropna().astype(str).str.split(";").explode().value_counts().to_dict()
                            if "warnings" in called.columns else {}),
               "review_reasons": rec.review_reason.value_counts().to_dict() if "review_reason" in rec.columns else {},
               "latency_mean_s": float(called.latency_s.mean()) if len(called) else None,
               "latency_p95_s": float(called.latency_s.quantile(.95)) if len(called) else None,
               "prompt_tokens_mean": float(called.prompt_tokens.mean()) if called.prompt_tokens.notna().any() else None,
               "completion_tokens_mean": float(called.completion_tokens.mean()) if called.completion_tokens.notna().any() else None,
               "S0_devA": dict(zip(["precision", "recall", "f1"], prf(ml_tp, ml_fp, support - ml_tp)))}
    if a.include_r2:
        r2 = rec[rec.route_reason == "R2"]
        summary["R2"] = {"n": int(len(r2)), "demoted": int((r2.final_pred != URGENT_LABEL).sum()),
                         "demoted_true_urgent": int(((r2.final_pred != URGENT_LABEL) & (r2.true == URGENT_LABEL)).sum()),
                         "demoted_false_alarm": int(((r2.final_pred != URGENT_LABEL) & (r2.true != URGENT_LABEL)).sum())}
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=2, ensure_ascii=False, default=str)
    print(table.round(3).to_string(index=False))
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    if backend.is_mock:
        print("\n⚠️  MockLLM — bu sayılar gerçek LLM performansı DEĞİLDİR.")


if __name__ == "__main__":
    main()
