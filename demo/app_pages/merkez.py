"""Koordinasyon merkezi (yönetici): canlı olay kuyruğu (aynı olayın ihbarları birleşik), harita ve yoğunluk
haritası, filtreler, olay ayrıntısı, gönderenle yazışma, iç notlar, zaman analizi."""
import os
import time
from collections import Counter, defaultdict
from dataclasses import dataclass

import pandas as pd
import streamlit as st

from common import alarm_wav, get_store, time_ago
from leaflet_map import map_html
from routing import PRIORITY_ORDER
from service import AUTO_NOTICE_BY, LANGUAGES, SUSPICION_TR, change_status
from store import STATUSES, Talep

if not st.session_state.get("admin"):              # menüde zaten yok; doğrudan erişime karşı ikinci kontrol
    st.error("Bu sayfa için yönetici girişi gerekir.", icon=":material/lock:")
    st.stop()
store = get_store()
admin = st.session_state.admin

PRIO_COLOR = {"Kritik": "#DC2626", "Yüksek": "#EA580C", "Normal": "#2563EB", "İncelenecek": "#64748B"}
PRIO_BADGE = {"Kritik": "red", "Yüksek": "orange", "Normal": "blue", "İncelenecek": "gray"}
STATUS_BADGE = {"Yeni": "gray", "Yönlendirildi": "blue", "Ekip yolda": "violet", "Çözüldü": "green"}
STATUS_ICON = {"Yeni": ":material/fiber_new:", "Yönlendirildi": ":material/forward_to_inbox:",
               "Ekip yolda": ":material/directions_car:", "Çözüldü": ":material/task_alt:"}
# Kartta tek dokunuşla bir sonraki adım: durum → (yeni durum, düğme yazısı)
NEXT = {"Yeni": ("Yönlendirildi", "Yönlendir"), "Yönlendirildi": ("Ekip yolda", "Ekip yola çıktı"),
        "Ekip yolda": ("Çözüldü", "Çözüldü")}
LEVELS = ["gps", "harita", "sokak", "mahalle", "semt", "ilçe", "il", ""]       # kesinden kabaya
LEVEL_TR = {"gps": ":green[GPS konumu]", "harita": ":green[haritada işaretlendi]", "sokak": "sokak düzeyi",
            "mahalle": "mahalle düzeyi", "semt": "semt düzeyi", "ilçe": ":orange[yalnızca ilçe]",
            "il": ":orange[yalnızca il]"}
VOICE_MIME = {"m4a": "audio/mp4", "webm": "audio/webm", "wav": "audio/wav", "mp3": "audio/mpeg", "caf": "audio/x-caf"}
SOURCE_TR = {"vatandaş": "Web", "mobil": "Mobil uygulama", "sms": "SMS", "örnek": "Örnek senaryo"}
DURUM_FILTER = {"Açık": ("Yeni", "Yönlendirildi", "Ekip yolda"), "Yeni": ("Yeni",),
                "Sahada": ("Yönlendirildi", "Ekip yolda"), "Çözüldü": ("Çözüldü",), "Tümü": tuple(STATUSES)}
WAIT_ALERT = 15 * 60                                # kritik olay bu kadar süre "Yeni" kalırsa uyarı
# Yoğunluk haritası ve zaman analizi için olay kategorileri (ilk eşleşen; sıra önemli)
CATEGORIES = {
    "Yangın": {"Yangın", "Orman yangını", "Gaz kaçağı", "Elektrik tehlikesi", "Kimyasal / radyasyon"},
    "Sel": {"Sel / su baskını", "Fırtına / hortum"},
    "Kaza": {"Trafik kazası", "Boğulma / suda kaza", "Maden kazası"},
    "Kurtarma": {"Kurtarma", "Heyelan", "Çığ", "Deprem hasarı", "Kayıp kişi"},
    "Sağlık": {"Sağlık"},
    "Temel ihtiyaç": {"Su", "Gıda", "Barınma", "Giysi", "Elektrik / iletişim", "Lojistik", "Kar / yol kapanması"},
}
CAT_COLOR = {"Yangın": "#DC2626", "Sel": "#2563EB", "Kaza": "#EA580C", "Kurtarma": "#9333EA", "Sağlık": "#DB2777",
             "Temel ihtiyaç": "#0D9488", "Diğer": "#64748B"}
DETAIL_TABS = [":material/forum: Yazışma", ":material/campaign: İhbarlar", ":material/history: Notlar ve geçmiş"]
QUICK_REPLIES = ["Ekip yönlendirildi, bulunduğunuz yerde güvende kalın.",
                 "Tam adresinizi (bina no, kat, daire) yazar mısınız?",
                 "Kaç kişi var, yaralı var mı?",
                 "Ekip yolda. Telefonunuzu açık tutun, mümkünse ses verin."]


