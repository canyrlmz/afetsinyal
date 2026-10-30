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


EXTRACTION_CODES = {"empty_response", "no_json", "json_decode_error", "multiple_json_objects", "not_object"}


def sha256(path):
    import hashlib
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def mask(s):
    import re
    s = re.sub(r"https?://\S+|www\.\S+", "[URL]", str(s))
    s = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[EMAIL]", s)
    s = re.sub(r"@\s?\w+", "@user", s)
    return re.sub(r"(?<!\w)(?:\+?\d[\d\s().-]{6,}\d)(?!\w)", "[PHONE]", s)


def recorded_code(r):
    if isinstance(r.llm_error, str) and r.llm_error:
        return "YANIT_YOK:" + r.llm_error
    return r.error_code if isinstance(r.error_code, str) and r.error_code else "GEÇERLİ"


def stage_of(r):
    """Kayıtlı çalıştırmada mesajın elendiği (veya eklendiği) aşama."""
    code = recorded_code(r)
    if code.startswith("YANIT_YOK"):
        return "0_yanıt_yok"
    if code in EXTRACTION_CODES:
        return "1_json_ayrıştırma"
    if code != "GEÇERLİ":
        return "2_şema:" + code
    if r.final_pred == U:
        return "5_eklendi"
    if str(r.llm_urgent_need).strip().lower() not in {"true", "1"}:
        return "3_model_acil_demedi"
    if r.llm_class != U:
        return "4_kural:sınıf_acil_değil"
    return "4_kural:diğer"


