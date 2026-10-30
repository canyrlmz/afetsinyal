"""Kayıtlı bir dev-A çalıştırmasının çevrimdışı tanısı ve yeniden puanlanması (yeni model çağrısı YOK).

Soru: LLM'in "acil" dediği çıktılar nerede kayboluyor?
  1) Ham çıktı hunisi: llm_raw yeniden ayrıştırılır (doğrulama olmadan). Model kaç kez urgent_need=true dedi,
     kaç kez sınıf olarak acil seçti; gerçek acil / acil olmayan mesajlara göre.
  2) Kayıtlı doğrulama: urgent_need=true diyen çıktıların ne kadarı hangi hata koduyla geçersiz sayıldı.
  3) Yeniden puanlama: aynı kayıtlı çıktılar {strict, soft} şema × {urgent_consensus, urgent_only, need_evidence}
     kuralıyla yeniden değerlendirilir; her bütçe için kesin sayılar (tam havuz, örnekleme yok).

Bilimsel not: Bu analiz dev-A'da yapılır (geliştirme kümesi). Buna bakarak seçilen kuralın dev-A sayıları iyimserdir;
bağımsız değerlendirme test kümesindedir (dev-B daha önce incelendiği için ikincildir).

Çıktılar <run_dir>/diagnosis/<zaman>/ altına yazılır; mevcut dosyaların üzerine yazılmaz.

Kullanım:
  python scripts/diagnose_run.py --run_dir RUN [--results_dir RES] [--local_hf_dir DIR]
  --results_dir verilirse mesaj metinleri yalnızca dev-A için yüklenir (SHA-1 doğrulamalı) ve konum/kanıt
  kontrolleri yeniden yapılabilir; verilmezse kanıta bağlı kurallar "metin yok" notuyla atlanır.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import URGENT_LABEL as U                                     # noqa: E402
from agent.decision import decide, review_reason                       # noqa: E402
from agent.prompt import REQUIRES_EVIDENCE                             # noqa: E402
from agent.sampling_eval import budget_table, prf, wilson              # noqa: E402
from agent.schema import coerce_bool, extract_json, normalize_label, validate   # noqa: E402


def md_table(df: pd.DataFrame, index: bool = True) -> str:
    d = df.reset_index() if index else df
    cols = [str(c) for c in d.columns]
    fmt = lambda x: f"{x:.3f}" if isinstance(x, float) else str(x)          # noqa: E731
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(fmt(x) for x in row) + " |" for row in d.itertuples(index=False)]
    return "\n".join(lines)

RULE_SET = ("urgent_consensus", "urgent_only", "need_evidence")
SCHEMA_SET = ("strict", "soft")


def raw_view(raw, labels):
    """Doğrulamasız görünüm: (ayrıştırıldı, urgent_need|None, sınıf|None, kanıt_alanı_var)."""
    obj, _, err = extract_json(raw if isinstance(raw, str) else None)
    if err or not isinstance(obj, dict):
        return False, None, None, False
    return True, coerce_bool(obj.get("urgent_need")), normalize_label(obj.get("predicted_class"), set(labels)), "urgent_evidence" in obj


def load_inputs(a):
    rec = pd.read_csv(os.path.join(a.run_dir, "records.csv"), dtype={"id": str})
    cfg = json.load(open(os.path.join(a.run_dir, "run_config.json")))
    need_cols = {"id", "route_reason", "llm_called", "llm_raw", "ml_pred", "urgent_margin", "true"}
    miss = need_cols - set(rec.columns)
    if miss:
        raise SystemExit(f"records.csv eksik sütun(lar): {sorted(miss)}")
    if cfg.get("split") != "devA":
        raise SystemExit(f"Bu betik yalnızca dev-A çalıştırmaları içindir; yapılandırmadaki split: {cfg.get('split')}")
    labels = cfg["labels"]
    texts, counts = None, None
    if a.results_dir:
        from agent.hf_data import load_dev_texts
        from agent.io_v2 import attach_texts, load_part
        devA, _ = load_part(a.results_dir, "A")
        devA = attach_texts(devA, load_dev_texts(local_dir=a.local_hf_dir))
        texts = dict(zip(devA.id, devA.text))
        isp = devA.ml_pred == U
        counts = {"n": len(devA), "ml_tp": int((isp & (devA.true == U)).sum()), "ml_fp": int((isp & (devA.true != U)).sum()),
                  "support": int((devA.true == U).sum())}
        if not set(rec.id) <= set(devA.id):
            raise SystemExit("records.csv içinde dev-A dışında kimlik var.")
    if counts is None:
        if not all(k in cfg for k in ["ml_tp_devA", "ml_fp_devA", "support_devA"]):
            raise SystemExit("ML sayımları yapılandırmada yok (eski çalıştırma). --results_dir verin.")
        counts = {"n": cfg["n_devA"], "ml_tp": cfg["ml_tp_devA"], "ml_fp": cfg["ml_fp_devA"], "support": cfg["support_devA"]}
    return rec, cfg, labels, texts, counts


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run_dir", required=True)
    ap.add_argument("--results_dir", default=None)
    ap.add_argument("--local_hf_dir", default=None)
    ap.add_argument("--budgets", default="0.02,0.05,0.10,0.20")
    a = ap.parse_args(argv)
    rec, cfg, labels, texts, C = load_inputs(a)
    budgets = tuple(float(b) for b in a.budgets.split(","))
    out = os.path.join(a.run_dir, "diagnosis", time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(out, exist_ok=False)

    called = rec[rec.llm_called.astype(bool)].copy()
    called["is_urgent"] = called.true == U
    view = called.llm_raw.map(lambda r: raw_view(r, labels))
    called["raw_parsed"] = view.map(lambda t: t[0])
    called["raw_urgent_need"] = view.map(lambda t: t[1])
    called["raw_class_urgent"] = view.map(lambda t: t[2] == U)
    has_ev_field = bool(view.map(lambda t: t[3]).any())

    # require_evidence: yapılandırma → kayıt → ham çıktı (v0.3 gibi bu alanda olmayan sürümler için)
    if "require_evidence" in cfg:
        req_ev, req_src = bool(cfg["require_evidence"]), "run_config.json"
    elif cfg.get("prompt_version") in REQUIRES_EVIDENCE:
        req_ev, req_src = REQUIRES_EVIDENCE[cfg["prompt_version"]], "prompt kaydı"
    else:
        req_ev, req_src = has_ev_field, "çıkarım: ham çıktılarda urgent_evidence alanı " + ("var" if has_ev_field else "yok")

    # --- 1) Ham çıktı hunisi
    def funnel(df):
        un = df.raw_urgent_need == True                                                # noqa: E712
        return {"n": int(len(df)), "ayrıştırılan_json": int(df.raw_parsed.sum()),
                "urgent_need_true": int(un.sum()), "sınıf_acil": int(df.raw_class_urgent.sum()),
                "ikisi_birden": int((un & df.raw_class_urgent).sum()),
                "urgent_need_true_sınıf_başka": int((un & ~df.raw_class_urgent).sum())}
    fun = pd.DataFrame({"gerçek_acil": funnel(called[called.is_urgent]), "acil_olmayan": funnel(called[~called.is_urgent]),
                        "toplam": funnel(called)}).T
    fun.to_csv(os.path.join(out, "1_raw_funnel.csv"))

    # --- 2) Kayıtlı doğrulama: urgent_need=true diyenler nerede kayboldu?
    un_true = called.raw_urgent_need == True                                           # noqa: E712
    lost = (called.assign(grup=np.where(un_true, "model_urgent_true", "model_urgent_false_or_none"),
                          error_code=called.error_code.fillna("GEÇERLİ"))
            .groupby(["grup", "is_urgent", "error_code"]).size().reset_index(name="n"))
    lost.to_csv(os.path.join(out, "2_recorded_validation_by_model_answer.csv"), index=False)

    # --- 3) Yeniden puanlama
    # Metin yoksa konum/kanıt doğrulanamaz: yalnızca soft şema, kanıt şartı kapalı olarak yeniden puanlanır.
    schemas = SCHEMA_SET if texts is not None else ("soft",)
    note = "" if texts is not None else "metin yok: yalnızca soft, konum atıldı, kanıt şartı kapalı"
    rows, tables = [], []
    for schema in schemas:
        for rule in RULE_SET:
            finals, reviews, valid = [], [], []
            for r in called.itertuples(index=False):
                raw = r.llm_raw if isinstance(r.llm_raw, str) else None
                if texts is not None:
                    v = validate(raw, labels, texts[r.id], require_evidence=req_ev, mode=schema)
                else:
                    v = validate(raw, labels, "", require_evidence=False, mode="soft")
                parsed = v.data if v.ok else None
                f, _ = decide(r.ml_pred, r.route_reason, parsed, rule=rule)
                finals.append(f); reviews.append(review_reason(r.route_reason, parsed, True) is not None); valid.append(v.ok)
            d = called.assign(final=finals, review=reviews, valid_now=valid)
            r1 = d[d.route_reason == "R1"].assign(llm_flag=lambda x: x.final == U)
            t = budget_table(r1[["urgent_margin", "is_urgent", "llm_flag", "review"]], n_total=C["n"], ml_tp=C["ml_tp"],
                             ml_fp=C["ml_fp"], support=C["support"], budgets=budgets)
            t.insert(0, "rule", rule); t.insert(0, "schema", schema)
            tables.append(t)
            top = t.iloc[-1]
            rows.append({"schema": schema, "rule": rule, "geçerli_oran": float(np.mean(valid)),
                         "bütçe": top.budget, "added_TP": int(top.added_TP), "added_FP": int(top.added_FP),
                         "kurtarılan_başına_yanlış_alarm": top.false_alarms_per_rescued,
                         "inceleme_kuyruğu": int(top.get("review_queue", 0)), "not": note})
    grid = pd.concat(tables, ignore_index=True)
    grid.to_csv(os.path.join(out, "3_rescore_budget_tables.csv"), index=False)
    summ = pd.DataFrame(rows)
    summ.to_csv(os.path.join(out, "3_rescore_summary.csv"), index=False)

    # --- Kayıtlı sonuç (karşılaştırma için)
    orig = called.final_pred == U
    rec_tp, rec_fp = int((orig & called.is_urgent & (called.route_reason == "R1")).sum()), int((orig & ~called.is_urgent & (called.route_reason == "R1")).sum())
    P0, R0, F0 = prf(C["ml_tp"], C["ml_fp"], C["support"] - C["ml_tp"])
    ui = fun.loc["gerçek_acil"]; un_ = fun.loc["acil_olmayan"]
    lo, hi = wilson(int(ui.urgent_need_true), int(ui.n)) if ui.n else (float("nan"), float("nan"))
    meta = {"run_dir": a.run_dir, "prompt_version": cfg.get("prompt_version"), "prompt_hash": cfg.get("prompt_hash"),
            "rule_in_run": cfg.get("rule"), "backend": cfg.get("backend"), "backend_is_mock": cfg.get("backend_is_mock"),
            "require_evidence": req_ev, "require_evidence_source": req_src, "texts_loaded": texts is not None,
            "n_called": int(len(called)), "recorded_added_TP_R1": rec_tp, "recorded_added_FP_R1": rec_fp,
            "S0_devA": {"precision": P0, "recall": R0, "f1": F0, **C}, "new_model_calls": 0}
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=2, ensure_ascii=False, default=str)

    md = [f"# Tanı — {cfg.get('prompt_version')} ({cfg.get('backend')})", "",
          "Yeni model çağrısı yapılmadı; kayıtlı `llm_raw` çıktıları yeniden değerlendirildi. Küme: dev-A (geliştirme).",
          ("⚠️ MockLLM çalıştırması — gerçek model sonucu değildir." if cfg.get("backend_is_mock") else ""), "",
          f"- Çağrı: {len(called)} · kayıtlı sonuç (R1): eklenen TP {rec_tp}, eklenen FP {rec_fp}",
          f"- Kanıt şartı: {req_ev} ({req_src}) · metinler yüklendi: {texts is not None}", "",
          "## 1. Model ne dedi? (doğrulamasız)", "", md_table(fun), "",
          f"Gerçek acil mesajlarda modelin urgent_need=true deme oranı: {ui.urgent_need_true}/{ui.n} "
          f"(%95 GA {lo:.2f}–{hi:.2f}); acil olmayanlarda: {un_.urgent_need_true}/{un_.n}.", "",
          "## 2. urgent_need=true diyen çıktılar kayıtlı çalıştırmada nasıl doğrulandı?", "",
          md_table(lost, index=False), "",
          "## 3. Aynı çıktıların yeniden puanlanması (en büyük bütçe)", "", md_table(summ, index=False), "",
          "Bütçe başına ayrıntı: `3_rescore_budget_tables.csv`.", "",
          "## Yorum sınırları", "",
          "- Kural/şema seçimi bu tabloya bakılarak dev-A'da yapılırsa, seçilen satırın dev-A sayıları iyimserdir.",
          "- Bağımsız değerlendirme yalnızca dondurulmuş yapılandırmayla test kümesinde yapılır; dev-B daha önce incelendi.",
          "- Tam havuz değerlendirmesi olduğu için precision/F1 burada örneklem yapaylığı içermez (dev-A popülasyonu)."]
    open(os.path.join(out, "report.md"), "w", encoding="utf-8").write("\n".join(md))
    print("\n".join(md))
    print(f"\nÇıktılar: {out}")


if __name__ == "__main__":
    main()
