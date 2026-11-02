"""Mesaj analizi: tek mesajın açıklamalı sınıflandırması ve toplu deneme."""
import altair as alt
import pandas as pd
import streamlit as st

from common import EXAMPLES, get_predictor
from predictor import LABELS_TR

pred = get_predictor()

st.title("Mesaj analizi", icon=":material/manage_search:", anchor=False)
st.caption("Modelin tek bir mesaj için neden bu kararı verdiğini görün veya birden çok mesajı birlikte deneyin.")

mode = st.segmented_control("Mod", ["Tek mesaj", "Toplu deneme"], default="Tek mesaj", required=True,
                            label_visibility="collapsed")

if mode == "Tek mesaj":
    st.session_state.setdefault("text", EXAMPLES["Acil ihtiyaç"])
    choice = st.pills("Örnek mesajlar (uydurma)", list(EXAMPLES), key="example")
    if choice and st.session_state.get("_last_example") != choice:
        st.session_state.text = EXAMPLES[choice]
    st.session_state._last_example = choice
    text = st.text_area("İngilizce afet mesajı", key="text", height=100)
    if text.strip():
        p = pred.predict(text)
        left, right = st.columns(2, gap="medium")
        with left:
            with st.container(border=True):
                if p.is_urgent:
                    st.error(LABELS_TR[p.label], title="Acil ihtiyaç", icon=":material/emergency:")
                else:
                    st.success(f"`{p.label}`", title=LABELS_TR[p.label], icon=":material/check_circle:")
                st.metric("Acil marjı", f"{p.urgent_margin:+.2f}",
                          help="Acil sınıfı skoru ile en yüksek diğer sınıf skoru arasındaki fark. >0 ise model "
                               "'acil' der; 0'a yakın değerler kararsız mesajlardır.")
                if p.top_words:
                    st.markdown("**Bu karara en çok katkı yapan kelimeler**")
                    st.dataframe(pd.DataFrame(p.top_words, columns=["kelime / öbek", "katkı"]), hide_index=True,
                                 alt="Karara katkı yapan kelimeler", column_config={
                                     "katkı": st.column_config.ProgressColumn(
                                         format="%.3f", min_value=0, max_value=max(v for _, v in p.top_words))})
        with right:
            with st.container(border=True):
                sc = pd.DataFrame({"sınıf": [LABELS_TR[c] for c in p.scores], "skor": list(p.scores.values()),
                                   "seçilen": [c == p.label for c in p.scores]})
                st.markdown("**Sınıf skorları** (LinearSVC karar fonksiyonu; en yüksek skor seçilir)")
                st.altair_chart(alt.Chart(sc).mark_bar(cornerRadiusEnd=3).encode(
                    x=alt.X("skor:Q", title="skor"),
                    y=alt.Y("sınıf:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
                    color=alt.condition("datum.seçilen", alt.value("#DC2626" if p.is_urgent else "#2563EB"),
                                        alt.value("#94A3B8")),
                    tooltip=["sınıf", alt.Tooltip("skor:Q", format=".2f")]).properties(height=360),
                    alt="Sınıf skorları çubuk grafiği")
else:
    batch = st.text_area("Her satıra bir mesaj", value="\n".join(EXAMPLES.values()), height=200, key="batch")
    lines = [l.strip() for l in batch.splitlines() if l.strip()]
    if lines:
        rows = []
        for l in lines[:200]:
            p = pred.predict(l, k_words=3)
            rows.append({"acil": p.is_urgent, "mesaj": l, "sınıf": LABELS_TR[p.label], "marj": p.urgent_margin,
                         "öne çıkan kelimeler": [w for w, _ in p.top_words]})
        df = pd.DataFrame(rows)
        st.metric("Acil işaretlenen", f"{int(df['acil'].sum())} / {len(df)}", border=True, width="content")
        st.dataframe(df, hide_index=True, alt="Toplu sınıflandırma sonuçları", column_config={
            "acil": st.column_config.CheckboxColumn(width="small"),
            "mesaj": st.column_config.TextColumn(width="large"),
            "marj": st.column_config.NumberColumn("acil marjı", format="%+.2f"),
            "öne çıkan kelimeler": st.column_config.ListColumn()})
