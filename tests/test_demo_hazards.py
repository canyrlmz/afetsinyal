"""demo/hazards.py — afet/acil durum kataloğu: doğru eşleşmeler, günlük dilde yanlış eşleşmeler, yönlendirme."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

from hazards import HAZARDS, advice, detect  # noqa: E402
from routing import UNITS, route  # noqa: E402


@pytest.mark.parametrize("text,expected", [
    ("istanbul kadıköy modada acil yangın alarmı", ["Yangın"]),
    ("Binadan dumanlar yükseliyor", ["Yangın"]),
    ("orman yangını köye yaklaşıyor", ["Orman yangını"]),                 # genel yangın bastırılır
    ("evimizi su bastı çatıdayız", ["Sel / su baskını"]),
    ("sele kapıldılar", ["Sel / su baskını"]),
    ("heyelan oldu evler toprak altında", ["Heyelan"]),
    ("çığ düştü 3 kişi altında", ["Çığ"]),
    ("hortum çatıları uçurdu", ["Fırtına / hortum"]),
    ("kar yağıyor yollar kapalı", ["Kar / yol kapanması"]),
    ("doğalgaz kokusu var", ["Gaz kaçağı"]),
    ("kimyasal sızıntı fabrikada", ["Kimyasal / radyasyon"]),
    ("trafik kazası oldu yaralı var", ["Trafik kazası", "Sağlık"]),
    ("denize düştü boğuluyor", ["Boğulma / suda kaza"]),
    ("maden ocağında grizu patlaması", ["Maden kazası"]),                # patlama → yangın bastırılır
    ("elektrik kablosu koptu yere düştü", ["Elektrik tehlikesi"]),
    ("silahlı saldırı var", ["Şiddet / güvenlik"]),
    ("annem bayıldı nefes alamıyor", ["Sağlık"]),
    ("kardeşimden haber alamıyorum", ["Kayıp kişi"]),
    ("deprem oldu binada çatlaklar var", ["Deprem hasarı"]),
    ("Antakya'da enkaz altında 3 kişi var", ["Kurtarma"]),
])
def test_detects(text, expected):
    assert [h.need for h in detect(text)] == expected


@pytest.mark.parametrize("text", [
    "selam arkadaşlar", "Selin hanım geldi", "çığlıklar duyuluyor", "kaşım acıyor", "dumanlı hava var",
    "bugün hava çok güzel", "kardeşim geldi", "su lazım", "çadır ve battaniye ihtiyacı var",
])
def test_everyday_words_do_not_trigger(text):
    assert detect(text) == []


def test_every_hazard_routes_to_112_and_has_advice():
    for h in HAZARDS:
        unit, phone, prio = UNITS[h.need]
        assert phone == "112" and prio in ("Kritik", "Yüksek") and h.advice


def test_routing_and_advice():
    r = route(["Yangın", "Elektrik / iletişim"], urgent=True)
    assert (r.unit, r.priority, r.other_units) == ("İtfaiye", "Kritik", ["AFAD Lojistik"])
    assert route(["Gaz kaçağı"], True).unit == "İtfaiye"
    assert route(["Sel / su baskını"], True).unit == "AFAD ve İtfaiye (su baskını)"
    tips = advice(detect("doğalgaz kokusu var, binada yangın çıktı"))
    assert tips[0].startswith("Hemen dışarı") and any("Elektrik düğmelerine" in t for t in tips) and len(tips) <= 4
