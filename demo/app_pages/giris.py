"""Yönetici girişi."""
import streamlit as st

from auth import check_login, load_users
from common import get_throttle

st.set_page_config(layout="centered")
st.title("Yönetici girişi", icon=":material/lock:", anchor=False)
st.markdown("Koordinasyon merkezine yalnızca yetkili görevliler girebilir.")

users = load_users()
if not users:
    st.info("Henüz yönetici hesabı yok. Bilgisayarda şu komutla bir hesap oluşturun:\n\n"
            "`D:\\HumAID\\.venv\\Scripts\\python.exe D:\\HumAID\\humaid_agent\\scripts\\set_admin_password.py`",
            icon=":material/admin_panel_settings:")
    st.stop()

with st.form("giris", border=True):
    user = st.text_input("Kullanıcı adı", autocomplete="username")
    pw = st.text_input("Şifre", type="password", autocomplete="current-password")
    sent = st.form_submit_button("Giriş yap", type="primary", icon=":material/login:", width="stretch")
if sent:
    ok, msg = check_login(user, pw, users, get_throttle())
    if ok:
        st.session_state.admin = user.strip().lower()
        st.session_state.just_logged_in = True
        st.rerun()
    st.error(msg, icon=":material/error:")
