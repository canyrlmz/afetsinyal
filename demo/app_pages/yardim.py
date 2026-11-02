"""Vatandaş ekranı: yardım mesajı yaz → konumu ve ihtiyacı kontrol et (haritada işaretle) → gönder (takip kodu)."""
import time

import streamlit as st

from common import get_geocoder, get_store, get_tr_predictor
from map_picker import map_picker
from service import analyze, apply_pin, submit
from tr import ILCELER, ILLER, Address, extract_address

st.set_page_config(layout="centered")
ss = st.session_state
ss.setdefault("step", "yaz")
ss.setdefault("pick_ver", 0)
ss.setdefault("map_ver", 0)

NEED_ICON = {"Yangın": ":material/local_fire_department:", "Kurtarma": ":material/construction:", "Sağlık": ":material/medical_services:",
             "Su": ":material/water_drop:", "Gıda": ":material/restaurant:", "Barınma": ":material/camping:",
             "Giysi": ":material/checkroom:", "Elektrik / iletişim": ":material/bolt:",
             "Lojistik": ":material/local_shipping:", "Güvenlik (yağma)": ":material/local_police:"}
ZOOM = {"sokak": 17, "mahalle": 15, "semt": 15, "harita": 16, "gps": 16, "ilçe": 12, "il": 11}
LEVEL_TR = {"ilçe": "ilçe", "il": "il"}
ILLER_SIRALI = sorted(ILLER, key=lambda s: s.replace("Ç", "C~").replace("İ", "I~").replace("Ş", "S~")
                      .replace("Ö", "O~").replace("Ü", "U~"))


def reset():
    for k in ("msg", "probs", "analysis", "result", "pick_t"):
        ss.pop(k, None)
    ss.step = "yaz"
    ss.pick_ver += 1


def message_thread(t):
    """Koordinasyon merkeziyle yazışma (takip koduyla açılır)."""
    store = get_store()
    store.mark_read(t.id, "merkez")
    msgs = store.messages(t.id)
    st.markdown("##### :material/forum: Koordinasyon merkezi ile yazışma")
    if not msgs:
        st.caption("Henüz mesaj yok. Ekipler size buradan soru sorabilir; ek bilgi vermek isterseniz yazabilirsiniz.")
    for m in msgs:
        merkez = m.yon == "merkez"
        with st.chat_message("assistant" if merkez else "user",
                             avatar=":material/support_agent:" if merkez else ":material/person:"):
            st.markdown(m.metin)
            st.caption(("Koordinasyon merkezi" if merkez else "Siz") + " · "
                       + time.strftime("%d.%m %H:%M", time.localtime(m.zaman)))
    with st.form(f"yanit_{t.id}", clear_on_submit=True, border=False):
        text = st.text_input("Yanıtınız", placeholder="Ör. Bina no 9, 3. kat. 2 kişi var.")
        if st.form_submit_button("Gönder", icon=":material/send:") and text.strip():
            store.send_message(t.id, "vatandas", text)
            st.rerun()


def run_analysis(address=None):
    ss.analysis = analyze(ss.msg, ss.probs, get_geocoder(), address=address)
    ss.map_ver += 1


# ---- 1. mesaj --------------------------------------------------------------------------------------------------------
if ss.step == "yaz":
    st.title("Yardım isteyin", icon=":material/sos:", anchor=False)
    st.markdown("#### Ne olduğunu ve **nerede** olduğunuzu yazın. Mesajınız ilgili ekibe iletilir.")
    st.error("**Hayati tehlike varsa hemen [112'yi arayın](tel:112).**", icon=":material/call:")
    msg = st.text_area("Mesajınız", height=170, max_chars=600, value=ss.get("msg", ""),
                       placeholder="Örnek: Antakya Cumhuriyet Mahallesi 5. Sokak'ta enkaz altında 2 kişi var, "
                                   "ses geliyor.")
    st.caption(":material/lightbulb: İl, ilçe, mahalle ve sokak adını yazarsanız ekipler sizi daha hızlı bulur. "
               "Bir sonraki adımda yerinizi haritada da işaretleyebilirsiniz.")
    if st.button("Devam", type="primary", icon=":material/arrow_forward:", width="stretch"):
        if len(msg.strip()) < 10:
            st.warning("Lütfen ne olduğunu biraz daha ayrıntılı yazın.", icon=":material/edit:")
        else:
            ss.msg = msg.strip()
            with st.spinner("Mesajınız okunuyor ve konumunuz aranıyor…"):
                ss.probs = get_tr_predictor().probs([ss.msg])[0]
                run_analysis()
            ss.pick_ver += 1
            ss.pop("pick_t", None)
            ss.step = "onay"
            st.rerun()

    with st.expander("Daha önce talep gönderdim", icon=":material/search:"):
        kod = st.text_input("Takip kodunuz", placeholder="TR-K7M2QX")
        if kod.strip():
            t = get_store().by_code(kod)
            if t is None:
                st.warning("Bu kodla bir talep bulunamadı.")
            else:
                st.markdown(f"### Durum: {t.durum}")
                st.markdown(f"Yönlendirilen birim: **{t.birim}**  \nKonum: {t.adres or 'belirtilmedi'}")
                if t.kaynak == "sms" or t.cihaz:          # yazışma yalnızca talebi gönderen cihazda (API ile aynı)
                    st.caption("Koordinasyon merkeziyle yazışma, talebi gönderdiğiniz uygulamada görünür.")
                else:
                    message_thread(t)

