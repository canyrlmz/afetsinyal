"""demo/routing.py, store.py, service.py — yönlendirme, kayıt, tekrar birleştirme, uçtan uca akış (model/ağ yok)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

from geocode import GeocodeError, Place  # noqa: E402
from routing import route, summary  # noqa: E402
from service import (STATUS_NOTICE, analyze, apply_device_location, apply_pin, change_status,  # noqa: E402
                     parse_sms, sms_reply, submit, suspicion)
from store import Store  # noqa: E402
from tr import Address  # noqa: E402

LABELS = ["Alakasiz", "Barinma", "Elektronik", "Giysi", "Kurtarma", "Lojistik", "Saglik", "Su", "Yagma", "Yemek"]


def probs(**kw):
    return {k: kw.get(k, 0.01) for k in LABELS}


class FakeGeo:
    def __init__(self, known=None, fail=False):
        self.known, self.fail, self.calls = known or {}, fail, []

    def search(self, q, **kw):
        self.calls.append(q)
        if self.fail:
            raise GeocodeError("offline")
        hit = self.known.get(q)
        return Place(name=q, lat=hit[0], lon=hit[1], display_name=q) if hit else None


def test_route_priorities():
    r = route(["Su", "Kurtarma", "Gıda"], urgent=True)
    assert (r.priority, r.unit, r.phone) == ("Kritik", "AFAD Arama Kurtarma", "112")
    assert r.other_units == ["Kızılay"]                                   # su + gıda → tek Kızılay
    assert route(["Güvenlik (yağma)"], True).unit == "Emniyet / Jandarma"
    assert route(["Barınma", "Giysi"], True).other_units == ["Kızılay"]
    r = route(["Kurtarma"], urgent=False)                                  # model emin değil
    assert (r.priority, r.unit) == ("İncelenecek", "Koordinasyon merkezi")
    assert route([], True).priority == "İncelenecek"


def test_summary_sentence():
    assert summary(["Kurtarma"], "Antakya / Hatay") == \
        "Antakya / Hatay konumunda enkaz / mahsur kalma (arama kurtarma) ihtiyacı olan biri var."
    assert "Konumu belirsiz" in summary([], "")


def test_analyze_uses_most_detailed_found_level():
    geo = FakeGeo({"Antakya, Hatay": (36.2, 36.16)})                       # mahalle OSM'de yok → ilçe
    a = analyze("Antakya Cumhuriyet Mahallesi enkaz altında ses var", probs(Kurtarma=0.97), geo)
    assert a.urgent and a.needs == ["Kurtarma"] and a.route.unit == "AFAD Arama Kurtarma"
    assert (a.lat, a.lon, a.level) == (36.2, 36.16, "ilçe")
    assert geo.calls == ["Cumhuriyet Mahallesi, Antakya, Hatay", "Cumhuriyet, Antakya, Hatay", "Antakya, Hatay"]
    assert a.place == "Cumhuriyet Mah., Antakya / Hatay" and "Antakya / Hatay" in a.summary


def test_analyze_without_location_and_offline():
    a = analyze("enkaz altındayız yardım edin", probs(Kurtarma=0.9), FakeGeo())
    assert not a.address and a.lat is None and a.level == "" and a.place == ""
    b = analyze("Defne'de insülin lazım", probs(Saglik=0.9), FakeGeo(fail=True))
    assert b.geocode_error == "offline" and b.lat is None and b.address.ilce == "Defne"


def test_user_corrected_address():
    geo = FakeGeo({"Kırıkhan, Hatay": (36.5, 36.36)})
    a = analyze("annemin ilaçları bitti", probs(Saglik=0.9), geo, address=Address(il="Hatay", ilce="Kırıkhan"))
    assert a.level == "ilçe" and a.place == "Kırıkhan / Hatay"


def test_semt_found_and_exact():
    class Geo(FakeGeo):
        def search(self, q, kinds=None, feature=""):
            self.calls.append((q, feature))
            if q == "Ulus, Ankara" and kinds and "quarter" in kinds:
                return Place(name=q, lat=39.94, lon=32.85, display_name="Ulus, Altındağ, Ankara", kind="quarter")
            return None
    a = analyze("ankara ulus kardan dolayı yollar kapalı", probs(Lojistik=0.8), Geo())
    assert (a.level, a.exact, a.place) == ("semt", True, "Ulus, Ankara")


def test_similar_named_place_is_rejected():
    class Geo(FakeGeo):
        def search(self, q, kinds=None, feature=""):
            self.calls.append(q)
            if q == "Kaşbaşı, Antalya":                                           # benzer adlı başka köy
                return Place(name=q, lat=36.3, lon=29.6, display_name="Kasaba, Kaş, Antalya", kind="village")
            if q == "Antalya" and feature == "city":
                return Place(name=q, lat=36.88, lon=30.7, display_name="Antalya")
            return None
    a = analyze("Antalya Kaşbaşı yolu kapandı", probs(Lojistik=0.8), Geo())
    assert a.address.semt == "Kaşbaşı" and (a.level, a.lat) == ("il", 36.88)     # Kasaba ≠ Kaşbaşı → il merkezi


def test_neighbour_province_ilce():
    class Geo(FakeGeo):
        def __init__(self, ilgaz_at):
            super().__init__()
            self.ilgaz_at = ilgaz_at

        def search(self, q, kinds=None, feature=""):
            self.calls.append(q)
            if q == "Kastamonu" and feature == "city":
                return Place(name=q, lat=41.38, lon=33.78, display_name="Kastamonu")
            if q == "Ilgaz, Çankırı":
                return Place(name=q, lat=self.ilgaz_at[0], lon=self.ilgaz_at[1], display_name="Ilgaz, Çankırı")
            return None
    a = analyze("kastamonu ılgazda acil. Çadır ve battaniye ihtiyacı var.", probs(Barinma=0.9), Geo((40.92, 33.63)))
    assert (a.level, a.place, a.lat) == ("ilçe", "Ilgaz / Çankırı", 40.92)        # ~53 km: kabul
    assert a.notes == ["Ilgaz ilçesi Çankırı iline bağlıdır (mesajda Kastamonu yazıyor)."]
    far = analyze("kastamonu ılgazda acil. Çadır lazım", probs(Barinma=0.9), Geo((37.0, 30.0)))
    assert (far.level, far.place) == ("il", "Kastamonu") and far.notes == []     # uzaksa il merkezi


def test_suspicion_flags():
    geo = FakeGeo({"Antakya, Hatay": (36.2, 36.16)})
    a = analyze("Antakya'da enkaz altında 3 kişi var, ses geliyor", probs(Kurtarma=0.97), geo)
    assert suspicion(a) == []
    apply_pin(a, 41.01, 28.97, "gps")                                            # İstanbul'dan "Antakya" talebi
    assert suspicion(a) == ["konum_uyusmazligi"]
    b = analyze("Antakya'da yardım lazım bit.ly/xyz tıklayın", probs(Alakasiz=0.99), geo)
    assert "baglanti" in suspicion(b) and "yardim_talebi_degil" in suspicion(b)
    c = analyze("aaaaaaaaaa Antakya", probs(Alakasiz=0.99), geo)
    assert "anlamsiz_metin" in suspicion(c)


def test_store_keeps_device_and_flags(tmp_path):
    s = Store(str(tmp_path / "t.sqlite"))
    a = analyze("Antakya'da enkaz altında 3 kişi var", probs(Kurtarma=0.97), FakeGeo({"Antakya, Hatay": (36.2, 36.16)}))
    apply_pin(a, 41.01, 28.97, "gps")
    t, _ = submit(s, a, cihaz="abcdef0123456789")
    assert (t.cihaz, t.supheli) == ("abcdef0123456789", ["konum_uyusmazligi"])


def test_old_database_is_migrated(tmp_path):
    import sqlite3
    p = str(tmp_path / "eski.sqlite")
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE talepler (id INTEGER PRIMARY KEY AUTOINCREMENT, kod TEXT UNIQUE NOT NULL, zaman REAL, "
              "guncelleme REAL, mesaj TEXT, norm TEXT, ihtiyaclar TEXT, oncelik TEXT, olasilik REAL, birim TEXT, "
              "diger_birimler TEXT, adres TEXT, il TEXT, ilce TEXT, lat REAL, lon REAL, konum_duzeyi TEXT, "
              "durum TEXT, bildirim INTEGER DEFAULT 1, kaynak TEXT)")
    c.execute("INSERT INTO talepler (kod, zaman, guncelleme, mesaj, norm, ihtiyaclar, oncelik, olasilik, birim, "
              "diger_birimler, adres, il, ilce, lat, lon, konum_duzeyi, durum, kaynak) VALUES "
              "('TR-1234', 1, 1, 'm', 'm', '[]', 'Kritik', 0.9, 'b', '[]', 'a', 'Hatay', '', NULL, NULL, '', 'Yeni', 'örnek')")
    c.commit(); c.close()
    old = Store(p).by_code("TR-1234")                                           # eski kayıt kaybolmaz
    assert (old.cihaz, old.supheli, old.oncelik) == ("", [], "Kritik")


def test_device_gps_does_not_override_written_place():
    class Geo(FakeGeo):
        def reverse(self, lat, lon):
            return Place(name="", lat=lat, lon=lon, display_name="…", address={"town": "Merkez", "province": "Karabük"})
    geo = Geo({"Çankaya, Ankara": (39.92, 32.85)})
    # Telefondaki ekran: "ankara çankayada su lazım" yazıldı, gönderen Karabük'te (GPS) → mesajdaki yer kalır
    a = apply_device_location(analyze("ankara çankayada su lazım", probs(Su=0.9), geo), 41.198, 32.618, geo)
    assert (a.level, a.lat, a.place) == ("ilçe", 39.92, "Çankaya / Ankara") and a.sender_far
    assert "gonderen_uzakta" in suspicion(a) and a.notes
    # Aynı ilçede (≤30 km) → daha kesin olan GPS
    b = apply_device_location(analyze("ankara çankayada su lazım", probs(Su=0.9), geo), 39.90, 32.86, geo)
    assert b.level == "gps" and not b.sender_far
    # Mesajda yer yok → GPS
    c = apply_device_location(analyze("su lazım çocuklar susuz kaldı", probs(Su=0.9), geo), 41.198, 32.618, geo)
    assert c.level == "gps" and c.place == "Merkez / Karabük"


def test_parse_sms():
    body = ("AfetSinyal YARDIM TALEBİ\nankara çankayada su lazım\nGönderenin konumu (GPS): 41.19771, 32.61754\n"
                      "Harita: https://www.openstreetmap.org/?mlat=41.19771&mlon=32.61754\nSaat: 2.11.2026 09:55:33")
    assert parse_sms(body) == ("ankara çankayada su lazım", (41.19771, 32.61754))
    assert parse_sms("Hatay Defne enkaz altinda 2 kisi var") == ("Hatay Defne enkaz altinda 2 kisi var", None)
    assert parse_sms("Konum (GPS): 36.2, 36.16\nAntakya su lazim") == ("Antakya su lazim", (36.2, 36.16))
    assert "TR-ABC123" in sms_reply("TR-ABC123", "Kızılay", True)
    assert len(sms_reply("TR-ABC123", "AFAD Arama Kurtarma", True)) <= 160                 # tek SMS


def test_fire_goes_to_fire_department():
    # Telefondaki ekran: model "yangın"ı bilmiyor, Elektrik dedi → AFAD Lojistik'e gidiyordu
    a = analyze("istanbul kadıköy modada acil yangın alarmı", probs(Elektronik=0.6), FakeGeo())
    assert a.needs[0] == "Yangın" and (a.route.unit, a.route.priority) == ("İtfaiye", "Kritik") and a.urgent
    assert "AFAD Lojistik" in a.route.other_units                                  # model ihtiyacı ek olarak kalır
    b = analyze("Antakya'da binadan duman çıkıyor", probs(Alakasiz=0.9), FakeGeo())
    assert b.route.unit == "İtfaiye"                                                # model emin olmasa da
    assert analyze("Antakya'da su lazım", probs(Su=0.9), FakeGeo()).route.unit == "Kızılay"


def test_weak_model_noise_dropped_when_hazard_found():
    # Gerçek modelde görüldü: orman yangınına zayıf "yağma", gaz kaçağına zayıf "Kurtarma" ekleniyordu
    a = analyze("Muğla Marmaris'te orman yangını köye yaklaşıyor", probs(Yagma=0.4, Alakasiz=0.5), FakeGeo())
    assert a.needs == ["Orman yangını"] and a.route.other_units == []
    b = analyze("Antakya'da yangın çıktı, elektrik kesildi", probs(Elektronik=0.85), FakeGeo())
    assert b.needs == ["Yangın", "Elektrik / iletişim"]                            # güçlü model tahmini kalır


def test_il_uses_city_center_first():
    class Geo(FakeGeo):
        def search(self, q, kinds=None, feature=""):
            self.calls.append((q, feature))
            return Place(name=q, lat=41.19, lon=32.62, display_name="Karabük Merkez") if feature == "city" else None
    g = Geo()
    a = analyze("Karabük mahallesi su lazım kardan yollar kapalı", probs(Su=0.9), g)
    assert (a.level, a.lat) == ("il", 41.19) and g.calls == [("Karabük", "city")]


def test_wrong_street_is_rejected():
    class Geo(FakeGeo):
        def search(self, q, **kw):
            self.calls.append(q)
            if q.startswith("5. Sokak"):                                       # Nominatim benzer adlı başka sokak
                return Place(name=q, lat=1.0, lon=1.0, display_name="5.İpek Sokak, Cumhuriyet Mahallesi, Antakya")
            if q.startswith("Cumhuriyet Mahallesi"):
                return Place(name=q, lat=36.2, lon=36.15, display_name="Cumhuriyet Mahallesi, Antakya")
            return None
    a = analyze("Antakya Cumhuriyet Mahallesi 5. Sokak enkaz", probs(Kurtarma=0.9), Geo())
    assert (a.lat, a.level) == (36.2, "mahalle")


def test_pin_overrides_text_address():
    class Geo(FakeGeo):
        def reverse(self, lat, lon):
            return Place(name="", lat=lat, lon=lon, display_name="…",
                         address={"suburb": "Barış Mahallesi", "road": "Bağlar Sokak", "town": "Safranbolu",
                                  "province": "Karabük"})
    a = analyze("sel baskını yemek lazım", probs(Yemek=0.9), Geo())
    assert a.place == "" and a.lat is None and not a.exact
    apply_pin(a, 41.2466, 32.6856, "harita", Geo())
    assert a.place == "Barış Mah., Bağlar Sokak, Safranbolu / Karabük" and a.exact and a.level == "harita"
    assert (a.address.il, a.address.ilce) == ("Karabük", "Safranbolu")          # metinde yoktu → ters aramadan
    b = apply_pin(analyze("x y z w q", probs(), None), 40.0, 30.0, "gps", None)  # ağ yoksa koordinat yazılır
    assert b.place == "40.00000, 30.00000" and b.level == "gps"


def test_store_submit_dedupe_status(tmp_path):
    s = Store(str(tmp_path / "t.sqlite"))
    geo = FakeGeo({"Antakya, Hatay": (36.2, 36.16)})
    a = analyze("Antakya'da enkaz altında 3 kişi var", probs(Kurtarma=0.97), geo)
    t1, new1 = submit(s, a, zaman=100.0)
    t2, new2 = submit(s, analyze("@ekip ANTAKYA'DA enkaz altında 3 kişi var!!", probs(Kurtarma=0.97), geo))
    assert new1 and not new2 and t2.kod == t1.kod and t2.bildirim == 2   # aynı talep, iki bildirim
    assert t1.kod.startswith("TR-") and t1.durum == "Yeni" and t1.ihtiyaclar == ["Kurtarma"]
    assert s.by_code(t1.kod.lower()).id == t1.id and s.by_code("TR-0000") is None
    s.set_status(t1.id, "Çözüldü")
    with pytest.raises(ValueError):
        s.set_status(t1.id, "Bilinmeyen")
    t3, new3 = submit(s, a)                                                 # çözüldükten sonra yeni talep açılır
    assert new3 and t3.id != t1.id and s.max_id() == t3.id and len(s.all()) == 2
    s.clear(kaynak="örnek"); assert len(s.all()) == 2
    s.clear(); assert s.all() == [] and s.max_id() == 0


def test_store_history_and_first_action(tmp_path):
    s = Store(str(tmp_path / "t.sqlite"))
    t, _ = s.add(mesaj="enkaz", norm="enkaz", ihtiyaclar=["Kurtarma"], oncelik="Kritik", olasilik=0.9,
                 birim="AFAD", diger_birimler=[], adres="Antakya", il="Hatay", ilce="Antakya", lat=None, lon=None,
                 konum_duzeyi="ilçe", zaman=100.0)
    s.set_status(t.id, "Yönlendirildi", by="can", zaman=400.0)
    s.set_status(t.id, "Ekip yolda", by="ayse", zaman=700.0)
    s.set_status(t.id, "Çözüldü")                                       # görevlisiz değişiklik geçmişe yazılmaz
    s.add_note(t.id, "can", "  arayanla   konuşuldu ")
    s.add_note(t.id, "can", "   ")                                      # boş not yok sayılır
    h = s.history(t.id)
    assert [(x.yonetici, x.eylem, x.deger) for x in h] == [
        ("can", "durum", "Yönlendirildi"), ("ayse", "durum", "Ekip yolda"), ("can", "not", "arayanla konuşuldu")]
    assert s.first_actions() == {t.id: 400.0}
    s.clear()
    assert s.history(t.id) == []


def _talep(s, mesaj, needs, lat, lon, duzey="mahalle", ilce="Antakya", zaman=1000.0):
    return s.add(mesaj=mesaj, norm=mesaj, ihtiyaclar=needs, oncelik="Kritik", olasilik=0.9, birim="AFAD",
                 diger_birimler=[], adres="", il="Hatay", ilce=ilce, lat=lat, lon=lon, konum_duzeyi=duzey,
                 zaman=zaman)[0]


def test_incident_grouping(tmp_path):
    s = Store(str(tmp_path / "t.sqlite"))
    a = _talep(s, "enkaz 1", ["Kurtarma"], 36.2000, 36.1600)
    b = _talep(s, "enkaz 2", ["Kurtarma", "Su"], 36.2050, 36.1620, duzey="gps")        # ~600 m → aynı olay
    c = _talep(s, "su lazım", ["Su"], 36.2001, 36.1601)                                 # ana ihtiyaç farklı
    d = _talep(s, "enkaz uzak", ["Kurtarma"], 36.3000, 36.1600)                         # 11 km
    e = _talep(s, "enkaz geç", ["Kurtarma"], 36.2000, 36.1600, zaman=1000 + 13 * 3600)  # 13 saat sonra
    f = _talep(s, "enkaz ilçe", ["Kurtarma"], 36.2000, 36.1600, duzey="ilçe")           # ilçe ↔ mahalle olmaz
    assert b.olay == a.id and c.olay == c.id and d.olay == d.id and e.olay == e.id and f.olay == f.id
    s.set_status(a.id, "Ekip yolda", by="can", incident=True)                           # olayın tümüne
    assert s.get(b.id).durum == "Ekip yolda" and s.get(c.id).durum == "Yeni"
    g = _talep(s, "enkaz 3", ["Kurtarma"], 36.2001, 36.1601)                            # yeni ihbar olaya katılır
    assert g.olay == a.id and g.durum == "Ekip yolda"
    s.detach(a.id, by="can")                                                            # ilk ihbar ayrılınca
    assert s.get(a.id).olay == a.id and s.get(b.id).olay == b.id == s.get(g.id).olay


def test_messages_and_unread(tmp_path):
    s = Store(str(tmp_path / "t.sqlite"))
    t = _talep(s, "enkaz", ["Kurtarma"], 36.2, 36.16)
    assert s.send_message(t.id, "merkez", " ekip  yolda ", yazan="can") and not s.send_message(t.id, "vatandas", " ")
    s.send_message(t.id, "vatandas", "teşekkürler")
    assert [(m.yon, m.metin) for m in s.messages(t.id)] == [("merkez", "ekip yolda"), ("vatandas", "teşekkürler")]
    assert s.unread() == {t.id: 1} and s.unread("merkez") == {t.id: 1}
    s.mark_read(t.id, "vatandas")
    assert s.unread() == {}
    s.clear()
    assert s.messages(t.id) == []


def test_status_change_notifies_senders(tmp_path):
    s = Store(str(tmp_path / "t.sqlite"))
    a = _talep(s, "enkaz 1", ["Kurtarma"], 36.2000, 36.1600)
    b = _talep(s, "enkaz 2", ["Kurtarma"], 36.2010, 36.1605)                        # aynı olay
    sms = s.add(mesaj="enkaz sms", norm="enkaz sms", ihtiyaclar=["Kurtarma"], oncelik="Kritik", olasilik=0.9,
                birim="AFAD", diger_birimler=[], adres="", il="Hatay", ilce="Antakya", lat=36.2005, lon=36.1602,
                konum_duzeyi="mahalle", kaynak="sms", zaman=1000.0)[0]
    assert b.olay == a.id == sms.olay
    assert sorted(change_status(s, a.id, "Yönlendirildi", by="can", incident=True)) == [a.id, b.id, sms.id]
    for t in (a, b):
        [m] = s.messages(t.id)
        assert m.yon == "merkez" and m.yazan == "otomatik" and m.metin == STATUS_NOTICE["Yönlendirildi"].format(
            birim="AFAD")
    assert s.messages(sms.id) == []                                                 # SMS'e uygulamadan yazılmaz
    assert change_status(s, a.id, "Yönlendirildi", by="can", incident=True) == []   # aynı durum: tekrar mesaj yok
    change_status(s, a.id, "Yeni", by="can", incident=True)                         # geri alma bildirilmez
    assert [len(s.messages(t.id)) for t in (a, b)] == [1, 1]
    change_status(s, b.id, "Ekip yolda", by="can")                                  # tek ihbar
    assert [len(s.messages(t.id)) for t in (a, b)] == [1, 2]
