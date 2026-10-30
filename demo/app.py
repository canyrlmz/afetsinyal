"""HumAID tez demosu (Streamlit). Çalıştırma:
    . D:\\HumAID\\humaid_agent\\scripts\\env_local.ps1
    streamlit run D:\\HumAID\\humaid_agent\\demo\\app.py
Yalnızca yerel bilgisayarda çalışır; mesajlar hiçbir yere gönderilmez ve kaydedilmez.
"""
import json
import os
import sys

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from predictor import DEFAULT_MODEL_DIR, LABELS_TR, URGENT, Predictor   # noqa: E402

RESULTS = os.path.join(os.path.dirname(DEFAULT_MODEL_DIR), "..", "results")

# Uydurma örnekler (HumAID verisinden alınmamıştır)
EXAMPLES = {
    "Acil ihtiyaç": "We urgently need drinking water and baby formula at the Oak Street shelter, please help #flood",
    "Mahsur kalanlar": "Two people are still trapped on a rooftop near Pine Avenue, please send a boat!",
    "Gönüllü yardımı": "Volunteers are handing out hot meals at the community center all day today #hurricane",
    "Altyapı hasarı": "The bridge on Route 9 collapsed after the earthquake, avoid the area",
    "Tahliye uyarısı": "Evacuation order issued for all coastal areas, move to higher ground now",
    "Taziye": "Praying for everyone affected by the storm tonight. Stay strong",
}

st.set_page_config(page_title="HumAID Demo", page_icon="🆘", layout="wide")


@st.cache_resource
def get_predictor():
    return Predictor(DEFAULT_MODEL_DIR)


def load_json(*parts):
    p = os.path.join(*parts)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return None


pred = get_predictor()
dev = (load_json(RESULTS, "baseline_v2", "metrics_train_dev.json") or {}).get("dev", {})
test = (load_json(RESULTS, "baseline_v1", "test_metrics.json") or {}).get("model", {})

with st.sidebar:
    st.header("Model")
    st.markdown("**TF-IDF (kelime 1–2 + karakter 2–5) + LinearSVC**  \n"
                f"Eğitim: HumAID train ({pred.info['trained_on'].split('(')[-1].rstrip(')')} tweet), 10 sınıf")
    st.caption(f"Model SHA-256: `{pred.info['model_sha256'][:16]}…` · baseline v2 dev tahminleriyle birebir doğrulandı")
    if dev:
        st.subheader("Dev (7.793 tweet)")
        c1, c2 = st.columns(2)
        c1.metric("Macro-F1", f"{dev['macro_f1']:.3f}"); c2.metric("Doğruluk", f"{dev['accuracy']:.3f}")
        c1.metric("Acil F1", f"{dev['urgent_f1']:.3f}"); c2.metric("Acil recall", f"{dev['urgent_recall']:.3f}")
    if test:
        st.subheader("Test (15.160 tweet)")
        c1, c2 = st.columns(2)
        c1.metric("Macro-F1", f"{test['macro_f1']:.3f}"); c2.metric("Acil recall", f"{test['urgent_recall']:.3f}")
        st.caption("Aynı yapılandırmanın baseline v1'deki tek seferlik test sonucu.")
    st.warning("Araştırma demosudur. Yalnızca İngilizce afet tweet'leri için eğitildi; acil mesajların yaklaşık "
               "üçte birini kaçırır. Gerçek bir afette tek başına karar aracı olarak kullanılmamalıdır.")

st.title("HumAID — Afet mesajlarında acil ihtiyaç tespiti")
st.caption("Tez demosu · Mesajlar yalnızca bu bilgisayarda işlenir, hiçbir yere gönderilmez veya kaydedilmez.")

tab1, tab2, tab3 = st.tabs(["Tek mesaj", "Toplu deneme", "Araştırma bulguları"])