def fold(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def duration(sec: float) -> str:
    m = int(sec // 60)
    return f"{m} dk" if m < 60 else f"{m // 60} sa {m % 60} dk"


def clock(ts: float, day=False) -> str:
    return time.strftime("%d.%m.%Y %H:%M" if day else "%H:%M", time.localtime(ts))


def category(needs) -> str:
    return next((c for c, members in CATEGORIES.items() if members & set(needs)), "Diğer")


def local_time(ts) -> pd.Timestamp:
    return pd.Timestamp(ts, unit="s", tz="UTC").tz_convert("Europe/Istanbul").tz_localize(None)


@dataclass
class Olay:
    """Aynı olayın ihbarları (store.olay). root: ilk ihbar; items: yeniden eskiye."""
    root: Talep
    items: list
    unread: int

    @property
    def id(self):
        return self.root.id

    @property
    def last(self):
        return self.items[0].zaman

    @property
    def durum(self):
        return self.root.durum

    @property
    def oncelik(self):
        return min((t.oncelik for t in self.items), key=PRIORITY_ORDER.index)

    @property
    def ihtiyaclar(self):
        return list(dict.fromkeys(n for t in sorted(self.items, key=lambda t: t.id) for n in t.ihtiyaclar))

    @property
    def bildirim(self):
        return sum(t.bildirim for t in self.items)

    @property
    def place(self) -> Talep:                         # en kesin konumlu ihbar
        return min(self.items, key=lambda t: (t.lat is None, LEVELS.index(t.konum_duzeyi)
                                              if t.konum_duzeyi in LEVELS else 99))

    @property
    def supheli(self):
        return list(dict.fromkeys(f for t in self.items for f in t.supheli))

    @property
    def sos(self):
        return any(t.sos for t in self.items)

    @property
    def voices(self) -> list:
        """Sesli mesajı olan ihbarlar (eskiden yeniye)."""
        return [t for t in sorted(self.items, key=lambda t: t.id) if t.ses]

    @property
    def dil(self) -> str:
        """Gönderenlerden Türkçe dışında dil kullanan varsa onun adı (görevli yazarken bilsin)."""
        other = [t.dil for t in self.items if t.dil != "tr"]
        return LANGUAGES.get(other[0], "") if other else ""

    @property
    def phones(self) -> list:
        """(ihbar kodu, numara): gönderen "ekipler beni arayabilir" dediyse."""
        return [(t.kod, t.telefon) for t in sorted(self.items, key=lambda t: t.id) if t.telefon]

    @property
    def kategori(self):
        return category(self.ihtiyaclar)


def incidents(talepler, unread) -> list:
    groups = defaultdict(list)
    for t in talepler:
        groups[t.olay].append(t)
    out = []
    for items in groups.values():
        items.sort(key=lambda t: -t.zaman)
        out.append(Olay(min(items, key=lambda t: t.id), items, sum(unread.get(t.id, 0) for t in items)))
    return out


def filtered(olaylar):
    ss = st.session_state
    q = fold(ss.get("f_q", "").strip())
    out = []
    for o in olaylar:
        if o.durum not in DURUM_FILTER[ss.get("f_durum", "Açık")]:
            continue
        if ss.get("f_oncelik") and o.oncelik not in ss.f_oncelik:
            continue
        if ss.get("f_birim") and not {t.birim for t in o.items} & set(ss.f_birim):
            continue
        if ss.get("f_il") and not {t.il for t in o.items} & set(ss.f_il):
            continue
        if ss.get("f_supheli") and not o.supheli:
            continue
        if ss.get("f_mesaj") and not o.unread:
            continue
        if ss.get("f_sos") and not o.sos:
            continue
        if q and not any(q in fold(f"{t.kod} {t.adres} {t.mesaj}") for t in o.items):
            continue
        out.append(o)
    if ss.get("siralama", "En yeni") == "Önceliğe göre":
        return sorted(out, key=lambda o: (o.durum == "Çözüldü", PRIORITY_ORDER.index(o.oncelik), -o.last))
    return sorted(out, key=lambda o: -o.last)          # kronolojik: en son ihbar alan olay en üstte


def table(olaylar, now):
    return pd.DataFrame([{
        "Kod": t.kod, "Olay": o.root.kod, "Olaydaki ihbar": len(o.items), "Öncelik": t.oncelik, "Durum": t.durum,
        "Kategori": o.kategori, "İhtiyaç": ", ".join(t.ihtiyaclar) or "İnceleme", "Birim": t.birim,
        "Adres": t.adres or "Konum belirsiz", "İl": t.il, "Geliş": clock(t.zaman, day=True),
        "Bekleme (dk)": int((now - t.zaman) // 60) if t.durum != "Çözüldü" else None, "Bildirim": t.bildirim,
        "Şüpheli": bool(t.supheli), "Kaynak": SOURCE_TR.get(t.kaynak, t.kaynak), "Mesaj": t.mesaj,
        "Enlem": t.lat, "Boylam": t.lon}
        for o in olaylar for t in o.items]).sort_values("Geliş", ascending=False, ignore_index=True) \
        if olaylar else pd.DataFrame()


# ---- eylemler (geri çağırmalar) -------------------------------------------------------------------------------------
def select(oid):
    st.session_state.secili = oid
    st.session_state.pop("sohbet", None)


def advance(oid, durum):
    change_status(store, oid, durum, by=admin, incident=True)


def set_status(oid, key):
    change_status(store, oid, st.session_state[key], by=admin, incident=True)


def chat_with(tid):
    st.session_state.sohbet = tid
    st.session_state.detay_sekme = DETAIL_TABS[0]


def detach(tid):
    store.detach(tid, by=admin)


def show_late():
    """Uyarıdaki 'Bunları göster': yalnızca bekleyen kritik olaylar."""
    st.session_state.f_durum = "Yeni"
    st.session_state.f_oncelik = ["Kritik"]
    st.session_state.secili = None
    st.session_state.tam_yenile = True


def show_sos():
    """SOS uyarısındaki 'Göster': müdahale bekleyen SOS çağrıları."""
    clear_filters()
    st.session_state.f_durum = "Yeni"
    st.session_state.f_sos = True
    st.session_state.secili = None


def clear_filters():
    for k in ("f_q", "f_oncelik", "f_birim", "f_il", "f_mesaj", "f_sos"):
        st.session_state.pop(k, None)
    st.session_state.f_durum = "Açık"
    st.session_state.f_supheli = False
    st.session_state.tam_yenile = True


# Gösterge kartları tıklanınca listeyi o gruba daraltır; aynı karta yeniden basmak filtreyi kaldırır.
KPI_FILTERS = {"bekleyen": {"f_durum": "Yeni"}, "kritik": {"f_durum": "Yeni", "f_oncelik": ["Kritik"]},
               "sahada": {"f_durum": "Sahada"}, "mesaj": {"f_durum": "Tümü", "f_mesaj": True}}


def kpi_active(key) -> bool:
    ss = st.session_state
    want = KPI_FILTERS[key]
    return (all(ss.get(k) == v for k, v in want.items()) and not ss.get("f_q", "").strip()
            and not ss.get("f_birim") and not ss.get("f_il") and not ss.get("f_supheli")
            and (key == "mesaj" or not ss.get("f_mesaj")) and ("f_oncelik" in want or not ss.get("f_oncelik")))


def kpi_click(key, only=None):
    """only: tek bir olay varsa (ör. tek okunmamış mesaj) doğrudan onun ayrıntısı/yazışması açılır."""
    was = kpi_active(key)
    clear_filters()
    if was:
        return
    for k, v in KPI_FILTERS[key].items():
        st.session_state[k] = v
    st.session_state.secili = only
    st.session_state.pop("sohbet", None)
    if only:
        st.session_state.detay_sekme = DETAIL_TABS[0]


# Tıklanabilir gösterge kartları: kartın düğmesi kartın tamamını kaplar ve görünmezdir; üzerine gelince ve seçiliyken
# çerçeve kırmızılaşır.
KPI_CSS = """<style>
[class*="st-key-kpi_"] {position: relative;}
[class*="st-key-kpi_"] [data-testid="stElementContainer"]:has(.stButton) {
  position: absolute; inset: 0; margin: 0; z-index: 2;}
[class*="st-key-kpi_"] .stButton * {position: static;}
[class*="st-key-kpi_"] .stButton button {position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0;
  cursor: pointer;}
[class*="st-key-kpi_"] [data-testid="stMetric"] {transition: border-color .15s, background-color .15s;}
[class*="st-key-kpi_"]:hover [data-testid="stMetric"] {border-color: #EF4444;}
[class*="st-key-kpi_"][class*="_aktif"] [data-testid="stMetric"] {
  border-color: #EF4444; background-color: rgba(239, 68, 68, .10);}
.st-key-alarm_sesi {display: none;}
.st-key-sos_uyari {border-color: #EF4444; background-color: rgba(239, 68, 68, .12);}
</style>"""
st.html(KPI_CSS)

# ---- başlık ve filtreler ---------------------------------------------------------------------------------------------
st.title("Koordinasyon merkezi", icon=":material/hub:", anchor=False)
st.caption("Yeni ihbarlar en üstte. Bir olayı **Aç** → **Yönlendir** → ekip çıkınca **Ekip yola çıktı** → "
           "iş bitince **Çözüldü**. Gönderene soru sormak için olayın **Yazışma** sekmesini kullanın.")
talepler_all = store.all()
ss = st.session_state
extra = sum(bool(ss.get(k)) for k in ("f_oncelik", "f_birim", "f_il", "f_supheli"))
with st.container(horizontal=True, vertical_alignment="center"):
    st.text_input("Ara", placeholder="Kod, adres veya mesaj ara", key="f_q", icon=":material/search:",
                  label_visibility="collapsed")
    st.selectbox("Durum", list(DURUM_FILTER), key="f_durum", label_visibility="collapsed", width=210,
                 format_func=lambda d: {"Açık": "Açık olaylar", "Yeni": "Yalnızca yeni", "Sahada": "Sahadakiler",
                                        "Çözüldü": "Çözülenler", "Tümü": "Tüm olaylar"}[d])
    with st.popover("Filtreler" + (f" ({extra})" if extra else ""), icon=":material/tune:", width=170):
        st.multiselect("Öncelik", PRIORITY_ORDER, key="f_oncelik", placeholder="Tümü")
        st.multiselect("Birim", sorted({t.birim for t in talepler_all}), key="f_birim", placeholder="Tümü")
        st.multiselect("İl", sorted({t.il for t in talepler_all if t.il}), key="f_il", placeholder="Tümü")
        st.toggle("Yalnızca şüpheli ihbarlar", key="f_supheli")
        st.selectbox("Sıralama", ["En yeni", "Önceliğe göre"], key="siralama")
        st.button("Filtreleri temizle", icon=":material/filter_alt_off:", on_click=clear_filters, width="stretch")


def chat(o: Olay):
    """Gönderenle yazışma. Olayda birden çok ihbar varsa kişi seçilir; istenirse herkese gönderilir."""
    can = [t for t in o.items if t.kaynak != "sms"]
    if not can:
        st.info("Bu olayın ihbarları SMS ile geldi; SMS'e uygulama üzerinden yanıt verilemez. Gönderen, SMS'teki "
                "takip koduyla durumu görebilir.", icon=":material/sms:")
        return
    unread = store.unread()
    pick = st.session_state.get("sohbet")
    if pick not in {t.id for t in can}:
        pick = next((t.id for t in can if unread.get(t.id)), can[-1].id)
    if len(can) > 1:
        pick = st.selectbox(
            "Kiminle", [t.id for t in can], index=[t.id for t in can].index(pick), key=f"sohbet_sec_{o.id}_{pick}",
            format_func=lambda i: next(f"{'● ' if unread.get(t.id) else ''}{t.kod} · {clock(t.zaman)} · "
                                       f"{t.mesaj[:50]}" for t in can if t.id == i))
        st.session_state.sohbet = pick
    target = next(t for t in can if t.id == pick)
    store.mark_read(target.id, "vatandas")

    with st.container(height=300, border=True, autoscroll=True):   # en yeni mesaj görünsün
        msgs = store.messages(target.id)
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(target.mesaj)
            st.caption(f"İhbar · {clock(target.zaman, day=True)} · {SOURCE_TR.get(target.kaynak, target.kaynak)}")
        for m in msgs:
            mine, auto = m.yon == "merkez", m.yazan == AUTO_NOTICE_BY
            avatar = (":material/notifications:" if auto else ":material/support_agent:") if mine \
                else ":material/person:"
            with st.chat_message("assistant" if mine else "user", avatar=avatar):
                st.markdown(m.metin)
                who = "Otomatik bilgilendirme" if auto else m.yazan if mine else "Gönderen"
                st.caption(f"{who} · {clock(m.zaman)}" + (" · okundu" if mine and m.okundu else ""))
    with st.form(f"yaz_{o.id}", clear_on_submit=True, border=False):
        hazir = st.pills("Hazır mesaj", QUICK_REPLIES, key=f"hazir_{o.id}", label_visibility="collapsed")
        text = st.text_area("Gönderene mesaj", placeholder="Gönderen bu mesajı uygulamada (Taleplerim) veya "
                            "takip koduyla web'de görür ve yanıtlayabilir.", height=80)
        herkes = st.checkbox(f"Olayı bildiren herkese gönder ({len(can)} ihbar)") if len(can) > 1 else False
        if st.form_submit_button("Gönder", type="primary", icon=":material/send:"):
            body = text.strip() or (hazir or "")
            if body:
                for t in (can if herkes else [target]):
                    store.send_message(t.id, "merkez", body, yazan=admin)
                st.toast("Mesaj gönderildi.", icon=":material/check_circle:")
                st.rerun(scope="fragment")


def detail(o: Olay, now):
    """Seçili olayın ayrıntısı: konum, ihbarlar, yazışma, durum, iç not ve işlem geçmişi."""
    p = o.place
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.button("Listeye dön", icon=":material/arrow_back:", type="tertiary", key="geri",
                      on_click=select, args=(None,))
            st.space("stretch")
            st.caption(f"Olay {o.root.kod} · ilk ihbar {clock(o.root.zaman)}")
        with st.container(horizontal=True):
            if o.sos:
                st.badge("SOS · tek dokunuşla gönderildi", color="red", icon=":material/sos:")
            st.badge(o.oncelik, color=PRIO_BADGE[o.oncelik])
            st.badge(o.durum, color=STATUS_BADGE[o.durum], icon=STATUS_ICON[o.durum])
            if len(o.items) > 1:
                st.badge(f"{len(o.items)} ihbar · {o.bildirim} kişi", color="blue", icon=":material/groups:")
            for n in o.ihtiyaclar:
                st.badge(n, color="gray")
        st.subheader(p.adres or "Konum belirsiz", anchor=False)
        loc = LEVEL_TR.get(p.konum_duzeyi, p.konum_duzeyi)
        if p.lat is not None:
            st.markdown(f"{loc} · `{p.lat:.5f}, {p.lon:.5f}` · "
                        f"[Haritada aç](https://www.openstreetmap.org/?mlat={p.lat}&mlon={p.lon}#map=17/{p.lat}/{p.lon})"
                        f" · [Yol tarifi](https://www.google.com/maps/dir/?api=1&destination={p.lat},{p.lon})")
        else:
            st.markdown(f"{loc} · :orange[haritada bulunamadı — gönderenle teyit edin]")
        if o.voices:
            st.markdown(":material/mic: **Sesli mesaj** :gray[(model sesi anlayamaz; dinleyip durumu ve birimi "
                        "belirleyin)]")
            for t in o.voices:
                path = store.voice_path(t)
                if os.path.exists(path):
                    st.audio(path, format=VOICE_MIME.get(t.ses.rsplit(".", 1)[-1], "audio/mp4"))
                    st.caption(f"{t.kod} · {clock(t.zaman, day=True)}")
                else:
                    st.caption(f"{t.kod}: ses dosyası bulunamadı")
        if o.dil:
            st.info(f"Gönderen uygulamayı **{o.dil}** kullanıyor. Otomatik bilgilendirmeler bu dilde gider; "
                    "yazışmada mümkünse kısa ve basit cümleler kullanın.", icon=":material/translate:")
        if o.phones:
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(":material/call: **Gönderen aranabilir**", width="content")
                for kod, tel in o.phones[:3]:
                    st.link_button(f"Ara: {tel}", f"tel:{tel}", icon=":material/call:", type="primary",
                                   help=f"{kod} ihbarının sahibi arama izni verdi")
        if o.sos and o.place.lat is None:
            st.info("SOS konumsuz geldi (telefon GPS veremedi). Gönderenle **Yazışma**'dan veya arayarak konumunu "
                    "sorun.", icon=":material/location_off:")
        if o.supheli:
            st.warning("**Doğrulanması gereken noktalar** (talep geçerli, otomatik reddedilmez):\n\n"
                       + "\n".join(f"- {SUSPICION_TR.get(f, f)}" for f in o.supheli), icon=":material/report:")

        c1, c2, c3 = st.columns(3)
        others = sorted({u for t in o.items for u in t.diger_birimler} - {o.root.birim})
        c1.markdown(f"**Sorumlu birim**  \n{o.root.birim}" + (f"  \n:gray[Ayrıca: {', '.join(others)}]" if others
                                                              else ""))
        c2.markdown(f"**Son ihbar**  \n{clock(o.last, day=True)}  \n:gray[{time_ago(o.last, now)}]")
        c3.markdown(f"**Bildiren**  \n{o.bildirim} kişi  \n:gray[{len(o.items)} ayrı ihbar]")

        st.markdown("**Durum**" + (" :gray[(olaydaki bütün ihbarlara uygulanır)]" if len(o.items) > 1 else "")
                    + "  \n:gray[:material/notifications: Durum değişince gönderene otomatik bilgi gider.]")
        key = f"durum_{o.id}_{o.durum}"           # durum başka yerden değişince seçici yeniden kurulsun
        st.segmented_control("Durum", STATUSES, default=o.durum, key=key, label_visibility="collapsed",
                             required=True, on_change=set_status, args=(o.id, key),
                             width="stretch")

        t_chat, t_ihbar, t_gecmis = st.tabs(DETAIL_TABS, key="detay_sekme", on_change="rerun")
        if t_chat.open:
            with t_chat:
                chat(o)
        if t_ihbar.open:
            with t_ihbar:
                reports(o)
        if t_gecmis.open:
            with t_gecmis:
                notes_log(o)


def reports(o: Olay):
    """Olayı oluşturan ihbarlar: her biriyle yazışma, yanlış birleşeni ayırma."""
    unread = store.unread()
    for t in o.items:
        with st.container(border=True):
            st.caption(f"{clock(t.zaman, day=True)} · {t.kod} · {SOURCE_TR.get(t.kaynak, t.kaynak)}"
                       + (f" · {t.bildirim} kişi aynı mesajı gönderdi" if t.bildirim > 1 else "")
                       + (" · :violet[okunmamış mesaj]" if unread.get(t.id) else ""))
            st.markdown(t.mesaj)
            st.caption(f"{t.adres or 'konum belirsiz'} · "
                       + LEVEL_TR.get(t.konum_duzeyi, t.konum_duzeyi or "konum yok"))
            with st.container(horizontal=True):
                if t.kaynak != "sms":
                    st.button("Yazış", key=f"yazis_{t.id}", icon=":material/chat:", type="tertiary",
                              on_click=chat_with, args=(t.id,))
                if len(o.items) > 1:
                    st.button("Olaydan ayır", key=f"ayir_{t.id}", icon=":material/call_split:",
                              type="tertiary", on_click=detach, args=(t.id,),
                              help="Bu ihbar farklı bir olayı anlatıyorsa ayrı olay yap")


def notes_log(o: Olay):
    """İç notlar (yalnızca görevliler) ve olayın zaman sıralı işlem geçmişi."""
    with st.form(f"not_{o.id}", clear_on_submit=True, border=False):
        note = st.text_area("İç not (yalnızca görevliler görür, gönderene gitmez)",
                            placeholder="Ör. Ekip 3 atandı, adres teyit edildi…", height=80)
        if st.form_submit_button("Notu kaydet", icon=":material/note_add:") and note.strip():
            store.add_note(o.root.id, admin, note)
    events = [(t.zaman, f"ihbar alındı · {t.kod} ({SOURCE_TR.get(t.kaynak, t.kaynak)})") for t in o.items]
    for t in o.items:
        tag = f" · {t.kod}" if len(o.items) > 1 else ""
        for h in store.history(t.id):
            if h.eylem == "durum" and t.id != o.root.id:
                continue                    # olay geneli durum değişikliği bir kez gösterilsin
            what = f"durum → **{h.deger}**" if h.eylem == "durum" else f"not: {h.deger}"
            events.append((h.zaman, f"{h.yonetici} · {what}{tag if h.eylem != 'durum' else ''}"))
        for m in store.messages(t.id):
            who = ("otomatik bilgi → gönderen" if m.yazan == AUTO_NOTICE_BY else f"{m.yazan} → gönderen") \
                if m.yon == "merkez" else "gönderen yazdı"
            events.append((m.zaman, f"{who}{tag}: {m.metin[:80]}"))
    st.markdown("\n".join(f"- {clock(z)} · {e}" for z, e in sorted(events)))


def card(o: Olay, now):
    t = o.items[0]
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            if o.sos:
                st.badge("SOS", color="red", icon=":material/sos:")
            st.badge(o.oncelik, color=PRIO_BADGE[o.oncelik],
                     icon=":material/priority_high:" if o.oncelik == "Kritik" else None)
            if len(o.items) > 1:
                st.badge(f"{len(o.items)} ihbar", color="blue", icon=":material/groups:")
            for n in o.ihtiyaclar[:2]:
                st.badge(n, color="gray")
            if o.supheli:
                st.badge("Şüpheli", color="orange", icon=":material/report:")
            if o.voices:
                st.badge("Sesli mesaj", color="violet", icon=":material/mic:")
            if o.dil:
                st.badge(o.dil, color="blue", icon=":material/translate:")
            if o.unread:
                st.badge(f"{o.unread} yeni mesaj", color="violet", icon=":material/mark_chat_unread:")
            st.space("stretch")
            late = o.durum == "Yeni" and o.oncelik == "Kritik" and now - o.root.zaman > WAIT_ALERT
            st.caption((f":red[**{duration(now - o.root.zaman)} bekliyor**]" if late else time_ago(o.last, now))
                       + f" · {o.root.kod}")
        p = o.place
        level = LEVEL_TR.get(p.konum_duzeyi, p.konum_duzeyi)
        st.markdown(f"**:material/location_on: {p.adres or 'Konum belirsiz'}**" + (f" · {level}" if level else ""))
        st.markdown(f":gray[{t.mesaj if len(t.mesaj) <= 160 else t.mesaj[:157] + '…'}]")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(o.durum, color=STATUS_BADGE[o.durum], icon=STATUS_ICON[o.durum])
            st.markdown(f":material/arrow_forward: {o.root.birim}", width="content")
            st.space("stretch")
            if o.durum in NEXT:
                durum, label = NEXT[o.durum]
                st.button(label, key=f"ileri_{o.id}", icon=STATUS_ICON[durum], on_click=advance,
                          args=(o.id, durum), help=f"Olayın durumunu '{durum}' yap")
            st.button("Aç", key=f"ac_{o.id}", icon=":material/open_in_full:",
                      help="Ayrıntı, yazışma ve geçmiş", on_click=select, args=(o.id,))


def density_points(olaylar, kat, pencere, now):
    """Kategori + yaklaşık 5 km'lik hücre başına ihbar sayısı (kabarcık boyu ∝ √ihbar)."""
    cells = defaultdict(list)
    for o in olaylar:
        for t in o.items:
            if t.lat is None or (pencere and now - t.zaman > pencere):
                continue
            c = category(t.ihtiyaclar)
            if kat != "Tümü" and c != kat:
                continue
            cells[(c, round(t.lat / 0.05), round(t.lon / 0.05))].append(t)
    pts, rows = [], []
    for (c, _, _), ts in cells.items():
        n = sum(t.bildirim for t in ts)
        places = Counter(t.adres for t in ts if t.adres).most_common(2)
        pts.append({"lat": sum(t.lat for t in ts) / len(ts), "lon": sum(t.lon for t in ts) / len(ts),
                    "color": CAT_COLOR[c], "radius": 8 + 6 * n ** 0.5, "opacity": 0.6,
                    "title": f"{c} · {n} ihbar",
                    "lines": [p for p, _ in places] + [f"son: {time_ago(max(t.zaman for t in ts), now)}"]})
        rows.append({"Bölge": places[0][0] if places else "—", "Kategori": c, "İhbar": n})
    pts.sort(key=lambda p: -p["radius"])               # büyükler altta, küçükler üstte tıklanabilsin
    return pts, sorted(rows, key=lambda r: -r["İhbar"])


def time_analysis(olaylar, now):
    pencereler = {"Son 6 saat": 6 * 3600, "Son 24 saat": 86400, "Son 7 gün": 7 * 86400, "Tümü": None}
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("**Zaman analizi**")
        st.space("stretch")
        secim = st.segmented_control("Dönem", list(pencereler), default="Son 24 saat", key="zaman_donem",
                                     required=True, label_visibility="collapsed")
    w = pencereler[secim]
    rows = [{"t": t.zaman, "Kategori": category(t.ihtiyaclar), "n": t.bildirim, "olay": o.id}
            for o in olaylar for t in o.items if not w or now - t.zaman <= w]
    if not rows:
        st.info("Bu dönemde ihbar yok.", icon=":material/schedule:")
        return
    df = pd.DataFrame(rows)
    df["Zaman"] = df["t"].map(local_time)
    span = now - df["t"].min()
    freq, birim = (("15min", "15 dk") if span <= 6 * 3600 else ("h", "saat") if span <= 2 * 86400
                   else ("6h", "6 saat") if span <= 8 * 86400 else ("D", "gün"))
    df["Dilim"] = df["Zaman"].dt.floor(freq)
    per = df.groupby("Dilim")["n"].sum()
    age = now - df["t"]
    son, onceki = df[age <= 3600]["n"].sum(), df[(age > 3600) & (age <= 7200)]["n"].sum()
    with st.container(horizontal=True):
        st.metric("İhbar", int(df["n"].sum()), border=True, icon=":material/campaign:",
                  help="Aynı mesajı gönderen kişiler dahil")
        st.metric("Olay", df["olay"].nunique(), border=True, icon=":material/crisis_alert:",
                  help="Birleştirilmiş ihbarlar tek olay sayılır")
        st.metric("Son 1 saat", int(son), int(son - onceki), delta_color="inverse",
                  delta_description="önceki saate göre", border=True, icon=":material/trending_up:")
        st.metric("En yoğun dilim", per.idxmax().strftime("%d.%m %H:%M"), border=True, icon=":material/timeline:",
                  help=f"{int(per.max())} ihbar ({birim}lik dilim)")
    c1, c2 = st.columns([3, 2])
    with c1, st.container(border=True):
        st.markdown(f"**Kategoriye göre ihbarlar ({birim}lik dilimler)**")
        # boş dilimler de görünsün; renkler yoğunluk haritasıyla aynı
        wide = df.pivot_table(index="Dilim", columns="Kategori", values="n", aggfunc="sum", fill_value=0)
        wide = wide.reindex(pd.date_range(wide.index.min(), wide.index.max(), freq=freq), fill_value=0)
        cols = [c for c in CAT_COLOR if c in wide.columns]
        wide = wide[cols]
        wide.index = wide.index.strftime("%d.%m %H:%M")
        st.bar_chart(wide, color=[CAT_COLOR[c] for c in cols], height=300, x_label="Zaman", y_label="İhbar",
                     sort=False, alt="Zaman dilimlerine ve kategorilere göre ihbar sayısı")
    with c2, st.container(border=True):
        st.markdown("**Günün saatlerine göre**")
        h = df.assign(Saat=df["Zaman"].dt.hour).groupby("Saat")["n"].sum().reindex(range(24), fill_value=0)
        st.bar_chart(h.rename("İhbar").reset_index(), x="Saat", y="İhbar", height=300,
                     alt="Günün saatlerine göre ihbar sayısı")
    first = store.first_actions()
    tepki = [{"Kategori": o.kategori, "dk": (first[o.root.id] - o.root.zaman) / 60} for o in olaylar
             if o.root.id in first and (not w or now - o.root.zaman <= w)]
    with st.container(border=True):
        st.markdown("**Kategoriye göre ortalama ilk müdahale süresi (dk)**")
        if tepki:
            d = pd.DataFrame(tepki).groupby("Kategori")["dk"].mean().round(1).reset_index(name="Dakika")
            st.bar_chart(d, x="Kategori", y="Dakika", horizontal=True, sort="-Dakika", color="#64748B",
                         height=60 + 40 * len(d), alt="Kategoriye göre ortalama ilk müdahale süresi")
        else:
            st.caption("Bu dönemde henüz müdahale edilmiş olay yok.")


@st.fragment(run_every="5s")
def live():
    # Filtreyi değiştiren düğmeler (uyarı, filtreyi kaldır) bu bölümün içinde; filtre kutuları dışında. Kutular da
    # yeni değeri göstersin diye sayfanın tamamı yeniden çizilir.
    if st.session_state.pop("tam_yenile", False):
        st.rerun(scope="app")
    talepler = store.all()
    unread = store.unread()
    now = time.time()
    # yeni ihbar ve yeni mesaj bildirimi (bu oturumda daha önce görülmeyenler)
    top = max((t.id for t in talepler), default=0)
    seen = st.session_state.get("seen_id")
    if seen is not None and top > seen:
        fresh = [t for t in talepler if t.id > seen]
        for t in fresh[:3]:
            st.toast(("**SOS çağrısı**" if t.sos else "**Yeni ihbar**")
                     + f" · {t.adres or 'konum belirsiz'}  \n{t.oncelik} → {t.birim}",
                     icon=":material/sos:" if t.sos else ":material/notifications_active:")
        if st.session_state.get("sesli_uyari", True) and any(t.sos or t.oncelik == "Kritik" for t in fresh):
            with st.container(key="alarm_sesi"):                 # gizli (ALARM_CSS); yalnızca ses
                st.audio(alarm_wav(), format="audio/wav", autoplay=True)
    st.session_state.seen_id = top
    msg_total = sum(unread.values())
    if msg_total > st.session_state.get("seen_unread", msg_total):
        st.toast("**Gönderenden yeni mesaj var**", icon=":material/mark_chat_unread:")
    st.session_state.seen_unread = msg_total

    if not talepler:
        with st.container(border=True):
            st.markdown("### Henüz talep yok")
            st.markdown("Vatandaşların web veya mobil uygulamadan gönderdiği talepler burada anında görünür. "
                        "Sunum için **Yönetim** sayfasından örnek senaryoyu yükleyebilirsiniz.")
        return

    olaylar = incidents(talepler, unread)
    # ---- göstergeler (filtreden bağımsız, bütün operasyon; olay bazında) ----
    yeni = [o for o in olaylar if o.durum == "Yeni"]
    son_saat = sum(now - t.zaman < 3600 for t in talepler)
    mesajli = [o for o in olaylar if o.unread]
    cards = [
        ("bekleyen", "Bekleyen olay", len(yeni), ":material/inbox:",
         f"Henüz kimsenin ilgilenmediği olaylar · son 1 saatte {son_saat} ihbar geldi", None),
        ("kritik", "Kritik bekleyen", sum(o.oncelik == "Kritik" for o in yeni), ":material/emergency:",
         "Bekleyenler içinde hayati önemde olanlar (enkaz, yangın, sağlık…)", None),
        ("sahada", "Sahada", sum(o.durum in ("Yönlendirildi", "Ekip yolda") for o in olaylar),
         ":material/directions_car:", "Ekibe yönlendirilmiş veya ekibi yolda olan olaylar", None),
        ("mesaj", "Yeni mesaj", msg_total, ":material/mark_chat_unread:",
         "Gönderenlerden gelen, okunmamış mesajlar" + (" · tek olay: doğrudan yazışma açılır" if len(mesajli) == 1
                                                       else ""),
         mesajli[0].id if len(mesajli) == 1 else None),
    ]
    for col, (key, label, value, icon, tip, only) in zip(st.columns(4), cards):
        active = kpi_active(key)
        # kartın üstünü kaplayan görünmez düğme (CSS: KPI_CSS); seçili kart çerçeveyle belli olur
        with col.container(key=f"kpi_{key}" + ("_aktif" if active else "")):
            st.metric(label, value, border=True, icon=icon)
            st.button(("Filtreyi kaldır: " if active else "Göster: ") + label, key=f"kpi_btn_{key}", help=tip,
                      on_click=kpi_click, args=(key, only), width="stretch")

    sos_wait = [o for o in yeni if o.sos]
    if sos_wait:
        with st.container(border=True, horizontal=True, vertical_alignment="center", key="sos_uyari"):
            st.markdown(f":red[:material/sos: **{len(sos_wait)} SOS çağrısı müdahale bekliyor.**] Gönderen büyük "
                        "olasılıkla yazamıyor; konum ve geri arama bilgisine bakın.")
            st.space("stretch")
            st.button("Göster", type="primary", icon=":material/visibility:", on_click=show_sos, key="sos_goster")

    late = [o for o in yeni if o.oncelik == "Kritik" and now - o.root.zaman > WAIT_ALERT]
    if late:
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.markdown(f":red[:material/alarm: **{len(late)} kritik olay {WAIT_ALERT // 60} dakikadan uzun süredir "
                        "bekliyor.**] Önce bunlarla ilgilenin.")
            st.space("stretch")
            st.button("Bunları göster", type="primary", icon=":material/visibility:", on_click=show_late,
                      key="gec_kalan")

    liste = filtered(olaylar)
    secili = next((o for o in olaylar if o.id == st.session_state.get("secili")), None)

    ss = st.session_state
    narrowed = bool(ss.get("f_q", "").strip() or ss.get("f_oncelik") or ss.get("f_birim") or ss.get("f_il")
                    or ss.get("f_supheli") or ss.get("f_mesaj") or ss.get("f_sos")
                    or ss.get("f_durum", "Açık") != "Açık")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown(f"**{len(liste)}** olay gösteriliyor" + (" :gray[(filtreli)]" if narrowed else ""),
                    width="content")
        if narrowed:
            st.button("Filtreyi kaldır", type="tertiary", icon=":material/filter_alt_off:", on_click=clear_filters,
                      key="temizle")
        st.space("stretch")
        st.caption(f":green[:material/circle:] Canlı · {time.strftime('%H:%M:%S')}", width="content")
        st.toggle("Sesli uyarı", key="sesli_uyari", value=True,
                  help="Yeni SOS veya kritik ihbar gelince kısa bir alarm sesi çalar")
        st.button("Yenile", icon=":material/refresh:", key="yenile", help="Listeyi şimdi güncelle")

    t_map, t_table, t_stats = st.tabs([":material/map: Harita ve liste", ":material/table_rows: Tablo",
                                       ":material/bar_chart: İstatistik"], key="gorunum", on_change="rerun")
    if t_map.open:
        with t_map:
            map_view(liste, secili, now)
    if t_table.open:
        with t_table:
            table_view(liste, now)
    if t_stats.open:
        with t_stats:
            stats_view(liste, now)


def map_view(liste, secili, now):
    left, right = st.columns([3, 2], gap="medium")
    with left:
        t_olay, t_yog = st.tabs([":material/location_on: Olaylar", ":material/blur_on: Yoğunluk"], key="katman",
                                on_change="rerun")
        if t_olay.open:
            with t_olay:
                pts = []
                for o in sorted(liste, key=lambda o: (bool(secili and o.id == secili.id), o.last)):
                    p = o.place
                    if p.lat is None:
                        continue
                    pts.append({"lat": p.lat, "lon": p.lon,
                                "color": PRIO_COLOR[o.oncelik] if o.durum != "Çözüldü" else "#16A34A",
                                "radius": (14 if secili and o.id == secili.id else 8) + 2 * min(o.bildirim, 6),
                                "title": f"{o.oncelik} · {', '.join(o.ihtiyaclar) or 'İnceleme'}"
                                         + (f" · {o.bildirim} kişi" if o.bildirim > 1 else ""),
                                "lines": [p.adres, o.items[0].mesaj,
                                          f"→ {o.root.birim} · {o.durum} · {o.root.kod}"]})
                st.iframe(map_html(pts, height=580), height=590, alt=f"Haritada {len(pts)} olay")
                st.markdown(" ".join(f":{PRIO_BADGE[p]}-badge[:material/circle: {p}]" for p in PRIORITY_ORDER)
                            + " :green-badge[:material/circle: Çözüldü] · daire büyüklüğü = bildiren kişi sayısı"
                            + (f" · :orange[{len(liste) - len(pts)} olayın konumu haritada yok]"
                               if len(liste) > len(pts) else ""))
        if t_yog.open:
            with t_yog:
                with st.container(horizontal=True):
                    kat = st.pills("Kategori", ["Tümü", *CAT_COLOR], default="Tümü", key="yog_kat",
                                   label_visibility="collapsed") or "Tümü"
                    st.space("stretch")
                    pen = st.segmented_control("Dönem", ["1 sa", "6 sa", "24 sa", "Tümü"], default="24 sa",
                                               key="yog_donem", required=True, label_visibility="collapsed")
                pencere = {"1 sa": 3600, "6 sa": 6 * 3600, "24 sa": 86400, "Tümü": None}[pen]
                pts, rows = density_points(liste, kat, pencere, now)
                st.iframe(map_html(pts, height=520), height=530, alt="İhbar yoğunluk haritası")
                st.markdown(" ".join(f"<span style='color:{c}'>●</span> {k}" for k, c in CAT_COLOR.items())
                            + " · daire büyüklüğü = ~5 km içindeki ihbar sayısı", unsafe_allow_html=True)
                if rows:
                    st.markdown("**En yoğun bölgeler**")
                    st.dataframe(pd.DataFrame(rows[:6]), hide_index=True, height=38 * (min(len(rows), 6) + 1) + 2)
                else:
                    st.caption("Bu kategori ve dönemde ihbar yok.")
    with right, st.container(height=700, border=False):
        if secili:
            detail(secili, now)
        elif not liste:
            st.info("Filtrelere uyan olay yok.", icon=":material/filter_alt_off:")
        for o in [] if secili else liste:
            card(o, now)


def table_view(liste, now):
    df = table(liste, now)
    if df.empty:
        st.info("Filtrelere uyan olay yok.", icon=":material/filter_alt_off:")
        return
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption("Ayrıntı, yazışma ve durum değişikliği için bir satır seçin.")
        st.space("stretch")
        st.download_button("Excel'e aktar (CSV)", df.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"talepler_{time.strftime('%Y%m%d_%H%M')}.csv", mime="text/csv",
                           icon=":material/download:", on_click="ignore")
    ev = st.dataframe(
        df.drop(columns=["Enlem", "Boylam"]), hide_index=True, on_select="rerun", selection_mode="single-row",
        key="tablo", height=min(38 * (len(df) + 1), 520),
        column_config={
            "Mesaj": st.column_config.TextColumn(width="large"),
            "Bekleme (dk)": st.column_config.NumberColumn(format="%d dk"),
            "Şüpheli": st.column_config.CheckboxColumn(),
            "Olay": st.column_config.TextColumn(help="Aynı olayı bildiren ihbarlar aynı olay kodunu taşır"),
            "Bildirim": st.column_config.NumberColumn(help="Aynı mesajı gönderen kişi sayısı"),
        })
    rows = ev.selection.rows
    if rows:
        kod = df.iloc[rows[0]]["Kod"]
        o = next(o for o in liste if any(t.kod == kod for t in o.items))
        st.session_state.secili = o.id
        detail(o, now)


def stats_view(liste, now):
    first = store.first_actions()
    tepki = [first[o.root.id] - o.root.zaman for o in liste if o.root.id in first]
    k = st.columns(3)
    k[0].metric("Ort. ilk müdahale", duration(sum(tepki) / len(tepki)) if tepki else "—", border=True,
                icon=":material/timer:", help="İlk ihbardan bir görevlinin ilk durum değişikliğine kadar")
    k[1].metric("Birleşen ihbar", sum(o.bildirim for o in liste) - len(liste), border=True, icon=":material/join:",
                help="Aynı olayı bildiren ve tek olay altında toplanan mükerrer ihbarlar")
    k[2].metric("Çözülen olay", sum(o.durum == "Çözüldü" for o in liste), border=True,
                icon=":material/task_alt:")
    time_analysis(liste, now)
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Birime göre açık olaylar**")
        d = pd.Series([o.root.birim for o in liste if o.durum != "Çözüldü"]).value_counts()
        d = d.rename_axis("Birim").reset_index(name="Olay")
        st.bar_chart(d, x="Birim", y="Olay", horizontal=True, sort="-Olay", height=280,
                     alt="Birime göre açık olay sayısı")
    with c2, st.container(border=True):
        st.markdown("**İle göre olaylar**")
        d = pd.Series([o.place.il or "Belirsiz" for o in liste]).value_counts().head(10)
        d = d.rename_axis("İl").reset_index(name="Olay")
        st.bar_chart(d, x="İl", y="Olay", horizontal=True, sort="-Olay", height=280,
                     alt="İle göre olay sayısı (ilk 10)")

live()
st.caption(f"Görevli: **{admin}** · Ekran kendiliğinden güncellenir; tarayıcıyı yenilemek (F5) oturumu kapatır. "
           "Araştırma demosudur, gerçek bir kuruma iletilmez.")
