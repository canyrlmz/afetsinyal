"""demo/tr.py ve demo/leaflet_map.py — Türkçe adres çıkarımı, olasılık → karar, harita HTML'i (model gerekmez)."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

from leaflet_map import map_html  # noqa: E402
from report import build_report, status, to_markdown  # noqa: E402
from tr import (LABELS_TR_MODEL, TR_REVIEW_MARGIN, extract_address, needs_from_prediction, to_prediction,  # noqa: E402
                tr_lower)

LABELS = ["Alakasiz", "Barinma", "Elektronik", "Giysi", "Kurtarma", "Lojistik", "Saglik", "Su", "Yagma", "Yemek"]


def probs(**kw):
    return {k: kw.get(k, 0.01) for k in LABELS}


def test_tr_lower_keeps_length():
    s = "İSKENDERUN'da IĞDIR Çağlayancerit"
    assert tr_lower(s) == "iskenderun'da ığdır çağlayancerit" and len(tr_lower(s)) == len(s)


def test_full_address():
    a = extract_address("Antakya Cumhuriyet Mahallesi 5. Sokak Yıldız Apartmanı enkaz altında 3 kişi var")
    assert (a.il, a.ilce, a.mahalle, a.sokak, a.bina) == ("Hatay", "Antakya", "Cumhuriyet", "5. Sokak", "Yıldız Apt.")
    assert a.label == "Cumhuriyet Mah., 5. Sokak, Yıldız Apt., Antakya / Hatay"
    assert [(q, lvl) for q, lvl, _, _ in a.queries()] == [
        ("5. Sokak, Cumhuriyet Mahallesi, Antakya, Hatay", "sokak"), ("Cumhuriyet Mahallesi, Antakya, Hatay", "mahalle"),
        ("Cumhuriyet, Antakya, Hatay", "mahalle"), ("Antakya, Hatay", "ilçe"), ("Hatay", "il"), ("Hatay", "il")]
    kinds = {lvl: k for _, lvl, k, _ in a.queries()}
    assert "railway" not in kinds["mahalle"] and "quarter" in kinds["mahalle"] and kinds["sokak"] == {"road"}
    assert [f for _, lvl, _, f in a.queries() if lvl == "il"] == ["city", ""]     # önce şehir merkezi


def test_phone_screenshot_cases():
    k = extract_address("Karabük mahallesi acil yardım ve su ihtiyacı kardan dolayı yollar kapalı")
    assert (k.il, k.mahalle) == ("Karabük", "")             # il adıyla aynı "mahalle" = şehrin kendisi (eskiden istasyon)
    u = extract_address("ankara ulus kardan dolayı yollar kapalı ulaşım ihtiyacı var")
    assert (u.il, u.semt) == ("Ankara", "Ulus") and u.label == "Ankara"            # semt adayı etikette yok
    assert ("Ulus, Ankara", "semt") in [(q, lvl) for q, lvl, _, _ in u.queries()]
    assert extract_address("ankara ulusta göçük altındayım yardım edin").semt == "Ulus"   # -ta eki atılır
    assert extract_address("Ankara Kızılaydan geçiyorduk").semt == "Kızılay"
    assert extract_address("Ankara Ulus'ta göçük var").semt == "Ulus"                # kesme işaretli
    assert extract_address("Ankara merkezde kar var").semt == ""                     # sık kelime aday olmaz
    assert extract_address("Antakya Cumhuriyet Mahallesi enkaz").semt == ""          # mahalle varken gerek yok


def test_suffixes_and_case():
    assert extract_address("tüm yardımlar İSKENDERUNA gidiyor").ilce == "İskenderun"
    assert extract_address("iskenderunda su bitti").label == "İskenderun / Hatay"
    assert extract_address("Kahramanmaraş Onikişubat'ta çadır lazım").label == "Onikişubat / Kahramanmaraş"
    assert extract_address("Maraş'ta kar var").il == "Kahramanmaraş"           # halk dilindeki ad
    assert extract_address("Malatya Battalgazi'de").label == "Battalgazi / Malatya"


def test_whole_turkey():
    assert extract_address("Safranbolu Barış mahallesi sel baskını var").label == "Barış Mah., Safranbolu / Karabük"
    assert extract_address("İstanbul Avcılar Ambarlı mahallesi bina çatladı").label == \
        "Ambarlı Mah., Avcılar / İstanbul"
    assert extract_address("Hakkâri Yüksekova'da çığ düştü").label == "Yüksekova / Hakkari"
    assert extract_address("bodrum katında mahsur kaldık Kadıköy").label == "Kadıköy / İstanbul"
    assert extract_address("Bodrum'da otelde mahsur kaldık").label == "Bodrum / Muğla"
    y = extract_address("Yenice'de köprü yıkıldı")                    # 2 ilde var, il yazılmamış → il tahmin edilmez
    assert (y.ilce, y.il) == ("Yenice", "")
    assert extract_address("Karabük Yenice'de köprü yıkıldı").label == "Yenice / Karabük"
    assert extract_address("Fatih'ten haber alamıyorum, Antakya'daydı").label == "Antakya / Hatay"  # kişi adı


def test_ambiguous_ilce_accepted_when_il_matches():
    k = extract_address("yardım lazım antalya kaş. Yaralı / hasta var")
    assert (k.ilce, k.il, k.semt) == ("Kaş", "Antalya", "")                     # telefondaki ekran: eskiden "Kasaba" köyü
    assert extract_address("kaşım acıyor").ilce == ""                            # il yoksa günlük kelime
    assert extract_address("Ankara bahçe kapısı").ilce == ""                     # başka ilin ilçesi değilse yine yok


def test_ambiguous_words_need_capital():
    assert not extract_address("bunu tut, bahçe kapısını aç, hani dedim ya")
    assert extract_address("Adıyaman Tut ilçesinde çadır lazım").ilce == "Tut"
    assert not extract_address("ordu yardıma geldi")


def test_mahalle_name_rules():
    a = extract_address("kardeşim Fevzi Çakmak Mah. Gül sk. no 4 Hatay Kırıkhan")
    assert (a.mahalle, a.sokak, a.ilce) == ("Fevzi Çakmak", "Gül", "Kırıkhan")
    assert extract_address("kardeşim cumhuriyet mahallesinde, Defne").mahalle == "Cumhuriyet"
    assert extract_address("Yeşilyurt mh Malatya").mahalle == "Yeşilyurt"   # ilçe adı mahalle adı da olabilir
    assert extract_address("Hatay Kırıkhan ask ve sevgi").sokak == ""          # 'ask' içindeki 'sk' sokak değil


def test_no_city_no_map():
    a = extract_address("Cumhuriyet Mahallesi 5. Sokak enkaz")
    assert not a and a.queries() == [] and a.mahalle == "Cumhuriyet"


def test_to_prediction_and_needs():
    p = to_prediction(probs(Kurtarma=0.97, Su=0.6))
    assert p.is_urgent and p.label == "Kurtarma" and abs(p.urgent_margin - 0.47) < 1e-9
    assert needs_from_prediction(p) == ["Kurtarma", "Su"]
    q = to_prediction(probs(Alakasiz=0.88, Kurtarma=0.18))                     # model kararsız
    assert not q.is_urgent and q.label == "Alakasiz" and needs_from_prediction(q) == ["Kurtarma"]  # ipucu
    r = to_prediction(probs(Alakasiz=0.99))
    assert not r.is_urgent and r.label == "Alakasiz" and needs_from_prediction(r) == []


def test_turkish_report():
    P = {"Antakya'da enkaz altında ses var": probs(Kurtarma=0.97),
         "Defne'de insülin lazım": probs(Saglik=0.9),
         "Battalgazi'de kardeşimden haber yok, enkazda olabilir": probs(Alakasiz=0.88, Kurtarma=0.18),
         "Geçmiş olsun Türkiye": probs(Alakasiz=0.99)}
    rep = build_report(list(P), lambda t: to_prediction(P[t]), review_margin=TR_REVIEW_MARGIN,
                       needs_fn=lambda t, p: needs_from_prediction(p),
                       locations_fn=lambda t: [a.label] if (a := extract_address(t)) else [])
    assert [i.pred.label for i in rep.urgent] == ["Kurtarma", "Saglik"]
    assert [status(i, rep) for i in rep.items] == ["acil", "acil", "inceleme", "diğer"]
    assert rep.locations["Battalgazi / Malatya"] == 1 and rep.needs["Kurtarma"] == 2
    md = to_markdown(rep, labels=LABELS_TR_MODEL, note="_not_")
    assert "Yardım talebi değil: 2" in md and md.endswith("_not_")


def test_map_html_escapes_messages():
    evil = "</script><script>alert(1)</script> & <b>x</b>"
    html = map_html([{"lat": 36.2, "lon": 36.16, "color": "#DC2626", "radius": 9, "title": "Acil", "lines": [evil]}])
    assert "<script>alert(1)" not in html and "</script><script>alert" not in html
    data = re.search(r"const pts = (.*);\n", html).group(1)
    assert json.loads(data)[0]["lines"] == [evil]                             # içerik bozulmadan taşınır
    assert "textContent" in html and "innerHTML" not in html
    assert "integrity=" in html and "leaflet@1.9.4" in html