with tab1:
    if "text" not in st.session_state:
        st.session_state.text = EXAMPLES["Acil ihtiyaç"]
    st.write("Örnek mesajlar (uydurma):")
    cols = st.columns(len(EXAMPLES))
    for col, (name, ex) in zip(cols, EXAMPLES.items()):
        if col.button(name, width="stretch"):
            st.session_state.text = ex
    text = st.text_area("İngilizce afet mesajı", key="text", height=100)
    if text.strip():
        p = pred.predict(text)
        left, right = st.columns([1, 1])
        with left:
            if p.is_urgent:
                st.error(f"🆘 **ACİL İHTİYAÇ** — {LABELS_TR[p.label]}")
            else:
                st.success(f"**{LABELS_TR[p.label]}**  \n`{p.label}`")
            st.metric("Acil marjı", f"{p.urgent_margin:+.2f}",
                      help="Acil sınıfı skoru ile en yüksek diğer sınıf skoru arasındaki fark. >0 ise model 'acil' der; "
                           "0'a yakın değerler kararsız mesajlardır.")
            if p.top_words:
                st.write("**Bu karara en çok katkı yapan kelimeler**")
                st.dataframe(pd.DataFrame(p.top_words, columns=["kelime / öbek", "katkı"]).round(3),
                             hide_index=True, width="stretch")
        with right:
            sc = pd.DataFrame({"sınıf": [LABELS_TR[c] for c in p.scores], "skor": list(p.scores.values()),
                               "seçilen": [c == p.label for c in p.scores]})
            st.write("**Sınıf skorları** (LinearSVC karar fonksiyonu; en yüksek skor seçilir)")
            chart = alt.Chart(sc).mark_bar().encode(
                x=alt.X("skor:Q", title="skor"),
                y=alt.Y("sınıf:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
                color=alt.condition("datum.seçilen", alt.value("#e45756" if p.is_urgent else "#4c78a8"), alt.value("#9aa5b1")),
                tooltip=["sınıf", alt.Tooltip("skor:Q", format=".2f")]).properties(height=360)
            st.altair_chart(chart, width="stretch")

with tab2:
    st.write("Her satıra bir mesaj yazın veya yapıştırın.")
    batch = st.text_area("Mesajlar", value="\n".join(EXAMPLES.values()), height=200, key="batch")
    lines = [l.strip() for l in batch.splitlines() if l.strip()]
    if lines:
        rows = []
        for l in lines[:200]:
            p = pred.predict(l, k_words=3)
            rows.append({"mesaj": l, "acil": "🆘" if p.is_urgent else "", "sınıf": LABELS_TR[p.label],
                         "acil marjı": round(p.urgent_margin, 2), "öne çıkan kelimeler": ", ".join(w for w, _ in p.top_words)})
        df = pd.DataFrame(rows)
        st.metric("Acil işaretlenen", f"{(df['acil'] != '').sum()} / {len(df)}")
        st.dataframe(df, hide_index=True, width="stretch")

with tab3:
    st.subheader("LLM ile ikinci görüş denemeleri (dev-A, 3.898 tweet)")
    st.markdown(
        "ML modelinin kararsız kaldığı mesajlar (R1) ve 'acil' dediği mesajlar (R2) açık ağırlıklı bir dil modeline "
        "(Qwen2.5) ikinci kez soruldu. Kaggle T4 GPU, greedy üretim, sabit model sürümü; aynı ayarlarla çıktılar birebir "
        "tekrar üretilebilir.")
    st.dataframe(pd.DataFrame([
        ["Yalnızca ML", "—", 0.497, 0.604, 0.545, "—"],
        ["Qwen 1,5B · prompt v0.4 · R1 %1", "1,5B", 0.497, 0.619, 0.551, "+0,006 [−0,006, +0,022]"],
        ["Qwen 1,5B · prompt v0.5 · R1 %1 + R2", "1,5B", 0.587, 0.530, 0.557, "+0,011 [−0,037, +0,062]"],
        ["Qwen 7B (4-bit) · prompt v0.5 · R2", "7B", 0.654, 0.396, 0.493, "−0,052 [−0,122, +0,011]"],
    ], columns=["sistem", "model", "acil P", "acil R", "acil F1", "ML'e göre F1 farkı [%95 GA]"]),
        hide_index=True, width="stretch")
    st.markdown(
        "- **Bulgu 1:** LLM ikinci görüşü acil F1'i istatistiksel olarak anlamlı biçimde artırmadı; tüm güven "
        "aralıkları 0'ı içeriyor.\n"
        "- **Bulgu 2:** Prompt'u HumAID etiket tanımına hizalamak (v0.5) modelin tutarlılığını artırdı ve precision'ı "
        "0,50 → 0,60'a çıkarabildi; recall karşılığında düştü.\n"
        "- **Bulgu 3:** Modeller, *istek/acil ihtiyaç* ile *kurtarma/bağış* sınıflarının sınırında ortak biçimde "
        "etiketle çelişiyor; bu, etiket tanımındaki belirsizliğe işaret ediyor.\n"
        "- Seçimler dev-A'da yapıldı; test kümesi LLM deneylerinde kullanılmadı.")
