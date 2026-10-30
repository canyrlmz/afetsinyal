"""Tamamlanmış bir dev-A çalıştırmasının hata analizi (model çağrısı YOK; yalnızca kayıtlı çıktılar).

Sorular:
  1) Gerçek acil mesajların hangisi neden kaçırıldı? (urgent_need alanı mı, sınıf alanı mı, kanıt mı)
  2) Model "acil" sınıfı seçip urgent_need=false dediğinde (urgent_class_without_need) gerçek etiketler ne?
  3) Yanlış alarmlar hangi gerçek sınıflardan geliyor?
  4) ML acil marjı sırası ile gerçek acil oranı ve LLM yakalama oranı nasıl değişiyor?
  5) Basit dil ipuçları (istek fiilleri, ihtiyaç sözcükleri, bağış/gönüllü sözcükleri) grup bazında ne kadar sık?

Girdi: <run_dir>/records.csv + baseline v2 (dev-A) + dev metinleri (SHA-1 doğrulamalı). Yalnızca dev-A.
Çıktı: --out altında YENİ zaman damgalı klasör (mevcut dosyaların üzerine yazılmaz). Metin içeren inceleme dosyası
yerel kalır; git'e girmez.

  python scripts/analyze_run.py --run_dir D:/HumAID/experiments/devA_v04_t4 \
      --results_dir D:/HumAID/results/baseline_v2 --out D:/HumAID/results/agent_error_analysis
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import URGENT_LABEL                                  # noqa: E402
from agent.checkpoint import atomic_write_bytes, load_records, read_json   # noqa: E402
from agent.hf_data import load_dev_texts                        # noqa: E402
from agent.io_v2 import attach_texts, load_part                 # noqa: E402

CUES = {
    "istek_fiili": r"\b(need|needs|needed|needing|require|requires|requesting|request|please|pls|plz|send|bring|looking for)\b",
    "yardım_kurtarma": r"\b(help|rescue|rescued|stranded|trapped|stuck|evacuate|sos)\b",
    "ihtiyaç_sözcüğü": r"\b(water|food|shelter|medicine|medical|supplies|blankets?|diapers?|formula|generator|insulin|tents?)\b",
    "bağış_gönüllü": r"\b(donate|donating|donation|donations|volunteer|volunteers|fundraiser|fund|relief|drive|text \w+ to)\b",
    "url": r"https?://|\bt\.co/",
    "iletişim": r"\b(call|contact|dm|number|\d{3}[-. ]\d{3}[-. ]\d{4})\b",
}


def group(r: pd.Series) -> str:
    u = r["true"] == URGENT_LABEL
    if r["final_pred"] == URGENT_LABEL:
        return "TP_eklenen" if u else "FP_eklenen"
    if r.get("review_reason") == "unsupported_urgent":
        return "inceleme_acil" if u else "inceleme_acil_olmayan"
    return "FN_kaçırılan" if u else "TN"


def md_table(df: pd.DataFrame) -> str:
    df = df.reset_index()
    cols = [str(c) for c in df.columns]
    rows = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        rows.append("| " + " | ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in r.values) + " |")
    return "\n".join(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run_dir", required=True)
    ap.add_argument("--results_dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--local_hf_dir", default=None)
    a = ap.parse_args(argv)

    cfg = read_json(os.path.join(a.run_dir, "run_config.json"))
    rec = load_records(os.path.join(a.run_dir, "records.csv"))
    rec = rec[rec.route_reason == "R1"].copy()
    devA, _ = load_part(a.results_dir, "A")
    devA = attach_texts(devA, load_dev_texts(local_dir=a.local_hf_dir))
    df = rec.merge(devA[["id", "text"]], on="id", how="left", validate="one_to_one")
    if df.text.isna().any():
        raise SystemExit("metni bulunamayan kayıt var")
    df["is_urgent"] = df["true"] == URGENT_LABEL
    df["llm_class_urgent"] = df["llm_class"] == URGENT_LABEL
    df["grup"] = df.apply(group, axis=1)
    df["marj_sırası"] = df.urgent_margin.rank(ascending=False, method="first").astype(int)
    df["marj_dilimi"] = pd.cut(df["marj_sırası"], bins=[0, 78, 195, 390, 780], labels=["%0-2", "%2-5", "%5-10", "%10-20"])
    low = df.text.str.lower()
    for k, pat in CUES.items():
        df[k] = low.str.contains(pat, regex=True)

    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = os.path.join(a.out, f"{os.path.basename(os.path.normpath(a.run_dir))}_{stamp}")
    if os.path.exists(out):
        raise SystemExit(f"çıktı klasörü zaten var: {out}")
    os.makedirs(out)

    t = {}
    t["1_grup_sayilari"] = df.grup.value_counts().rename("n").to_frame()
    t["2_alanlar_x_gercek"] = pd.crosstab([df.is_urgent, df.llm_urgent_need], df.llm_class_urgent,
                                          rownames=["gerçek_acil", "urgent_need"], colnames=["sınıf_acil"], margins=True)
    t["3_kacirilan_acil_ml_ve_llm_sinifi"] = pd.crosstab(df[df.is_urgent].ml_pred, df[df.is_urgent].llm_class, margins=True)
    t["4_kacirilan_acil_need_type"] = df[df.is_urgent].groupby(["grup", "need_type"]).size().rename("n").to_frame()
    t["5_sinif_acil_ama_need_yok_gercek_etiket"] = (df[df.consistency == "urgent_class_without_need"]["true"]
                                                     .value_counts().rename("n").to_frame())
    t["6_urgent_need_true_gercek_etiket"] = df[df.llm_urgent_need]["true"].value_counts().rename("n").to_frame()
    t["7_marj_dilimi"] = df.groupby("marj_dilimi", observed=True).agg(
        n=("id", "size"), gerçek_acil=("is_urgent", "sum"), llm_urgent_need=("llm_urgent_need", "sum"),
        sınıf_acil=("llm_class_urgent", "sum"),
        acil_yakalanan=("grup", lambda g: int((g == "TP_eklenen").sum())))
    t["8_dil_ipuclari_grup_orani"] = df.groupby("grup")[list(CUES)].mean()
    t["9_gercek_acil_ipucu_x_urgent_need"] = df[df.is_urgent].groupby("llm_urgent_need")[list(CUES)].mean()

    for name, tab in t.items():
        atomic_write_bytes(os.path.join(out, f"{name}.csv"), tab.to_csv(lineterminator="\n").encode("utf-8"))

    # İnceleme dosyası: tüm gerçek acil + tüm LLM "acil" (urgent_need veya sınıf) — metin içerir, yerel kalır.
    keep = df[df.is_urgent | df.llm_urgent_need]
    cols = ["id", "grup", "true", "ml_pred", "marj_sırası", "llm_class", "llm_urgent_need", "need_type",
            "urgent_evidence", "rationale", "consistency", "warnings", "text"]
    atomic_write_bytes(os.path.join(out, "review_cases.csv"),
                       keep.sort_values(["grup", "marj_sırası"])[cols].to_csv(index=False, lineterminator="\n").encode("utf-8"))

    lines = [f"# Hata analizi — {cfg.get('prompt_version')} · {cfg.get('backend')} · {cfg.get('device')} {cfg.get('dtype')}",
             "", f"Çalıştırma: `{a.run_dir}` · kural `{cfg.get('rule')}` · şema `{cfg.get('schema_mode')}` · "
             f"havuz {len(df)} (R1, dev-A). Model çağrısı yapılmadı.", ""]
    for name, tab in t.items():
        lines += [f"## {name}", "", md_table(tab), ""]
    lines += ["Not: dev-A geliştirme kümesidir; buradan çıkarılan prompt/kural kararlarının dev-A sayıları iyimserdir."]
    atomic_write_bytes(os.path.join(out, "tables.md"), "\n".join(lines).encode("utf-8"))
    atomic_write_bytes(os.path.join(out, "meta.json"), json.dumps(
        {"run_dir": a.run_dir, "records_rows": int(len(rec)), "prompt_hash": cfg.get("prompt_hash"),
         "model_commit": cfg.get("model_commit"), "created": stamp}, ensure_ascii=False, indent=2).encode("utf-8"))
    print(out)


if __name__ == "__main__":
    main()
