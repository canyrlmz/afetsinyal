"""Araştırma bulguları: model başarımı ve LLM ikinci görüş deneyleri."""
import pandas as pd
import streamlit as st

from common import RESULTS, load_json

dev = (load_json(RESULTS, "baseline_v2", "metrics_train_dev.json") or {}).get("dev", {})
test = (load_json(RESULTS, "baseline_v1", "test_metrics.json") or {}).get("model", {})

st.title("Araştırma bulguları", icon=":material/insights:", anchor=False)
st.caption("TF-IDF (kelime 1–2 + karakter 2–5) + LinearSVC · HumAID train ile eğitildi · 10 sınıf")

if dev or test:
    st.subheader("Model başarımı", anchor=False)
    with st.container(horizontal=True):
        if dev:
            st.metric("Dev macro-F1", f"{dev['macro_f1']:.3f}", border=True, help="7.793 tweet")
            st.metric("Dev acil F1", f"{dev['urgent_f1']:.3f}", border=True)
            st.metric("Dev acil recall", f"{dev['urgent_recall']:.3f}", border=True)
        if test:
            st.metric("Test macro-F1", f"{test['macro_f1']:.3f}", border=True,
                      help="15.160 tweet · aynı yapılandırmanın baseline v1'deki tek seferlik test sonucu")
            st.metric("Test acil recall", f"{test['urgent_recall']:.3f}", border=True)

st.subheader("LLM ile ikinci görüş denemeleri", anchor=False)
st.markdown(
    "ML modelinin kararsız kaldığı mesajlar (R1) ve 'acil' dediği mesajlar (R2) açık ağırlıklı bir dil modeline "
    "(Qwen2.5) ikinci kez soruldu. Kaggle T4 GPU, greedy üretim, sabit model sürümü; aynı ayarlarla çıktılar birebir "
    "tekrar üretilebilir. Değerlendirme: dev-A, 3.898 tweet.")
st.dataframe(pd.DataFrame([
    ["Yalnızca ML", "—", 0.497, 0.604, 0.545, "—"],
    ["Qwen 1,5B · prompt v0.4 · R1 %1", "1,5B", 0.497, 0.619, 0.551, "+0,006 [−0,006, +0,022]"],
    ["Qwen 1,5B · prompt v0.5 · R1 %1 + R2", "1,5B", 0.587, 0.530, 0.557, "+0,011 [−0,037, +0,062]"],
    ["Qwen 7B (4-bit) · prompt v0.5 · R2", "7B", 0.654, 0.396, 0.493, "−0,052 [−0,122, +0,011]"],
], columns=["sistem", "model", "acil P", "acil R", "acil F1", "ML'e göre F1 farkı [%95 GA]"]),
    hide_index=True, alt="LLM ikinci görüş deneyleri karşılaştırma tablosu", column_config={
        c: st.column_config.NumberColumn(format="%.3f") for c in ["acil P", "acil R", "acil F1"]})
st.markdown(
    "- **Bulgu 1:** LLM ikinci görüşü acil F1'i istatistiksel olarak anlamlı biçimde artırmadı; tüm güven "
    "aralıkları 0'ı içeriyor.\n"
    "- **Bulgu 2:** Prompt'u HumAID etiket tanımına hizalamak (v0.5) modelin tutarlılığını artırdı ve precision'ı "
    "0,50 → 0,60'a çıkarabildi; recall karşılığında düştü.\n"
    "- **Bulgu 3:** Modeller, *istek/acil ihtiyaç* ile *kurtarma/bağış* sınıflarının sınırında ortak biçimde "
    "etiketle çelişiyor; bu, etiket tanımındaki belirsizliğe işaret ediyor.\n"
    "- Seçimler dev-A'da yapıldı; test kümesi LLM deneylerinde kullanılmadı.")
