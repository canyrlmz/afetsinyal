"""Demo için tahmin çekirdeği: kaydedilmiş baseline v2 modeli (TF-IDF + LinearSVC) ile tek mesaj sınıflandırma.

Model dosyası `scripts/train_baseline_model.py` ile üretilir ve SHA-256'sı `model_info.json` ile doğrulanmadan
yüklenmez (joblib/pickle yalnızca kendi ürettiğimiz, özeti tutan dosyadan açılır).
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from agent.checkpoint import sha256_file                       # noqa: E402
from train_baseline_model import preprocess                    # noqa: E402

URGENT = "requests_or_urgent_needs"
DEFAULT_MODEL_DIR = os.environ.get("HUMAID_MODEL_DIR", os.path.join(os.path.dirname(ROOT), "models", "baseline_v2"))

LABELS_TR = {
    "caution_and_advice": "Uyarı ve tavsiye",
    "displaced_people_and_evacuations": "Yerinden edilme ve tahliye",
    "infrastructure_and_utility_damage": "Altyapı ve hizmet hasarı",
    "injured_or_dead_people": "Yaralı veya ölü",
    "missing_or_found_people": "Kayıp veya bulunan kişi",
    "not_humanitarian": "İnsani yardımla ilgisiz",
    "other_relevant_information": "Diğer ilgili bilgi",
    "requests_or_urgent_needs": "İstek / acil ihtiyaç",
    "rescue_volunteering_or_donation_effort": "Kurtarma, gönüllülük veya bağış",
    "sympathy_and_support": "Taziye ve destek",
}


@dataclass
class Prediction:
    label: str
    is_urgent: bool
    urgent_margin: float                 # acil skoru − diğer sınıfların en yüksek skoru (>0 ise acil seçilmiştir)
    scores: dict                         # sınıf → karar skoru
    top_words: list                      # [(n-gram, katkı)] tahmin edilen sınıf için en çok katkı yapan kelime öbekleri


class Predictor:
    def __init__(self, model_dir: str = DEFAULT_MODEL_DIR):
        import joblib
        path = os.path.join(model_dir, "model.joblib")
        with open(os.path.join(model_dir, "model_info.json"), encoding="utf-8") as f:
            self.info = json.load(f)
        if sha256_file(path) != self.info["model_sha256"]:
            raise RuntimeError(f"model dosyasının SHA-256 özeti model_info.json ile uyuşmuyor: {path}")
        self.model = joblib.load(path)
        self.classes = list(self.model.classes_)
        feats = self.model.named_steps["features"]
        self.word_vec = dict(feats.transformer_list)["word"]
        self.word_names = self.word_vec.get_feature_names_out()
        self.coef = self.model.named_steps["svm"].coef_

    def predict(self, text: str, k_words: int = 6) -> Prediction:
        pp = preprocess(text or "")
        scores = self.model.decision_function([pp])[0]
        label = self.classes[int(np.argmax(scores))]
        ui = self.classes.index(URGENT)
        margin = float(scores[ui] - np.max(np.delete(scores, ui)))
        # Kelime öbeği katkıları (yalnızca kelime TF-IDF bloğu; karakter n-gramları yorumlanabilir değil)
        xw = self.word_vec.transform([pp])
        ci = self.classes.index(label)
        idx, vals = xw.indices, xw.data * self.coef[ci, xw.indices]
        order = np.argsort(-vals)[:k_words]
        top = [(str(self.word_names[idx[j]]), float(vals[j])) for j in order if vals[j] > 0]
        return Prediction(label=label, is_urgent=label == URGENT, urgent_margin=margin,
                          scores={c: float(s) for c, s in zip(self.classes, scores)}, top_words=top)
