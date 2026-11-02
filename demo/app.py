"""HumAID afet yardım demosu (Streamlit, çok sayfalı). Çalıştırma:
    . D:\\HumAID\\humaid_agent\\scripts\\env_local.ps1
    streamlit run D:\\HumAID\\humaid_agent\\demo\\app.py
Vatandaş "Yardım iste" ekranından mesaj gönderir; mesaj yerelde sınıflandırılır, konumu bulunur ve talep
"Koordinasyon merkezi" ekranına düşer. Koordinasyon merkezi ve araştırma sayfaları yalnızca yönetici girişinden
sonra menüde görünür. Talepler yalnızca bu bilgisayarda (SQLite) saklanır. Harita için yalnızca adresler / işaretlenen
koordinatlar OpenStreetMap Nominatim'e gönderilir; mesaj metni gönderilmez.
"""
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import warm_up   # noqa: E402

warm_up()
st.set_page_config(page_title="Afet Yardım", page_icon=":material/sos:", layout="centered",
                   initial_sidebar_state="collapsed")


def logout():
    st.session_state.pop("admin", None)
    st.rerun()


yardim = st.Page("app_pages/yardim.py", title="Yardım iste", icon=":material/sos:", default=True)
admin = st.session_state.get("admin")
if admin:
    merkez = st.Page("app_pages/merkez.py", title="Koordinasyon merkezi", icon=":material/hub:", url_path="merkez")
    pages = {
        "": [yardim, merkez],
        "Araştırma": [
            st.Page("app_pages/koordinasyon.py", title="Toplu mesaj analizi", icon=":material/map:",
                    url_path="toplu"),
            st.Page("app_pages/bulgular.py", title="Bulgular (İngilizce HumAID)", icon=":material/insights:"),
            st.Page("app_pages/mesaj.py", title="İngilizce model", icon=":material/manage_search:"),
        ],
        f"Hesap: {admin}": [st.Page(logout, title="Çıkış yap", icon=":material/logout:", url_path="cikis")],
    }
else:
    pages = {"": [yardim, st.Page("app_pages/giris.py", title="Yönetici girişi", icon=":material/lock:",
                                  url_path="giris")]}

nav = st.navigation(pages, position="top")
if admin and st.session_state.pop("just_logged_in", False):
    st.switch_page(merkez)
nav.run()
