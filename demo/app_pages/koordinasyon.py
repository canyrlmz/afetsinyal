"""Deprem koordinasyon paneli (Türkçe): mesaj akışı → öncelik listesi, insan incelemesi ve harita."""
import pandas as pd
import streamlit as st

from common import FEED, get_geocoder, get_tr_predictor
from geocode import GeocodeError
from leaflet_map import map_html
from report import build_report, status, to_markdown
from tr import (LABELS_TR_MODEL, PRIORITY, TR_REVIEW_MARGIN, extract_address, needs_from_prediction,
                to_prediction)

STATUS_TR = {"acil": "Acil", "inceleme": "İncelenecek", "diğer": "Diğer"}
COLOR = {"acil": "#DC2626", "inceleme": "#F59E0B", "diğer": "#64748B"}


@st.cache_data(max_entries=20, show_spinner="Mesajlar sınıflandırılıyor…")
def classify(lines: tuple) -> dict:
    return dict(zip(lines, get_tr_predictor().probs(list(lines))))


st.set_page_config(layout="wide")
st.title("Toplu mesaj analizi", icon=":material/map:", anchor=False)
st.caption("Bir mesaj akışını (ör. sosyal medya) toplu okur, yardım taleplerini öne alır ve konumlarını haritada "
           "gösterir. Kayıt açmaz.")

with st.expander("Mesajlar", icon=":material/forum:"):
    feed_text = st.text_area("Her satıra bir mesaj (varsayılan akış uydurmadır)", "\n".join(FEED), height=280)
    up = st.file_uploader("veya .txt dosyası yükleyin", type=["txt"])
    if up is not None:
        feed_text = up.getvalue().decode("utf-8", errors="replace")

lines = tuple(dict.fromkeys(l.strip() for l in feed_text.splitlines() if l.strip()))[:500]
if not lines:
    st.info("Analiz için en az bir mesaj girin.", icon=":material/info:")
    st.stop()
try:
    probs = classify(lines)
except FileNotFoundError as e:
    st.error(f"{e}. Türkçe model indirilmeli (bkz. demo/DEMO.md).", icon=":material/error:")
    st.stop()

addresses = {}


def locations(text):
    a = addresses[text] = extract_address(text)
    return [a.label] if a else []


all_lines = [l for l in feed_text.splitlines() if l.strip()][:500]
rep = build_report(all_lines, lambda t: to_prediction(probs[t]), review_margin=TR_REVIEW_MARGIN,
                   needs_fn=lambda t, p: needs_from_prediction(p), locations_fn=locations)
urgent = sorted(rep.urgent, key=lambda i: (PRIORITY.index(i.pred.label), -i.pred.urgent_margin))
queue = urgent + rep.review

with st.container(horizontal=True):
    st.metric("Acil yardım talebi", len(rep.urgent), border=True, icon=":material/emergency:")
    st.metric("İncelenecek", len(rep.review), border=True, icon=":material/rate_review:",
              help="Model emin değil: yardım talebi olabilir, bir kişinin okuması gerekir.")
    st.metric("Toplam mesaj", rep.total, border=True, icon=":material/forum:",
              help=f"{rep.unique} farklı mesaj; aynı mesajın tekrarları birleştirildi.")
if rep.needs:
    st.markdown("**En çok istenen:** " + " ".join(f":red-badge[{n} · {c}]" for n, c in rep.needs.most_common(6)))

