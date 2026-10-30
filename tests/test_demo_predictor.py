"""demo/predictor.py — küçük sentetik modelle (gerçek HumAID modeli gerekmez): tahmin, açıklama, SHA kontrolü."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "demo"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import joblib  # noqa: E402

from agent.checkpoint import sha256_file  # noqa: E402
from predictor import LABELS_TR, URGENT, Predictor  # noqa: E402
from train_baseline_model import build_pipeline, preprocess  # noqa: E402

LABELS = sorted(LABELS_TR)
TEXTS = {URGENT: "we urgently need water and food please help", "sympathy_and_support": "praying for all victims",
         "infrastructure_and_utility_damage": "bridge collapsed road damaged",
         "rescue_volunteering_or_donation_effort": "volunteers delivered meals today"}


def make_model(d):
    X, y = [], []
    for c in LABELS:
        base = TEXTS.get(c, c.replace("_", " "))
        for i in range(6):
            X.append(preprocess(f"{base} {base} sample {i}")); y.append(c)
    m = build_pipeline().fit(X, y)
    joblib.dump(m, d / "model.joblib")
    (d / "model_info.json").write_text(json.dumps({"model_sha256": sha256_file(str(d / "model.joblib"))}), encoding="utf-8")


def test_predict_urgent_and_explanation(tmp_path):
    make_model(tmp_path)
    p = Predictor(str(tmp_path))
    r = p.predict("Please help, we urgently need water and food")
    assert r.label == URGENT and r.is_urgent and r.urgent_margin > 0
    assert set(r.scores) == set(LABELS) and r.top_words and all(v > 0 for _, v in r.top_words)
    s = p.predict("praying for all victims tonight")
    assert s.label == "sympathy_and_support" and not s.is_urgent and s.urgent_margin < 0
    assert p.predict("").label in LABELS                              # boş metin hata vermez


def test_tampered_model_is_refused(tmp_path):
    make_model(tmp_path)
    with open(tmp_path / "model.joblib", "ab") as f:
        f.write(b"x")
    with pytest.raises(RuntimeError, match="SHA-256"):
        Predictor(str(tmp_path))
