"""Tek bir yardım mesajını uçtan uca işler: ihtiyaç (Türkçe model) → adres → koordinat → birim → kayıt."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, replace

from geocode import GeocodeError
from hazards import advice as hazard_advice
from hazards import detect as detect_hazards
from report import normalize
from routing import Route, route, summary
from tr import NEED_TR, PRIORITY, Address, extract_address, needs_from_prediction, to_prediction, tr_lower


@dataclass
class Analysis:
    text: str
    needs: list
    urgent: bool
    probability: float                   # en olası ihtiyacın olasılığı
    address: Address
    route: Route
    lat: float | None = None
    lon: float | None = None
    level: str = ""                      # sokak | mahalle | semt | ilçe | il | harita | gps | "" (bulunamadı)
    geocode_error: str = ""
    pinned: str = ""                     # kullanıcının haritada işaretlediği / GPS noktasının adresi
    notes: list = field(default_factory=list)   # kullanıcıya gösterilecek açıklamalar
    text_lat: float | None = None        # yalnızca metinden bulunan nokta (GPS/harita sonrası değişmez)
    text_lon: float | None = None
    sender_far: bool = False             # gönderenin cihaz konumu mesajdaki yerden uzak (başkası adına olabilir)
    hazards: list = field(default_factory=list)   # katalogdan tespit edilen acil durumlar (hazards.Hazard)

    @property
    def advice(self) -> list:
        """Kişiye, tespit edilen duruma özel kısa güvenlik önerileri."""
        return hazard_advice(self.hazards)

    @property
    def place(self) -> str:
        if self.pinned:
            return self.pinned
        label = self.address.label if self.address else ""
        return f"{self.address.semt}, {label}" if self.level == "semt" and label else label

    @property
    def exact(self) -> bool:
        """Konum ekiplerin bulabileceği kadar ayrıntılı mı (sokak/mahalle/semt ya da kullanıcı işaretledi)."""
        return self.level in ("sokak", "mahalle", "semt", "harita", "gps")

    @property
    def summary(self) -> str:
        return summary(self.needs, self.place)


def _key(s: str) -> str:
    return re.sub(r"[\W_]+", "", tr_lower(s))


def _same_name(a: str, b: str) -> bool:
    return _key(a) == _key(b)


_PLACE_WORDS = ("mahallesi", "mahalle", "mah", "köyü", "köy", "beldesi", "semti", "")


def _same_place(found: str, wanted: str) -> bool:
    """Nominatim sonucunun adı aranan mahalle/semtle aynı mı ("Sümerler Mahallesi" ~ "Sümerler"; "Kasaba" ≠ "Kaş")."""
    f, w = _key(found), _key(wanted)
    return any(f == w + _key(s) for s in _PLACE_WORDS)


def locate(address: Address, geocoder):
    """(lat, lon, düzey, hata). En ayrıntılı bulunan düzey kullanılır; her düzeyde yalnızca uygun türdeki sonuç
    kabul edilir (Address.queries). Sokak düzeyinde Nominatim benzer adlı başka bir sokak döndürebildiği için
    (ör. "5. Sokak" → "5.İpek Sokak") ad birebir tutmuyorsa sonuç kullanılmaz."""
    if not address or geocoder is None:
        return None, None, "", ""
    try:
        for q, level, kinds, feature in address.queries():
            p = geocoder.search(q, kinds=kinds, feature=feature)
            first = p.display_name.split(",")[0] if p else ""
            if p and level == "sokak" and not _same_name(first, q.split(",")[0]):
                continue
            # Mahalle/semt: benzer adlı başka yer kabul edilmez ("Kaş, Antalya" semt araması → "Kasaba" köyü)
            want = {"mahalle": address.mahalle, "semt": address.semt}.get(level)
            if p and want and not _same_place(first, want):
                continue
            # Başka ilin ilçesi ("kastamonu ılgaz" → Ilgaz/Çankırı): yalnızca mesajdaki ilin merkezine yakınsa
            if p and level == "komsu":
                center = geocoder.search(address.il, feature="city")
                if not center or km(center.lat, center.lon, p.lat, p.lon) > KOMSU_KM:
                    continue
            if p:
                return p.lat, p.lon, level, ""
    except GeocodeError as e:
        return None, None, "", str(e)
    return None, None, "", ""


KOMSU_KM = 150


def km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """İki nokta arası büyük daire uzaklığı (km)."""
    from math import asin, cos, radians, sin, sqrt
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    h = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


HAZARD_MODEL_FLOOR = 0.6


def combine_needs(model_needs: list, found: list) -> list:
    """Katalogdan bulunan acil durumlar önce, model ihtiyaçları sonra; aynı ihtiyaç bir kez. Model "yağma" derken
    katalog şiddet/güvenlik bulduysa ikisi aynı ekibe gider, model etiketi düşer."""
    out = [h.need for h in found]
    for n in model_needs:
        if n in out or (n == "Güvenlik (yağma)" and "Şiddet / güvenlik" in out):
            continue
        out.append(n)
    return out


def analyze(text: str, probs: dict, geocoder=None, address: Address | None = None) -> Analysis:
    """probs: Türkçe modelin bu mesaj için olasılıkları. address verilirse (kullanıcı düzeltmesi) o kullanılır.
    Model yalnızca deprem dönemi ihtiyaçlarını bilir; yangın, sel, heyelan, gaz kaçağı … hazards kataloğundan
    eklenir (bulunursa talep acildir)."""
    p = to_prediction(probs)
    found = detect_hazards(text)
    if found:
        # Durum katalogdan kesin tanındı; model deprem dışı mesajlarda gürültülü ek tahminler üretebiliyor (orman
        # yangını → "yağma"), bu yüzden modelin ek ihtiyaçları yalnızca güçlüyse (≥ %60) tutulur.
        model_needs = [NEED_TR[k] for k in PRIORITY if p.scores.get(k, 0.0) >= HAZARD_MODEL_FLOOR]
    else:
        model_needs = needs_from_prediction(p)
    needs = combine_needs(model_needs, found)
    urgent = p.is_urgent or bool(found)
    addr = address if address is not None else extract_address(text)
    a = Analysis(text=text, needs=needs, urgent=urgent, hazards=found,
                 probability=max(probs.get(k, 0.0) for k in PRIORITY), address=addr, route=route(needs, urgent))
    a.lat, a.lon, a.level, a.geocode_error = locate(addr, geocoder)
    if a.level == "komsu":                       # ilçeyi kendi iliyle kullan, kullanıcıya açıkla
        a.notes.append(f"{addr.komsu_ilce} ilçesi {addr.komsu_il} iline bağlıdır (mesajda {addr.il} yazıyor).")
        a.address = replace(addr, il=addr.komsu_il, ilce=addr.komsu_ilce, semt="", komsu_ilce="", komsu_il="")
        a.level = "ilçe"
    a.text_lat, a.text_lon = a.lat, a.lon        # metinden bulunan nokta (GPS ile karşılaştırmak için saklanır)
    return a


def apply_pin(a: Analysis, lat: float, lon: float, source: str, geocoder=None) -> Analysis:
    """Kullanıcının haritada işaretlediği (source="harita") ya da GPS (source="gps") noktasını uygular. Adres ters
    aramayla bulunur; bulunamazsa koordinat yazılır. Metinden il/ilçe çıkmadıysa ters aramadakiler kullanılır."""
    a.lat, a.lon, a.level = float(lat), float(lon), source
    a.pinned = f"{a.lat:.5f}, {a.lon:.5f}"
    if geocoder is not None:
        try:
            p = geocoder.reverse(a.lat, a.lon)
        except GeocodeError as e:
            a.geocode_error = str(e)
            p = None
        if p:
            a.pinned = p.short
            if not a.address.il:
                ad = p.address
                a.address = Address(il=ad.get("province") or ad.get("state") or "",
                                    ilce=ad.get("town") or ad.get("county") or ad.get("city_district") or "")
    return a


# Şüphe işaretleri: talep ASLA otomatik reddedilmez/silinmez (afette yanlış red hayata mal olabilir); yalnızca
# koordinatörün kartında uyarı olarak görünür, karar insanındır.
SUSPICION_TR = {
    "konum_uyusmazligi": "GPS/işaretlenen yer, mesajda yazan yerden çok uzak",
    "baglanti": "mesajda bağlantı (link) var",
    "anlamsiz_metin": "mesaj anlamsız / çok kısa görünüyor",
    "yardim_talebi_degil": "model mesajı yardım talebi olarak görmüyor",
    "gonderen_uzakta": "gönderen başka bir yerde (başkası adına olabilir; doğrulayın)",
}
MISMATCH_KM = {"il": 150, "ilçe": 60}            # metin yalnızca il/ilçe düzeyindeyse daha geniş tolerans


def suspicion(a: Analysis) -> list:
    flags = []
    if a.level in ("gps", "harita") and a.text_lat is not None:
        text_level = "il" if not a.address.ilce else "ilçe"
        if km(a.text_lat, a.text_lon, a.lat, a.lon) > MISMATCH_KM.get(text_level, 60):
            flags.append("konum_uyusmazligi")
    if re.search(r"https?://|www\.|\.com\b|bit\.ly", a.text, re.I):
        flags.append("baglanti")
    letters = re.findall(r"[^\W\d_]", a.text)
    words = re.findall(r"[^\W\d_]{2,}", a.text)
    if len(words) < 3 or len(letters) < 0.6 * len(a.text.replace(" ", "")) or re.search(r"(.)\1{5,}", a.text):
        flags.append("anlamsiz_metin")
    if not a.urgent and not a.needs and a.probability < 0.15:
        flags.append("yardim_talebi_degil")
    if a.sender_far:
        flags.append("gonderen_uzakta")
    return flags


_SMS_GPS = re.compile(r"(?:Konum|Gönderenin konumu)[^:\n]*:\s*(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)", re.I)
_SMS_SKIP = re.compile(r"^\s*(?:\S+\s+YARDIM TALEB[İI]|(?:Konum|Gönderenin konumu)[^:\n]*:|Harita:|Saat:)", re.I)


def parse_sms(body: str) -> tuple:
    """Uygulamanın hazırladığı (ya da elle yazılmış) SMS → (mesaj, (lat, lon) | None).
    Başlık, konum, harita ve saat satırları mesajdan çıkarılır; elle yazılmış SMS olduğu gibi mesaj olur."""
    m = _SMS_GPS.search(body)
    gps = (float(m.group(1)), float(m.group(2))) if m else None
    text = " ".join(line.strip() for line in body.splitlines() if line.strip() and not _SMS_SKIP.match(line))
    return " ".join(text.split()), gps


def sms_reply(kod: str, birim: str, yeni: bool) -> str:
    """Gönderene SMS sağlayıcısı üzerinden geri gönderilecek kısa yanıt (tek SMS'e sığar)."""
    head = "Talebiniz alindi" if yeni else "Bu talep daha once bildirildi"
    return f"AfetSinyal: {head}. Kod: {kod}. Birim: {birim}. Hayati tehlikede 112'yi arayin."


# Cihaz GPS'i mesajdaki yerden en fazla bu kadar uzaksa aynı yer sayılır ve daha kesin olan GPS kullanılır
NEAR_KM = {"il": 80, "ilçe": 30}


def apply_device_location(a: Analysis, lat: float, lon: float, geocoder=None) -> Analysis:
    """Cihazın kendi GPS konumu (kullanıcı ayrıca onaylamadı): mesajdaki yeri EZMEZ.
    - Mesajda yer yoksa → GPS kullanılır.
    - Mesajdaki yer GPS'e yakınsa → daha kesin olan GPS kullanılır.
    - Uzaksa → mesajdaki yer kalır (kişi başkası için yazıyor olabilir); not düşülür, koordinatöre işaret gider."""
    if a.text_lat is None:
        return apply_pin(a, lat, lon, "gps", geocoder)
    limit = NEAR_KM.get(a.level, 15)
    if km(a.text_lat, a.text_lon, lat, lon) <= limit:
        return apply_pin(a, lat, lon, "gps", geocoder)
    a.sender_far = True
    a.notes.append("Mesajınızdaki yer kullanıldı; şu an bulunduğunuz yer farklı görünüyor (başkası için "
                   "yazıyorsanız sorun yok).")
    return a


# Durum değişince gönderene giden otomatik bilgi (uygulamada "Taleplerim"de, webde takip koduyla görünür).
# "Yeni"ye geri alma bildirilmez. SMS ile gelenlere uygulamadan yazılamaz (numara saklanmaz).
AUTO_NOTICE_BY = "otomatik"
LANGUAGES = {"tr": "Türkçe", "en": "İngilizce", "ar": "Arapça"}       # uygulama dilleri (gönderenin seçtiği)
STATUS_NOTICES = {
    "tr": {
        "Yönlendirildi": "Talebiniz {birim} ekibine iletildi. Bulunduğunuz yer güvenliyse orada kalın; durum "
                         "değişince size buradan haber vereceğiz.",
        "Ekip yolda": "Ekip yola çıktı. Telefonunuzu açık tutun; mümkünse ses verin veya görünür bir yerde bekleyin.",
        "Çözüldü": "Talebiniz çözüldü olarak kapatıldı. Hâlâ yardıma ihtiyacınız varsa buradan yazın; hayati "
                   "tehlikede 112'yi arayın.",
    },
    "en": {
        "Yönlendirildi": "Your request has been forwarded to the {birim} team. If where you are is safe, stay there; "
                         "we will update you here when the status changes.",
        "Ekip yolda": "A team is on the way. Keep your phone on; if possible, make noise or wait somewhere visible.",
        "Çözüldü": "Your request has been closed as resolved. If you still need help, write here; in a "
                   "life-threatening emergency call 112.",
    },
    "ar": {
        "Yönlendirildi": "تم تحويل طلبك إلى فريق {birim}. إذا كان مكانك آمنًا فابقَ فيه؛ سنخبرك هنا عند تغيّر "
                         "الحالة.",
        "Ekip yolda": "الفريق في الطريق إليك. أبقِ هاتفك مفتوحًا، وإن أمكن أصدر صوتًا أو انتظر في مكان ظاهر.",
        "Çözüldü": "تم إغلاق طلبك على أنه تم حلّه. إذا كنت ما زلت بحاجة إلى مساعدة فاكتب هنا؛ وفي حالات الخطر "
                   "على الحياة اتصل بـ 112.",
    },
}
STATUS_NOTICE = STATUS_NOTICES["tr"]


def change_status(store, talep_id: int, durum: str, by: str = "", incident: bool = False) -> list:
    """Durumu değiştirir ve durumu gerçekten değişen her ihbarın gönderenine otomatik bilgi yazar. Değişen id'ler."""
    changed = store.set_status(talep_id, durum, by=by, incident=incident)
    if durum in STATUS_NOTICE:
        for i in changed:
            t = store.get(i)
            if t is not None and t.kaynak != "sms":           # gönderenin dilinde
                text = STATUS_NOTICES.get(t.dil, STATUS_NOTICE)[durum]
                store.send_message(i, "merkez", text.format(birim=t.birim), yazan=AUTO_NOTICE_BY)
    return changed


SOS_TEXT = "SOS: Acil yardım gerekiyor (uygulamadaki SOS düğmesiyle gönderildi)."


def make_sos(a: Analysis) -> Analysis:
    """SOS düğmesi: kişi büyük olasılıkla yazamıyor (enkaz, yaralı). Mesajdan bağımsız olarak arama kurtarma
    ihtiyacı ve Kritik öncelik verilir; mesajda başka ihtiyaç varsa korunur."""
    a.needs = ["Kurtarma"] + [n for n in a.needs if n != "Kurtarma"]
    a.urgent = True
    a.route = route(a.needs, True)
    return a


VOICE_TEXT = "Sesli mesaj gönderildi (yazılı açıklama yok); lütfen dinleyin."
TEXT_ONLY_FLAGS = {"yardim_talebi_degil", "anlamsiz_metin"}       # yalnızca yazıya bakan şüphe işaretleri


def make_voice(a: Analysis) -> Analysis:
    """Sesli mesaj: model sesi anlayamaz. Yazıdan ihtiyaç çıkmadıysa bir görevli dinlesin diye koordinasyon
    merkezine, bekletilmesin diye Yüksek öncelikle düşer."""
    if a.route.priority == "İncelenecek":
        a.route = Route("Yüksek", a.route.unit, a.route.phone, a.route.other_units)
    return a


def submit(store, a: Analysis, kaynak: str = "vatandaş", zaman=None, cihaz: str = "", sos: bool = False,
           telefon: str = "", dil: str = "tr", ses: bool = False):
    """(Talep, yeni_mi). SOS'ta aynı mesaj farklı kişilerden gelir; birleştirme cihaz + yaklaşık konumla yapılır
    (aynı telefonun aynı yerden tekrar basması tek talep sayılır). Sesli mesajlar hiç birleştirilmez (her kayıt
    farklıdır)."""
    norm = normalize(a.text)
    flags = suspicion(a)
    if ses:
        norm = f"ses|{cihaz or 'web'}|{time.time()}"
        # İçerik seste: sabit yer tutucu yazıya bakan işaretler ("yardım talebi değil", "anlamsız") yanıltıcı olur
        flags = [f for f in flags if f not in TEXT_ONLY_FLAGS]
    elif sos:
        where = f"{a.lat:.3f},{a.lon:.3f}" if a.lat is not None else "konumsuz"
        norm = f"sos|{cihaz or 'web'}|{where}"
    return store.add(mesaj=a.text, norm=norm, ihtiyaclar=a.needs, oncelik=a.route.priority,
                     olasilik=a.probability, birim=a.route.unit, diger_birimler=a.route.other_units,
                     adres=a.place, il=a.address.il, ilce=a.address.ilce, lat=a.lat, lon=a.lon,
                     konum_duzeyi=a.level, kaynak=kaynak, zaman=zaman, cihaz=cihaz, supheli=flags, sos=sos,
                     telefon=telefon, dil=dil if dil in LANGUAGES else "tr")
