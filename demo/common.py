"""Sayfaların ortak kaynakları: model, geocoder, örnek mesajlar, sonuç dosyaları."""
import json
import os
import threading

import streamlit as st

from geocode import Geocoder
from predictor import DEFAULT_MODEL_DIR, Predictor

RESULTS = os.path.join(os.path.dirname(DEFAULT_MODEL_DIR), "..", "results")

# Uydurma örnekler (HumAID verisinden alınmamıştır)
EXAMPLES = {
    "Acil ihtiyaç": "We urgently need drinking water and baby formula at the Oak Street shelter, please help #flood",
    "Mahsur kalanlar": "Two people are still trapped on a rooftop near Pine Avenue, please send a boat!",
    "Gönüllü yardımı": "Volunteers are handing out hot meals at the community center all day today #hurricane",
    "Altyapı hasarı": "The bridge on Route 9 collapsed after the earthquake, avoid the area",
    "Tahliye uyarısı": "Evacuation order issued for all coastal areas, move to higher ground now",
    "Taziye": "Praying for everyone affected by the storm tonight. Stay strong",
}

# Koordinasyon paneli için uydurma Türkçe akış (deprem senaryosu). Mesajlar uydurmadır; yer adları gerçektir
# (haritada gösterilebilsin diye). Tekrar eden mesaj (retweet) bilerek var.
FEED = [
    "Antakya Cumhuriyet Mahallesi 5. Sokak Yıldız Apartmanı enkaz altında 3 kişi var, ses geliyor, lütfen yardım edin",
    "Kahramanmaraş Onikişubat'ta çadır ve battaniye ihtiyacı var, çocuklar dışarıda donuyor",
    "İskenderun'da içme suyu bitti, bebek maması lazım #deprem",
    "Hatay Defne'de annem diyabet hastası, insülin bulamıyoruz",
    "@yardimekibi Antakya Cumhuriyet Mahallesi 5. Sokak Yıldız Apartmanı enkaz altında 3 kişi var, ses geliyor, "
    "lütfen yardım edin!!",
    "Adıyaman merkezde jeneratör ve powerbank lazım, telefonlar kapanıyor",
    "Malatya Battalgazi'de kardeşimden haber alamıyorum, enkazda olabilir",
    "Kırıkhan Fevzi Çakmak Mahallesi'nde yaşlı bir teyze iki gündür evden çıkamıyor, ilaçları bitti",
    "Gaziantep Nurdağı'nda dükkanlar yağmalanıyor, güvenlik yok",
    "Elbistan'da kar yağıyor, ısınma için soba ve odun lazım",
    "Osmaniye'den tır dolusu yardım yola çıktı, Malatya'ya gidiyor",
    "Samandağ sahil yolunda çatlaklar oluştu, araçlar dikkatli olsun",
    "Pazarcık'ta konteyner kentte sıcak yemek dağıtılıyor, ihtiyacı olan gelebilir",
    "Geçmiş olsun Türkiye, dualarımız sizinle",
]


@st.cache_resource(show_spinner=False)
def get_predictor():
    return Predictor(DEFAULT_MODEL_DIR)


_tr_lock = threading.Lock()
_tr_model = None


def get_tr_predictor():
    """Türkçe model (süreç başına bir kez yüklenir; ilk yükleme ~20-30 sn)."""
    global _tr_model
    with _tr_lock:
        if _tr_model is None:
            from tr import TurkishPredictor
            _tr_model = TurkishPredictor()
    return _tr_model


def tr_ready() -> bool:
    return _tr_model is not None


@st.cache_resource(show_spinner=False)
def warm_up():
    """Sunucu açılınca Türkçe modeli arka planda yükler; ilk kullanıcı beklemesin."""
    threading.Thread(target=get_tr_predictor, daemon=True).start()
    return True


@st.cache_resource(show_spinner=False)
def get_geocoder():
    return Geocoder()


@st.cache_resource(show_spinner=False)
def get_throttle():
    from auth import Throttle
    return Throttle()


@st.cache_resource(show_spinner=False)
def get_store():
    from store import Store
    return Store()


@st.cache_resource(show_spinner=False)
def alarm_wav() -> bytes:
    """Koordinasyon merkezindeki sesli uyarı (yeni SOS / kritik ihbar): 3 × iki tonlu bip, ~1,2 sn, WAV."""
    import io
    import math
    import struct
    import wave
    rate, out = 22050, []
    for _ in range(3):
        for freq in (880.0, 660.0):
            n = int(rate * 0.16)
            out += [0.6 * min(1.0, i / 200, (n - i) / 200) * math.sin(2 * math.pi * freq * i / rate) for i in range(n)]
        out += [0.0] * int(rate * 0.08)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(v * 32767)) for v in out))
    return buf.getvalue()


def time_ago(ts: float, now: float) -> str:
    s = max(0, int(now - ts))
    if s < 60:
        return "az önce"
    if s < 3600:
        return f"{s // 60} dk önce"
    if s < 86400:
        return f"{s // 3600} sa önce"
    return f"{s // 86400} gün önce"


def load_json(*parts):
    p = os.path.join(*parts)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return None
