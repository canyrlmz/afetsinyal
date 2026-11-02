"""Yönetim: görevli hesapları (süper yönetici ekler / düzenler), sistem durumu, sunum verisi, araştırma sayfaları."""
import time

import streamlit as st

from auth import (MIN_PASSWORD, ROLES, USERNAME_RE, hash_password, load_roles, load_users, save_users,
                  users_file, verify_password)
from common import FEED, get_geocoder, get_store, get_tr_predictor, tr_ready
from service import analyze, submit

if not st.session_state.get("admin"):
    st.error("Bu sayfa için görevli girişi gerekir.", icon=":material/lock:")
    st.stop()
store = get_store()
admin = st.session_state.admin
is_super = load_roles().get(admin) == "super"

# Örnek senaryoda koordinatörlerin yaptığı işlemler: (akıştaki sıra, durum, talepten kaç dk sonra)
EXAMPLE_ACTIONS = [(0, "Yönlendirildi", 4), (0, "Ekip yolda", 11), (2, "Yönlendirildi", 9), (3, "Yönlendirildi", 6),
                   (3, "Ekip yolda", 14), (5, "Yönlendirildi", 12), (7, "Yönlendirildi", 7), (12, "Çözüldü", 3)]


def load_example():
    lines = FEED
    probs = get_tr_predictor().probs(lines)
    now = time.time()
    ids = []
    for k, (text, p) in enumerate(zip(lines, probs)):
        t, _ = submit(store, analyze(text, p, get_geocoder()), kaynak="örnek", zaman=now - 60 * (3 * (len(lines) - k)))
        ids.append(t)
    for k, durum, dk in EXAMPLE_ACTIONS:
        t = ids[k]
        store.set_status(t.id, durum, by="örnek", zaman=min(now, t.zaman + 60 * dk))


def password_problem(pw: str, pw2: str) -> str:
    if len(pw) < MIN_PASSWORD:
        return f"Şifre en az {MIN_PASSWORD} karakter olmalı."
    if pw != pw2:
        return "Şifreler aynı değil."
    return ""


@st.dialog("Tüm talepler silinsin mi?")
def confirm_clear():
    st.write("Bu bilgisayardaki bütün talepler, yazışmalar ve işlem geçmişi silinir. Bu işlem geri alınamaz.")
    c1, c2 = st.columns(2)
    if c1.button("Vazgeç", width="stretch"):
        st.rerun()
    if c2.button("Sil", type="primary", width="stretch"):
        store.clear()
        st.session_state.pop("seen_id", None)
        st.session_state.pop("secili", None)
        st.rerun()


@st.dialog("Hesap kaldırılsın mı?")
def confirm_remove(user):
    st.write(f"**{user}** hesabı kaldırılır; bu görevli açık oturumu dahil hemen giriş yapamaz. Yaptığı işlemler "
             "geçmişte kalır.")
    c1, c2 = st.columns(2)
    if c1.button("Vazgeç", width="stretch"):
        st.rerun()
    if c2.button("Kaldır", type="primary", width="stretch"):
        users, roles = load_users(), load_roles()
        users.pop(user, None)
        try:
            save_users(users, roles=roles)
            st.session_state.flash = f"'{user}' hesabı kaldırıldı."
        except ValueError:
            st.session_state.flash = "Kaldırılamadı: en az bir süper yönetici kalmalı."
        st.rerun()