# ---- harita ---------------------------------------------------------------------------------------------------------
with st.container(border=True):
    st.markdown(":red-badge[:material/circle: Acil] :orange-badge[:material/circle: İncelenecek] "
                ":gray-badge[:material/circle: Diğer]")
    if not st.session_state.get("use_map", True):
        st.caption("Harita kapalı (kenar çubuğundan açılabilir).")
    else:
        geo = get_geocoder()
        points, missing, err, seen = [], [], None, {}
        todo = [q for a in addresses.values() if a for q, _ in a.queries()[:1]
                if f"search|tr|{q.lower()}" not in geo.cache]
        try:
            with st.spinner(f"{len(todo)} konum haritada aranıyor…" if todo else "Konumlar yükleniyor…"):
                for i in rep.items:
                    a = addresses.get(i.text)
                    if not a:
                        continue
                    hit = next(((p, lvl) for q, lvl in a.queries() if (p := geo.search(q))), None)
                    if hit is None:
                        missing.append(a.label)
                        continue
                    p, lvl = hit
                    k = seen[(p.lat, p.lon)] = seen.get((p.lat, p.lon), -1) + 1
                    s = status(i, rep)
                    points.append({
                        "lat": p.lat + 0.0015 * k, "lon": p.lon + 0.0015 * k, "color": COLOR[s],
                        "radius": 7 + 2 * min(i.count, 4), "order": ("diğer", "inceleme", "acil").index(s),
                        "title": STATUS_TR[s] + (f" · {', '.join(i.needs)}" if i.needs else ""),
                        "lines": [i.text, f"Konum: {a.label} ({lvl} düzeyinde)"]
                                 + ([f"{i.count} kez paylaşıldı"] if i.count > 1 else [])})
        except GeocodeError as e:
            err = str(e)
        if err:
            st.warning(f"Harita için OpenStreetMap'e ulaşılamadı ({err}). Liste aşağıda.", icon=":material/wifi_off:")
        else:
            st.iframe(map_html(sorted(points, key=lambda p: p["order"])), height=540,
                      alt=f"Türkiye haritasında {len(points)} konumlu mesaj")
            st.caption(":material/info: Konum, mesajda geçen en ayrıntılı yer düzeyinden (mahalle, ilçe, il) bulunur. "
                       "Bir noktaya tıklayınca mesaj açılır."
                       + (f" Bulunamayan: {', '.join(missing)}." if missing else ""))

# ---- öncelik listesi ------------------------------------------------------------------------------------------------
with st.container(horizontal=True, vertical_alignment="center"):
    st.subheader("Öncelik listesi", anchor=False)
    show_all = st.toggle("Tüm mesajlar")
    st.download_button("Rapor", to_markdown(rep, labels=LABELS_TR_MODEL, note=(
        "_Otomatik özet. İhtiyaçlar hazır Türkçe deprem modelinden (deprem-ml), konumlar kural tabanlı adres "
        "çıkarımından gelir; ikisinin de başarısı bu veride ölçülmedi. Tek başına karar aracı değildir._")),
        file_name="deprem_raporu.md", mime="text/markdown", icon=":material/download:")
rows = queue + [i for i in rep.items if status(i, rep) == "diğer"] if show_all else queue
st.dataframe(pd.DataFrame([{
    "durum": STATUS_TR[status(i, rep)], "mesaj": i.text, "ihtiyaç": i.needs, "konum": i.locations[0] if i.locations
    else "", "olasılık": max(i.pred.scores.get(k, 0.0) for k in PRIORITY), "tekrar": i.count} for i in rows],
    columns=["durum", "mesaj", "ihtiyaç", "konum", "olasılık", "tekrar"]),
    hide_index=True, alt="Öncelik sırasına göre mesajlar", column_config={
        "durum": st.column_config.TextColumn(width="small"),
        "mesaj": st.column_config.TextColumn(width="large"),
        "ihtiyaç": st.column_config.ListColumn(),
        "olasılık": st.column_config.ProgressColumn("ihtiyaç olasılığı", format="percent", min_value=0, max_value=1,
                                                    help="Modelin en olası ihtiyaç için verdiği olasılık"),
        "tekrar": st.column_config.NumberColumn(width="small")})
st.caption("Sınıflandırma bu bilgisayarda yapılır. Harita için yalnızca adres (ör. \"Defne, Hatay\") "
           "OpenStreetMap'e gönderilir; mesaj metni gönderilmez. Panel okuma sırası önerir, karar vermez.")