def load_inputs(a):
    rec = pd.read_csv(os.path.join(a.run_dir, "records.csv"), dtype={"id": str})
    cfg = json.load(open(os.path.join(a.run_dir, "run_config.json")))
    need_cols = {"id", "route_reason", "llm_called", "llm_raw", "ml_pred", "urgent_margin", "true"}
    miss = need_cols - set(rec.columns)
    if miss:
        raise SystemExit(f"records.csv eksik sütun(lar): {sorted(miss)}")
    rec["route_reason"] = rec["route_reason"].fillna("").astype(str)
    rec["llm_called"] = rec["llm_called"].astype(str).str.strip().str.lower().isin(["true", "1"])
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
    protected = [os.path.join(a.run_dir, f) for f in sorted(os.listdir(a.run_dir)) if os.path.isfile(os.path.join(a.run_dir, f))]
    h0 = {p_: sha256(p_) for p_ in protected}
    rec, cfg, labels, texts, C = load_inputs(a)
    bmax = float(cfg.get("budget_max", 1.0))
    budgets = tuple(b for b in (float(x) for x in a.budgets.split(",")) if b <= bmax + 1e-12) or (bmax,)
    base = os.path.join(a.run_dir, "diagnosis", time.strftime("%Y%m%d_%H%M%S"))
    out, k = base, 1
    while os.path.exists(out):                     # aynı saniyede ikinci çalıştırma: üzerine yazmak yerine ek al
        out, k = f"{base}_{k}", k + 1
    os.makedirs(out)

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

    # --- 0) Yeniden üretim: araç kayıtlı çalıştırmanın kararlarını aynen üretebiliyor mu?
    called["recorded_code"] = [recorded_code(r) for r in called.itertuples(index=False)]
    answered = ~called.recorded_code.str.startswith("YANIT_YOK")
    repro, mism = {"yapıldı": False}, pd.DataFrame()
    run_rule = cfg.get("rule", "urgent_consensus")
    if texts is not None:
        cands = []
        for ev in ([req_ev, not req_ev] if req_src.startswith("çıkarım") else [req_ev]):
            codes, finals = [], []
            for r in called.itertuples(index=False):
                v = validate(r.llm_raw if isinstance(r.llm_raw, str) else None, labels, texts[r.id], require_evidence=ev, mode="strict")
                codes.append(v.error or "GEÇERLİ")
                finals.append(decide(r.ml_pred, r.route_reason, v.data if v.ok else None, rule=run_rule)[0])
            codes, finals = np.array(codes, dtype=object), np.array(finals, dtype=object)
            code_ok = (codes == called.recorded_code.values) | ~answered.values
            dec_ok = finals == called.final_pred.values
            cands.append((int(code_ok.sum() + dec_ok.sum()), ev, codes, finals, code_ok, dec_ok))
        _, ev_best, codes, finals, code_ok, dec_ok = max(cands, key=lambda t: t[0])
        if req_src.startswith("çıkarım"):
            if len(cands) == 2 and cands[0][0] == cands[1][0]:
                req_src = ("yeniden üretimle ayırt edilemedi: iki seçenek kayıtlı sonuçları aynı ölçüde üretiyor "
                           "(bu kayıtlar için fark yok); ham çıktılardaki alan varlığına göre seçildi")
            else:
                req_ev, req_src = ev_best, "yeniden üretimle belirlendi (iki seçenek denendi)"
        repro = {"yapıldı": True, "kural": run_rule, "kanıt_şartı": req_ev, "n": int(len(called)),
                 "hata_kodu_birebir": int(code_ok.sum()), "karar_birebir": int(dec_ok.sum())}
        bad = ~(code_ok & dec_ok)
        mism = called.loc[bad, ["id", "recorded_code", "final_pred", "llm_raw"]].assign(
            yeniden_kod=codes[bad], yeniden_karar=finals[bad])
        mism.to_csv(os.path.join(out, "0_reproduction_mismatches.csv"), index=False)

    # --- 2) Kayıtlı çalıştırmada eleme aşaması
    called["stage"] = [stage_of(r) for r in called.itertuples(index=False)]
    st = pd.crosstab(called.stage, called.is_urgent.map({True: "gerçek_acil", False: "acil_olmayan"}))
    st["model_urgent_need_true(ham)"] = called.groupby("stage").raw_urgent_need.apply(lambda x: int((x == True).sum()))   # noqa: E712
    st = st.reindex(columns=[c for c in ["gerçek_acil", "acil_olmayan", "model_urgent_need_true(ham)"] if c in st.columns], fill_value=0)
    st.to_csv(os.path.join(out, "2_elimination_stage.csv"))

    # --- 2b) Hata kodu başına etki ve gerçek yanıt örnekleri
    codes_rows, examples = [], []
    for code, g in called[called.recorded_code != "GEÇERLİ"].groupby("recorded_code"):
        mu = g[g.raw_urgent_need == True]                                              # noqa: E712
        codes_rows.append({"hata_kodu": code, "mesaj": int(len(g)), "gerçek_acil": int(g.is_urgent.sum()),
                           "model_urgent_need_true": int(len(mu)), "model_urgent_true_ve_gerçek_acil": int((mu.is_urgent).sum())})
        for r in (pd.concat([mu, g.drop(mu.index)]).head(3)).itertuples(index=False):
            examples.append({"hata_kodu": code, "id": r.id, "gerçek_acil": bool(r.is_urgent),
                             "yanıt": (r.llm_raw if isinstance(r.llm_raw, str) else "")[:400]})
    codes_df = pd.DataFrame(codes_rows, columns=["hata_kodu", "mesaj", "gerçek_acil", "model_urgent_need_true",
                                                 "model_urgent_true_ve_gerçek_acil"]).sort_values("mesaj", ascending=False)
    codes_df.to_csv(os.path.join(out, "2b_error_codes.csv"), index=False)
    pd.DataFrame(examples).to_csv(os.path.join(out, "2b_error_code_examples.csv"), index=False)

    # --- 4) Modelin acil dediği veya gerçekten acil olan tüm mesajlar: tam yanıt + aşama (+ maskeli metin)
    keep = (called.raw_urgent_need == True) | called.is_urgent                         # noqa: E712
    detail = called.loc[keep, ["id", "true", "is_urgent", "ml_pred", "urgent_margin", "stage", "recorded_code",
                               "raw_urgent_need", "llm_raw"]].copy()
    detail["raw_class"] = called.loc[keep, "llm_raw"].map(lambda r: raw_view(r, labels)[2])
    if texts is not None:
        detail["text_masked"] = detail.id.map(lambda i: mask(texts[i]))
    detail.sort_values(["is_urgent", "urgent_margin"], ascending=[False, False]).to_csv(
        os.path.join(out, "4_urgent_answers_detail.csv"), index=False)

    # --- 2c) (eski görünüm) urgent_need=true diyenler nerede kayboldu?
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
            "S0_devA": {"precision": P0, "recall": R0, "f1": F0, **C}, "new_model_calls": 0,
            "reproduction": repro}
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=2, ensure_ascii=False, default=str)

    md = [f"# Tanı — {cfg.get('prompt_version')} ({cfg.get('backend')})", "",
          "Yeni model çağrısı yapılmadı; kayıtlı `llm_raw` çıktıları yeniden değerlendirildi. Küme: dev-A (geliştirme).",
          ("⚠️ MockLLM çalıştırması — gerçek model sonucu değildir." if cfg.get("backend_is_mock") else ""), "",
          f"- Çağrı: {len(called)} · kayıtlı sonuç (R1): eklenen TP {rec_tp}, eklenen FP {rec_fp}",
          f"- Kanıt şartı: {req_ev} ({req_src}) · metinler yüklendi: {texts is not None}", "",
          "## 0. Araç doğrulaması: kayıtlı çalıştırmanın yeniden üretimi", "",
          (f"Kural `{repro.get('kural')}`, strict şema, kanıt şartı {repro.get('kanıt_şartı')}: hata kodu "
           f"{repro.get('hata_kodu_birebir')}/{repro.get('n')}, karar {repro.get('karar_birebir')}/{repro.get('n')} satırda birebir. "
           + ("Tam yeniden üretim — aşağıdaki tanı kayıtlı çalıştırmayı doğru yorumluyor." if repro.get('yapıldı') and
              repro['hata_kodu_birebir'] == repro['n'] and repro['karar_birebir'] == repro['n']
              else "UYUŞMAYAN satırlar var: `0_reproduction_mismatches.csv` — tanı bu satırlar için güvenilir değil."))
          if repro.get("yapıldı") else "Metinler yüklenmediği için yapılamadı (--results_dir gerekli).", "",
          "## 1. Model ne dedi? (doğrulamasız)", "", md_table(fun), "",
          f"Gerçek acil mesajlarda modelin urgent_need=true deme oranı: {ui.urgent_need_true}/{ui.n} "
          f"(%95 GA {lo:.2f}–{hi:.2f}); acil olmayanlarda: {un_.urgent_need_true}/{un_.n}.", "",
          "## 2. Kayıtlı çalıştırmada eleme aşaması (mesaj sayısı)", "", md_table(st), "",
          "Aşamalar: 0 yanıt yok · 1 JSON ayrıştırılamadı · 2 şema hatası (yanıtın tamamı geçersiz) · 3 model acil demedi · "
          "4 kural reddetti · 5 acil olarak eklendi.", "",
          "### 2b. Hata kodları", "", md_table(codes_df, index=False) if len(codes_df) else "Hata kodu yok.", "",
          *[f"- `{e['hata_kodu']}` · {e['id']} · gerçek acil={e['gerçek_acil']}: `{e['yanıt'][:240].replace(chr(10), ' ')}`"
            for e in examples],
          "", "Tüm acil yanıtlar ve gerçek acil mesajlar: `4_urgent_answers_detail.csv` (tam yanıt, aşama"
          + (", maskeli metin)." if texts is not None else ")."), "",
          "## 3. Aynı çıktıların yeniden puanlanması (en büyük bütçe)", "", md_table(summ, index=False), "",
          "Bütçe başına ayrıntı: `3_rescore_budget_tables.csv`.", "",
          "## Yorum sınırları", "",
          "- Kural/şema seçimi bu tabloya bakılarak dev-A'da yapılırsa, seçilen satırın dev-A sayıları iyimserdir.",
          "- Bağımsız değerlendirme yalnızca dondurulmuş yapılandırmayla test kümesinde yapılır; dev-B daha önce incelendi.",
          "- Tam havuz değerlendirmesi olduğu için precision/F1 burada örneklem yapaylığı içermez (dev-A popülasyonu)."]
    open(os.path.join(out, "report.md"), "w", encoding="utf-8").write("\n".join(md))
    h1 = {p_: sha256(p_) for p_ in protected}
    if h0 != h1:
        raise SystemExit(f"HATA: çalıştırma dosyaları değişti: {[k for k in h0 if h0[k] != h1.get(k)]}")
    json.dump({"korunan_dosyalar": {os.path.basename(k): v for k, v in h0.items()}, "değişmedi": True},
              open(os.path.join(out, "integrity.json"), "w"), indent=2)
    print("\n".join(md))
    print(f"\nÇıktılar: {out}")


if __name__ == "__main__":
    main()