# Geniş düzende formlar yayılmasın: içerik ortada sabit genişlikte
with st.container(horizontal=True, horizontal_alignment="center"), st.container(width=960):
    st.title("Yönetim", icon=":material/settings:", anchor=False)
    if msg := st.session_state.pop("flash", None):
        st.toast(msg, icon=":material/check_circle:")

    t_gorev, t_sistem, t_sunum, t_arastirma = st.tabs(
        [":material/badge: Görevliler", ":material/monitor_heart: Sistem", ":material/slideshow: Sunum verisi",
         ":material/science: Araştırma"], key="yonetim_sekme")

    with t_gorev:
        users, roles = load_users(), load_roles()
        st.markdown("##### Hesaplar")
        for u in sorted(users, key=lambda u: (roles[u] != "super", u)):
            with st.container(border=True, horizontal=True, vertical_alignment="center"):
                st.markdown(f":material/person: **{u}**" + (" :gray[(siz)]" if u == admin else ""), width="content")
                st.badge(ROLES[roles[u]], color="red" if roles[u] == "super" else "blue",
                         icon=":material/shield_person:" if roles[u] == "super" else None)
                st.space("stretch")
                if is_super and u != admin:
                    if st.button("Kaldır", key=f"kaldir_{u}", icon=":material/person_remove:", type="tertiary"):
                        confirm_remove(u)

        if is_super:
            st.markdown("##### Yeni görevli ekle")
            with st.form("yeni_gorevli", clear_on_submit=True):
                c1, c2 = st.columns(2)
                yeni = c1.text_input("Kullanıcı adı", placeholder="ör. ayse.k",
                                     help="3-32 karakter: küçük harf, rakam, . _ -").strip().lower()
                rol = c2.selectbox("Rol", ["gorevli", "super"], format_func=ROLES.get,
                                   help="Süper yönetici görevli ekleyip kaldırabilir; görevli yalnızca "
                                        "operasyonu yürütür.")
                c3, c4 = st.columns(2)
                pw = c3.text_input("Geçici şifre", type="password", autocomplete="new-password")
                pw2 = c4.text_input("Şifre (tekrar)", type="password", autocomplete="new-password")
                if st.form_submit_button("Görevliyi ekle", type="primary", icon=":material/person_add:"):
                    problem = ("Kullanıcı adı 3-32 karakter olmalı (küçük harf, rakam, . _ -)."
                               if not USERNAME_RE.match(yeni) else "Bu kullanıcı adı zaten var." if yeni in users
                               else password_problem(pw, pw2))
                    if problem:
                        st.error(problem, icon=":material/error:")
                    else:
                        users[yeni] = hash_password(pw)
                        save_users(users, roles={**roles, yeni: rol})
                        st.session_state.flash = f"'{yeni}' eklendi ({ROLES[rol]}). Şifreyi görevliye iletin."
                        st.rerun()

            st.markdown("##### Hesabı düzenle")
            with st.form("duzenle"):
                c1, c2 = st.columns(2)
                kim = c1.selectbox("Görevli", sorted(users))
                yeni_rol = c2.selectbox("Rol", ["(değiştirme)", *ROLES], format_func=lambda r: ROLES.get(r, r))
                c3, c4 = st.columns(2)
                pw = c3.text_input("Yeni şifre (boş bırakılırsa değişmez)", type="password",
                                   autocomplete="new-password")
                pw2 = c4.text_input("Yeni şifre (tekrar)", type="password", autocomplete="new-password")
                if st.form_submit_button("Kaydet", icon=":material/save:"):
                    problem = password_problem(pw, pw2) if pw or pw2 else ""
                    if problem:
                        st.error(problem, icon=":material/error:")
                    else:
                        if pw:
                            users[kim] = hash_password(pw)
                        if yeni_rol in ROLES:
                            roles[kim] = yeni_rol
                        try:
                            save_users(users, roles=roles)
                            st.session_state.flash = f"'{kim}' güncellendi."
                            st.rerun()
                        except ValueError:
                            st.error("En az bir süper yönetici kalmalı.", icon=":material/error:")
        else:
            st.info("Görevli eklemek ve hesapları düzenlemek süper yönetici yetkisi gerektirir.",
                    icon=":material/shield_person:")
            st.markdown("##### Şifremi değiştir")
            with st.form("sifrem", clear_on_submit=True):
                old = st.text_input("Mevcut şifre", type="password", autocomplete="current-password")
                pw = st.text_input("Yeni şifre", type="password", autocomplete="new-password")
                pw2 = st.text_input("Yeni şifre (tekrar)", type="password", autocomplete="new-password")
                if st.form_submit_button("Şifreyi değiştir", icon=":material/key:"):
                    problem = ("Mevcut şifre hatalı." if not verify_password(old, users.get(admin, ""))
                               else password_problem(pw, pw2))
                    if problem:
                        st.error(problem, icon=":material/error:")
                    else:
                        users[admin] = hash_password(pw)
                        save_users(users, roles=roles)
                        st.session_state.flash = "Şifreniz değiştirildi."
                        st.rerun()
        st.caption(f"Hesaplar bu bilgisayarda yalnızca şifre özetleriyle tutulur: `{users_file()}`")

    with t_sistem:
        talepler = store.all()
        with st.container(horizontal=True):
            st.metric("Türkçe model", "Hazır" if tr_ready() else "Yükleniyor", border=True, icon=":material/neurology:")
            st.metric("Kayıtlı ihbar", len(talepler), border=True, icon=":material/inbox:")
            st.metric("Olay", len({t.olay for t in talepler}), border=True, icon=":material/crisis_alert:")
            st.metric("Görevli hesabı", len(load_users()), border=True, icon=":material/badge:")
        st.caption(f"Veritabanı: `{store.path}`")

    with t_sunum:
        st.markdown("Örnek deprem senaryosu 14 uydurma mesajla koordinasyon merkezini doldurur (bazı olaylar "
                    "yönlendirilmiş / sahada görünür).")
        with st.container(horizontal=True):
            if st.button("Örnek senaryoyu yükle", icon=":material/playlist_add:", type="primary"):
                with st.spinner("Örnek talepler işleniyor…"):
                    load_example()
                st.toast("Örnek senaryo yüklendi.", icon=":material/check_circle:")
            if is_super:
                if st.button("Yalnızca örnekleri sil", icon=":material/playlist_remove:"):
                    store.clear(kaynak="örnek")
                    st.toast("Örnek talepler silindi.", icon=":material/check_circle:")
                if st.button("Tüm talepleri sil", icon=":material/delete_forever:"):
                    confirm_clear()
        if not is_super:
            st.caption("Talepleri silmek süper yönetici yetkisi gerektirir.")

    with t_arastirma:
        st.markdown("Tezin İngilizce HumAID deneyleri (model başarımı, LLM ikinci görüş). Operasyon için gerekmez; "
                    "sunumda göstermek için açın.")
        if st.toggle("Menüde göster", value=bool(st.session_state.get("arastirma")), key="arastirma_toggle"):
            if not st.session_state.get("arastirma"):
                st.session_state.arastirma = True
                st.rerun()
        elif st.session_state.get("arastirma"):
            st.session_state.arastirma = False
            st.rerun()