# ---- 2. kontrol ------------------------------------------------------------------------------------------------------
elif ss.step == "onay":
    a = ss.analysis
    st.title("Bilgileri kontrol edin", icon=":material/fact_check:", anchor=False)

    with st.container(border=True):
        st.markdown("##### :material/location_on: Konumunuz")
        if a.place:
            st.markdown(f"### {a.place}")
        for note in a.notes:
            st.info(note, icon=":material/info:")
        if a.level in ("harita", "gps"):
            st.success("Yeriniz haritada işaretlendi. Gerekirse iğneyi sürükleyerek düzeltebilirsiniz.",
                       icon=":material/where_to_vote:")
        elif a.exact:
            st.caption("Mesajınızdaki adrese göre bulundu. Yanlışsa haritada doğru yere dokunun.")
        elif a.lat is not None:
            st.warning(f"Tam adresiniz haritada bulunamadı, **{LEVEL_TR[a.level]} merkezi** gösteriliyor. "
                       "Ekiplerin sizi bulabilmesi için **haritada tam yerinize dokunun.**",
                       icon=":material/touch_app:")
        else:
            st.warning("Mesajınızda konum bulunamadı. **Haritada yerinize dokunun** veya aşağıdan il / ilçe seçin.",
                       icon=":material/touch_app:")

        lat, lon, zoom = (a.lat, a.lon, ZOOM.get(a.level, 12)) if a.lat is not None else (38.9, 35.2, 5)
        pick = map_picker(lat, lon, zoom, key=f"pick_{ss.pick_ver}", version=str(ss.map_ver), height=300)
        if pick and pick.get("t") != ss.get("pick_t"):
            ss.pick_t = pick.get("t")
            with st.spinner("İşaretlediğiniz yerin adresi bulunuyor…"):
                apply_pin(a, pick["lat"], pick["lon"], pick.get("source", "harita"), get_geocoder())
            st.rerun()

        with st.expander("Haritayı kullanamıyorum: il / ilçe seç", icon=":material/edit_location_alt:",
                         expanded=a.lat is None and not a.place):
            il = st.selectbox("İl", ILLER_SIRALI, placeholder="İl seçin",
                              index=ILLER_SIRALI.index(a.address.il) if a.address.il in ILLER_SIRALI else None)
            ilce = ""
            if il in ILCELER:
                opts = ["Merkez"] + ILCELER[il]
                ilce = st.selectbox("İlçe", opts, index=opts.index(a.address.ilce) if a.address.ilce in opts else 0)
            elif il:
                ilce = st.text_input("İlçe", value=a.address.ilce if a.address.il == il else "")
            detay = st.text_input("Mahalle, sokak, bina (isteğe bağlı)", placeholder="Cumhuriyet Mah. 5. Sokak")
            if st.button("Konumu kaydet", icon=":material/check:", disabled=not il):
                d = extract_address(detay) if detay.strip() else Address()
                run_analysis(Address(il=il, ilce="" if ilce == "Merkez" else ilce.strip(), mahalle=d.mahalle,
                                     cadde=d.cadde, sokak=d.sokak, bina=d.bina))
                ss.pick_ver += 1
                st.rerun()

    with st.container(border=True):
        st.markdown("##### :material/volunteer_activism: İhtiyacınız")
        if a.needs:
            st.markdown("  ".join(f":red-badge[{NEED_ICON.get(n, '')} {n}]" for n in a.needs))
        if a.route.unit == "Koordinasyon merkezi":
            st.markdown("Mesajınızı bir görevli okuyup ilgili ekibe yönlendirecek.")
        else:
            st.markdown(f"Yönlendirilecek birim: **{a.route.unit}**"
                        + (f" (ayrıca {', '.join(a.route.other_units)})" if a.route.other_units else ""))

    with st.container(border=True):
        st.markdown("##### :material/chat: Mesajınız")
        st.markdown(f"> {a.text}")

    ready = bool(a.place) or a.lat is not None
    if st.button("Yardım talebini gönder", type="primary", icon=":material/send:", width="stretch",
                 disabled=not ready):
        ss.result = submit(get_store(), a)
        ss.step = "tamam"
        st.rerun()
    if not ready:
        st.caption("Göndermek için yerinizi haritada işaretleyin veya il seçin.")
    st.button("Mesajı değiştir", icon=":material/arrow_back:", width="stretch",
              on_click=lambda: ss.update(step="yaz"))

# ---- 3. gönderildi ---------------------------------------------------------------------------------------------------
else:
    t, new = ss.result
    st.title("Talebiniz alındı", icon=":material/check_circle:", anchor=False)
    with st.container(border=True):
        st.markdown("Takip kodunuz")
        st.markdown(f"# {t.kod}")
        st.caption("Bu kodu not edin. Talebinizin durumunu bu kodla sorgulayabilirsiniz.")
    if t.birim == "Koordinasyon merkezi":
        st.success("Talebiniz koordinasyon merkezine ulaştı; bir görevli ilgili ekibe yönlendirecek.",
                   icon=":material/assignment_turned_in:")
    else:
        st.success(f"Talebiniz **{t.birim}** birimine yönlendirildi.", icon=":material/assignment_turned_in:")
    if not new:
        st.info(f"Bu talep daha önce de bildirilmiş ({t.bildirim}. bildirim). Ekipler haberdar.",
                icon=":material/group:")
    st.markdown("#### Bu sırada")
    st.markdown("- Güvenli bir yerde kalın, mümkünse açık alanda bekleyin.\n"
                "- Telefonunuzun şarjını idareli kullanın.\n"
                "- Enkaz altındaysanız sesinizi korumak için duvara veya borulara vurun.")
    st.error("**Durum ağırlaşırsa hemen [112'yi arayın](tel:112).**", icon=":material/call:")
    st.button("Yeni talep oluştur", icon=":material/add:", width="stretch", on_click=reset)

st.caption("Araştırma demosudur: talepler bu bilgisayarda saklanır, gerçek bir kuruma iletilmez.")
