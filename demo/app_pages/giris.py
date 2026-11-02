"""Görevli girişi: AfetSinyal Koordinasyon Merkezi'nin açılış sayfası (vatandaş ekranı ayrı uygulamadadır)."""
import streamlit as st

from auth import check_login, load_users
from common import get_throttle


st.space("large")
with st.container(horizontal=True, horizontal_alignment="center"):
    with st.container(width=440):
        st.markdown("#### :red[:material/hub:] AfetSinyal")
        st.title("Koordinasyon Merkezi", anchor=False)
        st.caption("Afet ihbarlarını izleme, ekiplere yönlendirme ve gönderenle yazışma ekranı. Yalnızca yetkili "
                   "görevliler içindir.")

        users = load_users()
        if not users:
            st.info("Henüz görevli hesabı yok. Bilgisayarda şu komutla bir hesap oluşturun:\n\n"
                    "`D:\\HumAID\\.venv\\Scripts\\python.exe D:\\HumAID\\humaid_agent\\scripts\\set_admin_password.py`",
                    icon=":material/admin_panel_settings:")
            st.stop()

        with st.form("giris", border=True):
            user = st.text_input("Kullanıcı adı", autocomplete="username", icon=":material/person:")
            pw = st.text_input("Şifre", type="password", autocomplete="current-password", icon=":material/key:")
            sent = st.form_submit_button("Giriş yap", type="primary", icon=":material/login:", width="stretch")
        if sent:
            ok, msg = check_login(user, pw, users, get_throttle())
            if ok:
                st.session_state.admin = user.strip().lower()
                st.session_state.just_logged_in = True
                st.rerun()
            st.error(msg, icon=":material/error:")

        st.caption(":material/info: Yardım isteyen vatandaşlar **AfetSinyal** uygulamasını kullanır; talepleri bu "
                   "ekrana düşer. Hayati tehlikede **112** aranmalıdır.")
