# HumAID acil ihtiyaç tespiti — ML + LLM karar ajanı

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
