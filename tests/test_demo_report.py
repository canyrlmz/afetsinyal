"""demo/report.py — sahte tahminlerle (model gerekmez): ihtiyaç/konum çıkarımı, tekrar birleştirme, sıralama, rapor."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

from predictor import URGENT, Prediction  # noqa: E402
from report import build_report, extract_locations, extract_needs, normalize, to_markdown  # noqa: E402

# metin → (sınıf, acil marjı); uydurma mesajlar
FAKE = {
    "We urgently need drinking water and baby formula at the Oak Street shelter": (URGENT, 2.1),
    "Two people trapped on a rooftop near Pine Avenue, send a boat!": (URGENT, 0.6),
    "Need insulin for my father in Hatay, please help": (URGENT, 1.3),
    "Volunteers are handing out hot meals at the community center": ("rescue_volunteering_or_donation_effort", -0.3),
    "The bridge on Route 9 collapsed": ("infrastructure_and_utility_damage", -2.5),
    "Praying for everyone tonight": ("sympathy_and_support", -3.0),
}


FAKE_N = {normalize(k): v for k, v in FAKE.items()}


def fake_predict(text):
    label, m = FAKE_N[normalize(text)]
    return Prediction(label=label, is_urgent=label == URGENT, urgent_margin=m, scores={}, top_words=[])


def test_extract_needs():
    assert extract_needs("We urgently need drinking water and baby formula at the shelter") == ["Su", "Gıda", "Barınma"]
    assert extract_needs("people trapped under the rubble") == ["Kurtarma"]
    assert extract_needs("Need insulin now") == ["Sağlık"]
    assert extract_needs("watermelon prices are up") == []               # kelime sınırı: 'water' eşleşmez
    assert extract_needs("Praying for everyone") == []


def test_extract_locations():
    assert extract_locations("water at the Oak Street shelter") == ["Oak Street"]
    assert extract_locations("trapped near Pine Avenue") == ["Pine Avenue"]   # iki kalıp aynı yeri bulur → tek kayıt
    assert extract_locations("The bridge on Route 9 collapsed") == ["Route 9"]
    assert extract_locations("insulin for my father in Hatay, please") == ["Hatay"]
    assert extract_locations("Please help us") == []
    assert extract_locations("trapped in their attic near Braes Bayou, water is rising") == ["Braes Bayou"]
    assert extract_locations("Interstate 10 is completely flooded near Katy") == ["Interstate 10", "Katy"]
    assert extract_locations("Last seen near Memorial Park on Saturday") == ["Memorial Park"]
    assert extract_locations("Need blankets at the NRG Center, people sleeping") == ["NRG Center"]
    assert extract_locations("evacuate everyone along Buffalo Bayou now") == ["Buffalo Bayou"]


def test_build_report_orders_dedupes_and_counts():
    feed = list(FAKE) + ["we urgently need drinking water and baby formula at the Oak Street shelter!!", "", "  "]
    r = build_report(feed, fake_predict)
    assert r.total == 7 and r.unique == 6                              # boş satırlar atlanır, tekrar birleşir
    assert [i.pred.urgent_margin for i in r.urgent] == [2.1, 1.3, 0.6]  # en emin olandan başlar
    assert r.urgent[0].count == 2
    assert [i.text for i in r.review] == ["Volunteers are handing out hot meals at the community center"]
    assert r.needs["Su"] == 2 and r.needs["Kurtarma"] == 1 and r.needs["Sağlık"] == 1
    assert r.locations["Oak Street"] == 2 and "Route 9" not in r.locations   # acil/kararsız olmayanlar sayılmaz
    assert r.classes[URGENT] == 4 and sum(r.classes.values()) == 7


def test_review_margin_threshold():
    assert build_report(list(FAKE), fake_predict, review_margin=0.2).review == []
    assert len(build_report(list(FAKE), fake_predict, review_margin=5.0).review) == 3


def test_markdown_report():
    md = to_markdown(build_report(list(FAKE), fake_predict))
    assert md.startswith("# Koordinatör raporu")
    assert "**3 acil**" in md and "Su (1)" in md and "Oak Street" in md and "İnsan incelemesi" in md
    empty = to_markdown(build_report([], fake_predict))
    assert "**0 mesaj**" in empty and "- yok" in empty
