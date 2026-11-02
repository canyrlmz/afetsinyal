"""AfetSinyal Koordinasyon Merkezi (Streamlit, yalnızca görevliler). Çalıştırma:
    . D:\\HumAID\\humaid_agent\\scripts\\env_local.ps1
    streamlit run D:\\HumAID\\humaid_agent\\demo\\app.py
Vatandaş ekranı ayrıdır: AfetSinyal uygulaması (mobile/, telefonda ve webde) talebi API'ye gönderir; talep aynı
kayda düşer ve burada görünür. Bu site açılınca yalnızca görevli girişi görünür; menü girişten sonra gelir.
Talepler yalnızca bu bilgisayarda (SQLite) saklanır. Harita için yalnızca adresler / işaretlenen koordinatlar
OpenStreetMap Nominatim'e gönderilir; mesaj metni gönderilmez.
"""
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from auth import load_roles  # noqa: E402
from common import warm_up   # noqa: E402

warm_up()


def logout():
    for k in ("admin", "rol", "arastirma", "secili"):
        st.session_state.pop(k, None)
    st.rerun()


admin = st.session_state.get("admin")
if admin and admin not in load_roles():           # hesap kaldırıldıysa oturum hemen biter
    for k in ("admin", "rol", "arastirma", "secili"):
        st.session_state.pop(k, None)
    admin = None
# Düzen yalnızca burada belirlenir (sayfalar değiştirmez): görevli ekranları geniş, giriş sayfası dar. Sayfa içinde
# ikinci bir set_page_config, yarıda kesilen bir yeniden çalıştırmada ekranı dar düzende bırakabiliyordu.
st.set_page_config(page_title="AfetSinyal Koordinasyon Merkezi", page_icon=":material/hub:",
                   layout="wide" if admin else "centered", initial_sidebar_state="collapsed")
# Üst menüyle başlık arasındaki boşluk (varsayılan ~136 px) operasyon ekranında fazla
st.html("<style>.stMainBlockContainer{padding-top:5rem}</style>")
if admin:
    st.session_state.rol = load_roles()[admin]
    merkez = st.Page("app_pages/merkez.py", title="Koordinasyon merkezi", icon=":material/hub:", url_path="merkez",
                     default=True)
    pages = {
        "": [merkez,
             st.Page("app_pages/koordinasyon.py", title="Mesaj akışı taraması", icon=":material/travel_explore:",
                     url_path="toplu"),
             st.Page("app_pages/yonetim.py", title="Yönetim", icon=":material/settings:", url_path="yonetim")],
    }
    if st.session_state.get("arastirma"):       # tez sunumu için; Yönetim sayfasından açılır
        pages["Araştırma"] = [
            st.Page("app_pages/bulgular.py", title="Bulgular (İngilizce HumAID)", icon=":material/insights:"),
            st.Page("app_pages/mesaj.py", title="İngilizce model", icon=":material/manage_search:"),
        ]
    pages[f"Görevli: {admin}"] = [st.Page(logout, title="Çıkış yap", icon=":material/logout:", url_path="cikis")]
else:
    # Vatandaş ekranı burada yok (AfetSinyal uygulaması): giriş yapmayan yalnızca giriş sayfasını görür, menü yok
    pages = {"": [st.Page("app_pages/giris.py", title="Görevli girişi", icon=":material/lock:", url_path="giris",
                          default=True)]}

nav = st.navigation(pages, position="top" if admin else "hidden")
if admin and st.session_state.pop("just_logged_in", False):
    st.switch_page(merkez)
nav.run()
