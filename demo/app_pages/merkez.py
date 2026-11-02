"""Koordinasyon merkezi (yönetici): gelen talepler canlı olarak; harita, öncelik kartları, durum takibi."""
import time

import streamlit as st

from common import FEED, get_geocoder, get_store, get_tr_predictor, time_ago
from leaflet_map import map_html
from routing import PRIORITY_ORDER
from service import SUSPICION_TR, analyze, submit
from store import STATUSES

st.set_page_config(layout="wide")
if not st.session_state.get("admin"):              # menüde zaten yok; doğrudan erişime karşı ikinci kontrol
    st.error("Bu sayfa için yönetici girişi gerekir.", icon=":material/lock:")
    st.stop()
store = get_store()

PRIO_COLOR = {"Kritik": "#DC2626", "Yüksek": "#EA580C", "Normal": "#2563EB", "İncelenecek": "#64748B"}
PRIO_BADGE = {"Kritik": "red", "Yüksek": "orange", "Normal": "blue", "İncelenecek": "gray"}
STATUS_ICON = {"Yeni": ":material/fiber_new:", "Yönlendirildi": ":material/forward_to_inbox:",
               "Ekip yolda": ":material/directions_car:", "Çözüldü": ":material/task_alt:"}


def load_example():
    lines = FEED
    probs = get_tr_predictor().probs(lines)
    now = time.time()
    for k, (text, p) in enumerate(zip(lines, probs)):
        submit(store, analyze(text, p, get_geocoder()), kaynak="örnek", zaman=now - 60 * (3 * (len(lines) - k)))


@st.dialog("Tüm talepler silinsin mi?")
def confirm_clear():
    st.write("Bu bilgisayardaki bütün demo talepleri silinir. Bu işlem geri alınamaz.")
    c1, c2 = st.columns(2)
    if c1.button("Vazgeç", width="stretch"):
        st.rerun()
    if c2.button("Sil", type="primary", width="stretch"):
        store.clear()
        st.session_state.pop("seen_id", None)
        st.rerun()


def set_status(tid):
    store.set_status(tid, st.session_state[f"durum_{tid}"])


with st.container(horizontal=True, vertical_alignment="center"):
    st.title("Koordinasyon merkezi", icon=":material/hub:", anchor=False)
    with st.popover("Demo", icon=":material/tune:"):
        if st.button("Örnek senaryoyu yükle", icon=":material/playlist_add:", width="stretch"):
            with st.spinner("Örnek talepler işleniyor…"):
                load_example()
            st.rerun()
        if st.button("Tüm talepleri sil", icon=":material/delete:", width="stretch"):
            confirm_clear()


@st.fragment(run_every="4s")
def live():
    talepler = store.all()
    now = time.time()
    # yeni talep bildirimi (bu oturumda daha önce görülmeyenler)
    top = max((t.id for t in talepler), default=0)
    seen = st.session_state.get("seen_id")
    if seen is not None and top > seen:
        for t in [t for t in talepler if t.id > seen][:3]:
            st.toast(f"**Yeni yardım talebi** · {t.adres or 'konum belirsiz'}  \n{t.oncelik} → {t.birim}",
                     icon=":material/notifications_active:")
    st.session_state.seen_id = top

    if not talepler:
        with st.container(border=True):
            st.markdown("### Henüz talep yok")
            st.markdown("Vatandaş ekranından (**Yardım iste**) gönderilen talepler burada anında görünür. "
                        "Sunum için sağ üstteki **Demo** menüsünden örnek senaryoyu yükleyebilirsiniz.")
        return

    acik = [t for t in talepler if t.durum != "Çözüldü"]
    with st.container(horizontal=True):
        st.metric("Yeni talep", sum(t.durum == "Yeni" for t in talepler), border=True, icon=":material/fiber_new:")
        st.metric("Kritik (açık)", sum(t.oncelik == "Kritik" for t in acik), border=True,
                  icon=":material/emergency:", help="Arama kurtarma ve sağlık talepleri")
        st.metric("Sahada", sum(t.durum in ("Yönlendirildi", "Ekip yolda") for t in talepler), border=True,
                  icon=":material/directions_car:")
        st.metric("Çözüldü", sum(t.durum == "Çözüldü" for t in talepler), border=True, icon=":material/task_alt:")

    goster = st.segmented_control("Göster", ["Açık talepler", "Tümü"], default="Açık talepler", required=True,
                                  label_visibility="collapsed", key="goster")
    liste = acik if goster == "Açık talepler" else talepler
    liste = sorted(liste, key=lambda t: (t.durum == "Çözüldü", PRIORITY_ORDER.index(t.oncelik), -t.zaman))

    left, right = st.columns([3, 2], gap="medium")
    with left:
        pts = [{"lat": t.lat, "lon": t.lon, "color": PRIO_COLOR[t.oncelik] if t.durum != "Çözüldü" else "#16A34A",
                "radius": 8 + 2 * min(t.bildirim, 4), "title": f"{t.oncelik} · {', '.join(t.ihtiyaclar) or 'İnceleme'}",
                "lines": [t.adres, t.mesaj, f"→ {t.birim} · {t.durum} · {t.kod}"]}
               for t in reversed(liste) if t.lat is not None]
        st.iframe(map_html(pts, height=600), height=610, alt=f"Haritada {len(pts)} talep")
        st.markdown(" ".join(f":{PRIO_BADGE[p]}-badge[:material/circle: {p}]" for p in PRIORITY_ORDER)
                    + " :green-badge[:material/circle: Çözüldü]")
    with right:
        with st.container(height=640, border=False):
            for t in liste:
                with st.container(border=True):
                    with st.container(horizontal=True, vertical_alignment="center"):
                        st.badge(t.oncelik, color=PRIO_BADGE[t.oncelik],
                                 icon=":material/priority_high:" if t.oncelik == "Kritik" else None)
                        for n in t.ihtiyaclar[:3]:
                            st.badge(n, color="gray")
                        st.caption(f"{time_ago(t.zaman, now)} · {t.kod}"
                                   + (f" · {t.bildirim} kişi bildirdi" if t.bildirim > 1 else ""))
                    st.markdown(f"**:material/location_on: {t.adres or 'Konum belirsiz'}**"
                                + {"gps": " · :green[GPS]", "harita": " · :green[haritada işaretlendi]",
                                   "sokak": " · sokak", "mahalle": " · mahalle", "semt": " · semt", "ilçe": " · :orange[yalnızca ilçe]",
                                   "il": " · :orange[yalnızca il]"}.get(t.konum_duzeyi, ""))
                    st.markdown(f"> {t.mesaj}")
                    if t.supheli:
                        st.markdown(":orange-badge[:material/report: Şüpheli] " + "; ".join(
                            SUSPICION_TR.get(f, f) for f in t.supheli) + " — talep geçerli, lütfen doğrulayın.")
                    st.markdown(f":material/arrow_forward: **{t.birim}**"
                                + (f" · ayrıca {', '.join(t.diger_birimler)}" if t.diger_birimler else ""))
                    st.segmented_control("Durum", STATUSES, default=t.durum, key=f"durum_{t.id}",
                                         label_visibility="collapsed", required=True, on_change=set_status,
                                         args=(t.id,), format_func=lambda s: f"{STATUS_ICON[s]} {s}")


live()
st.caption("Araştırma demosudur: talepler bu bilgisayarda saklanır, gerçek bir kuruma iletilmez. İhtiyaç tespiti "
           "hazır Türkçe deprem modeliyle (deprem-ml) yapılır; başarısı bu veride ölçülmemiştir.")
