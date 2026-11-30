# AfetSinyal — Urgent-Need Detection for Disaster Messages

[![tests](https://github.com/canyrlmz/afetsinyal/actions/workflows/tests.yml/badge.svg)](https://github.com/canyrlmz/afetsinyal/actions/workflows/tests.yml)

> MSc thesis project (Software Engineering) · Şevket Can Yorulmaz · 2026

AfetSinyal finds messages asking for urgent help (rescue, water, medical aid…) among disaster-related social media posts and gets them in front of coordinators. It combines a research pipeline (ML + a small open-weight LLM) with a working prototype platform: API, coordination dashboard and mobile app.

## Components

| Part | What it does | Where |
|---|---|---|
| **Decision pipeline** | A TF-IDF + LinearSVC baseline classifies every message. Cases near its decision margin are routed to a local LLM (Qwen2.5-1.5B / 7B) that returns schema-validated JSON with evidence quoted from the text. Decision rules combine both, and unsupported or conflicting cases go to a human review queue. | `agent/`, `scripts/` |
| **EN→TR translation** | Translates HumAID train/dev data to Turkish (the test set is never downloaded), with cleaning steps (hashtag splitting, retweet/URL removal, repetition-loop detection). | `agent/mt_prep.py`, `scripts/translate_*` |
| **API** | FastAPI service for citizen reports, SOS, an SMS inbound gateway and coordination workflows. | `api/` |
| **Coordination demo** | Streamlit app: citizen screen, coordination centre with map, incidents, messaging and roles, and admin login (PBKDF2, throttled). | `demo/` |
| **Mobile app** | Expo / React Native: SOS, a rubble whistle, voice messages, an offline queue with SMS fallback, multilingual UI. | `mobile/` |

## Method

- **Strict data discipline.** `train` is used only for the baseline, `dev-A` for prompt and rule development, and `dev-B` only as a secondary check of a frozen config. `test` is reserved for a single final evaluation and never read during development.
- **Uncertainty, not just point scores.** Results are reported with paired bootstrap confidence intervals (2,000 resamples) and Wilson intervals. Enriched samples are re-weighted back to the real class balance.
- **Reproducible and free to run.** There are no paid APIs. Models run on free Colab/Kaggle T4 GPUs with greedy decoding, and runs are resumable and refuse to mix configurations.
- **Tested without a GPU.** 195 tests cover the pipeline, schema validation, decision rules, metrics, API and demo using synthetic data and mock models.

## Findings (dev-A: 3,898 messages, 134 urgent)

| System | Precision | Recall | F1 | ΔF1 vs ML [95% CI] |
|---|---|---|---|---|
| ML baseline (TF-IDF + LinearSVC) | 0.497 | 0.604 | 0.545 | — |
| + Qwen2.5-1.5B, prompt v0.5, re-check 1% of ML negatives | 0.491 | 0.634 | 0.554 | +0.008 [−0.011, +0.031] |
| + Qwen2.5-1.5B, v0.5, second opinion on all ML positives | **0.604** | 0.500 | 0.547 | +0.001 [−0.043, +0.046] |
| + Qwen2.5-1.5B, v0.5, both | 0.587 | 0.530 | **0.557** | +0.011 [−0.037, +0.062] |

- **No significant F1 gain.** No LLM configuration beats the linear baseline on F1 with statistical significance; every interval includes zero.
- **What the LLM adds is control.** Used as a second opinion on the baseline's positives, it raises precision from 0.50 to 0.60. That makes the precision/recall trade-off tunable, and every decision comes with quoted evidence a human can check.
- **Bigger isn't better here.** Qwen2.5-7B (4-bit) produces perfectly consistent outputs: field inconsistency drops from 19% to 0%. But it agrees with the labels no better than 1.5B and is ~1.6× slower (4.3 s vs 2.6 s per message).

Detailed analyses are in [`docs/`](docs/), and prompt history is in [`PROMPT_HISTORY.md`](PROMPT_HISTORY.md).

---

## Ayrıntılar (Türkçe)

## HumAID acil ihtiyaç tespiti — ML + LLM karar ajanı

TF-IDF + LinearSVC sınıflandırıcısının (baseline v2) kaçırdığı `requests_or_urgent_needs` mesajlarını, ML acil skor
marjına göre yönlendirilen küçük bir açık ağırlıklı LLM (varsayılan `Qwen/Qwen2.5-1.5B-Instruct`, Colab T4) ile yeniden
değerlendiren karar hattı. Ücretli API kullanılmaz.

```
mesaj → ML (sınıf + acil marjı) → yönlendirici (dev-A'da sabitlenen bütçe/τ)
      → LLM (JSON: urgent_need, urgent_evidence, need_type, predicted_class, location_in_text, short_rationale)
      → doğrulama (strict | soft) → karar kuralı → nihai etiket + insan incelemesi kuyruğu
```

## Veri kullanımı (değişmez)
| Küme | Kullanım |
|---|---|
| train | yalnızca ML eğitimi (baseline v2) |
| dev-A | prompt, şema, kural ve bütçe geliştirme; tanı ve yeniden puanlama |
| dev-B | daha önce incelendi; yalnızca dondurulmuş yapılandırmanın ikincil kontrolü (`allow_devB=True`) |
| test | dondurulmuş yapılandırmayla tek seferlik final değerlendirme; geliştirmede hiç okunmaz |

## Colab — bir kerelik kurulum
1. Drive'da `MyDrive/humaid/` klasörü oluşturun; bu paketi oraya açın (`MyDrive/humaid/humaid_agent/`).
2. Baseline v2 çıktılarını `MyDrive/humaid/results_baseline_v2/` altına koyun (en az `dev_predictions.csv`,
   `dev_decision_scores.csv`, `dev_split_A_B.csv`).
3. Önceki deneyleri `MyDrive/humaid/agent_runs/<ad>/` altına taşıyın (ör. v0.3 çalıştırması → `agent_runs/devA_v03/`).

## Colab — her oturumda tek hücre
```python
from google.colab import drive; drive.mount('/content/drive')
%cd /content/drive/MyDrive/humaid/humaid_agent
!python scripts/colab.py check                 # ortam + testler
!python scripts/colab.py diagnose devA_v03     # kayıtlı deneyi yeniden puanla (GPU gerekmez, model çağrısı yok)
!python scripts/colab.py run devA_v04 --prompt v0.4 --smoke   # 23 mesaj duman testi (T4)
!python scripts/colab.py run devA_v04 --prompt v0.4           # %20 havuz (~780 mesaj, ~40 dk) + otomatik tanı
!python scripts/colab.py list
```
Kesinti olursa aynı `run` komutu kaldığı yerden devam eder. Var olan bir deney klasörüne farklı yapılandırmayla yazılamaz.

## Modüller
| Dosya | Görev |
|---|---|
| `agent/schema.py` | JSON çıkarma; `strict` (v0.1/v0.2) ve `soft` doğrulama; need_type eşleme; kanıt kontrolü |
| `agent/decision.py` | `urgent_consensus`, `urgent_only`, `llm_override`, `need_evidence`; `review_reason` |
| `agent/prompt.py` | v0.1, v0.2, v0.4; sürüm varsayılanları ve geçmişi (bkz. `PROMPT_HISTORY.md`) |
| `agent/router.py` | acil marjı, dev-A'dan τ, R1/R2 yönlendirme |
| `agent/pipeline.py` | akış, güvenli geri dönüş, kayıt (mesaj metni yazılmaz) |
| `agent/hf_backend.py` | yerel HF modeli, `do_sample=False` |
| `agent/llm_backends.py` | arayüz + `MockLLM` (yalnızca yazılım testi) |
| `agent/io_v2.py`, `agent/hf_data.py` | baseline v2 dosyaları (şema doğrulamalı), yalnızca dev metinleri |
| `agent/sampling_eval.py`, `agent/metrics.py` | bütçe tablosu, Wilson GA, zenginleştirilmiş örneklem düzeltmesi |
| `scripts/run_devA_pool.py` | dev-A tam havuz deneyi |
| `scripts/diagnose_run.py` | çevrimdışı tanı + yeniden puanlama |
| `scripts/colab.py` | Colab giriş noktası |

## Testler
`python -m pytest -q tests/` — hepsi sentetik veri ve sahte/mock modellerle çalışır. **Hiçbir test gerçek Qwen
modelini çalıştırmaz**; `HFChatBackend` yalnızca sahte tokenizer/model ile sınanmıştır.

## Raporlama kuralları
- Tam havuz (dev-A) ve test sonuçları: precision, recall, F1, eklenen TP/FP, yönlendirilen negatiflerde yanlış alarm
  oranı, kurtarılan acil başına yanlış alarm, inceleme kuyruğu, geçerli JSON oranı, uyarı türleri, gecikme (ort./p95).
- Acil oranı yapay artırılmış örneklemlerde (ör. dev-B dengeli 43+300) örneklem içi precision/F1 gerçek kullanım
  performansı değildir; `sampling_eval.enriched_estimates` ile popülasyona yeniden ağırlıklandırılır.
- MockLLM ve sahte model sonuçları gerçek model sonucu olarak raporlanmaz.
