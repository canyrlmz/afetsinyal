# Değişiklik günlüğü

## 0.6.2 — 2026-10-31 (çeviri v2 gerilemelerinin düzeltilmesi)
Tam çeviri v2 (`experiments/mt_tr_full_v2`): İngilizce kalıntı %7,8 → %1,3, kaynakta olmayan döngü 17 → 0; ancak
"X Kasırgası" 13.535 → 226 ("kasırga X" sırası), "@kullanıcı/#user" bozulması 13 → 617, küçük harfle başlayan 642 → 2.227.
- `mt_prep`: "Hurricane/Cyclone/Typhoon/Tropical Storm + İsim" → "İsim hurricane" (yerel deneme: tek tutarlı biçim;
  yaygın kelimeyse sıra korunur); art arda @user'lar teke indirilir; baş harf büyütme en sona alındı.
- 149 satırlık doğrulama örneklemi (rastgele 60 + sorunlu 89), v1 / v2 / v3: İngilizce kalıntı 32 / 7 / 4,
  "X Kasırgası" 56 / 42 / 54, "kasırga X" 3 / 27 / 5, @user bozulması 1 / 28 / 3, döngü 27 / 0 / 0.
  `results/translation_pilot/compare_v1_v2_v3_sample149.csv`. Testler: 172.

## 0.6.1 — 2026-10-31 (çeviri düzeltmeleri)
Tam çeviri v1 (`experiments/mt_tr_full`, 61.324 satır) bulguları: satırların ~%6'sında hashtag/başlık kaynaklı
"Hurricane"/"Flood" çevrilmeden kaldı; tamamı büyük harfli 22 tweet tekrar döngüsüne girdi.
- `mt_prep`: kelimelerin train'deki küçük harf oranı (≥ 0,15 → yaygın kelime; özel isimler ≤ 0,07). Hashtag'den çıkan
  ve Başlık Biçimli tweet'lerdeki yaygın kelimeler küçük harfe; 3+ kelimelik BÜYÜK HARF dizileri normal yazıma;
  "Hurricane/Cyclone/Typhoon/Tropical Storm + İsim" küçük harfe; `has_word_loop`.
- `translate_dataset`: `--no_repeat_ngram 4` (varsayılan); kaynakta olmayan tek kelime döngüsünde yalnızca o metin
  2-gram engeliyle yeniden çevrilir (`mt_retry` sütunu).
- v1'in 62 sorunlu satırında (yerel CPU): İngilizce kalıntı 40 → 2, tekrar döngüsü 22 → 6 (kalanların çoğu kaynakta
  da tekrar: "Ha Ha Ha", "Please Please Please"). Karşılaştırma: `results/translation_pilot/compare_full_v1_v2_fixrows.csv`.
- Testler: `test_mt_prep.py` 3 → 8. Toplam 171.

## 0.6.0 — 2026-10-30 (Türkçe çeviri hattı)
- `agent/mt_prep.py`: çeviri öncesi temizlik (RT/URL/kullanıcı adı, bozuk emoji kalıntıları, hashtag bölme —
  CamelCase + train metninden unigram Viterbi, "relief" → "aid" sözlüğü). Pilot (50 tweet): TR çıktıda hashtag 61 → 0,
  İngilizce kalıntı 16 → 1.
- `scripts/translate_pilot.py`, `scripts/translate_dataset.py` (train+dev, test indirilmez; benzersiz metin önbelleği;
  atomik, devam edebilir; model commit'i + temizlik kodu özeti değişirse devam reddedilir).
- `kaggle_run.py --mode translate`; requirements-gpu: sentencepiece. Windows: sentencepiece pyarrow'dan önce yüklenir.
- Testler: `test_mt_prep.py` (3), çeviri modu (1). Toplam 166.

## 0.5.0 — 2026-10-30 (tez demosu)
- `scripts/train_baseline_model.py`: baseline v2 modelini yeniden eğitir; dev tahminleri birebir değilse kaydetmez
  (7.793/7.793 aynı, skor farkı ≤ 4,4e-16). Model `D:/HumAID/models/baseline_v2/` (git dışı) + `model_info.json`.
- `demo/`: Streamlit tez demosu (tek mesaj, toplu deneme, araştırma bulguları), SHA-256 doğrulamalı model yükleme,
  `run_demo.ps1`, `DEMO.md`; `requirements-demo.txt`. `docs/ANALYSIS_7B.md`.
- `tests/test_demo_predictor.py` (2). Toplam 162.

## 0.4.1 — 2026-10-30
- 4bit (bitsandbytes NF4) yükleme: `HFChatBackend(quantization="4bit")`, `--quant 4bit` (run_devA_pool, colab.py,
  kaggle_run.py); `kaggle_run.py --model`. `run_config.json`'a `quantization`, bitsandbytes/accelerate sürümleri.
  requirements-gpu: bitsandbytes 0.50.2, accelerate 1.15.0. `tests/test_hf_quant.py` (3). Toplam 160.
- `docs/ANALYSIS_v0.5.md`.

## 0.4.0 — 2026-10-30
- Prompt **v0.5** (`build_prompt_v5`): acil tanımı HumAID `requests_or_urgent_needs` açıklamasına hizalandı, 
  `rescue_volunteering_or_donation_effort` ile sınır tanımlandı, urgent_need ile sınıf tutarlılığı istendi, 6 uydurma
  örnek. Ortak `LABEL_DEFINITIONS` değişmedi; v0.1–v0.4 hash'leri aynı (v0.4: 2435782e0cab168c).
- `docs/ANALYSIS_v0.4_R2.md`; `tests/test_prompt_v5.py` (2). Toplam 157.

## 0.3.2 — 2026-10-30
- `colab.py run/diagnose` ve `kaggle_run.py`: `--budgets` (raporlanan bütçeler), `kaggle_run.py`: `--budget_max`,
  `--include_r2` (ML'in acil dediği dev-A mesajlarını LLM'e doğrulatma kolu). Test: R2 + küçük bütçe (toplam 155).
- `scripts/analyze_run.py`, `docs/ANALYSIS_v0.4.md`: v0.4 dev-A hata analizi.

## 0.3.1 — 2026-10-30 (yerel çalışma alanı + bulut GPU hazırlığı; gerçek model çalıştırılmadı)
**Eklendi**
- `agent/checkpoint.py`: atomik yazma (geçici dosya → fsync → os.replace, Windows kilidinde yeniden deneme),
  `records.csv` için bayt koruyan ekleme, yarım satır/yinelenen kimlik/sütun uyumsuzluğu denetimi, `progress.json`.
- `run_devA_pool`: kayıtlar model yüklenmeden doğrulanır; havuz dışı kimlik reddi; `--dtype --device --revision
  --threads`; `run_config.json`'a dtype, cihaz, model commit'i, paket sürümleri, başlama/devam zamanları; tüm çıktı
  dosyaları atomik. Eski yapılandırmalar (yeni alanlar olmadan) geriye dönük uyumlu.
- `hf_backend`: `revision` parametresi ve yüklenen ağırlıkların `commit` bilgisi.
- `colab.py`: `HUMAID_RESULTS_DIR` / `HUMAID_RUNS_DIR` ile yol değiştirme; yeni bayrakların aktarımı; UTF-8 okuma.
- `scripts/check_data.py` (baseline SHA-256 + dev-A metin SHA-1 doğrulaması), `scripts/manifest.py`
  (aktarım manifestosu), `scripts/env_local.ps1`, `scripts/env_cloud.sh`, `requirements-local.txt`,
  `requirements-gpu.txt`, `docs/baseline_v2.sha256`, `docs/CLOUD_GPU_PLAN.md`.
- Testler: `tests/test_checkpoint.py` (8), `tests/test_manifest.py` (2). Toplam 151.
- Kaggle: `scripts/kaggle_run.py` (paket bulma, kopyala + SHA-256 doğrula, önceki çıktıdan devam, check/smoke/full
  modları, deney manifestosu) ve `kaggle/humaid_kaggle.ipynb`; `tests/test_kaggle_run.py` (3). Toplam 154.

**Değişmedi**
- Varsayılan davranış (`float16`, chunk 25, prompt/şema/kural varsayılanları); `diagnose_run*.py`.

## 0.3.0 — 2026-10-30
**Sorun:** v0.3 dev-A deneyinde 780 yönlendirilen mesajda eklenen TP = 0 ve eklenen FP = 0.

**Koddan tespit edilen neden (v0.1–v0.3 yolu, `strict` + `urgent_consensus`):** bir mesajın acile çevrilmesi için,
modelin "acil" dediği çıktının aynı anda (1) `need_type` alanında tam liste değeri, (2) metinde birebir geçen konum
ya da null, (3) birebir kanıt (kanıt şartı varsa) ve (4) `predicted_class == requests_or_urgent_needs` taşıması
gerekiyordu. (1)–(3)'teki herhangi bir sapma tüm yanıtı geçersiz kılıp ML kararına döndürüyordu; (4) ise geçerli
kalan "acil" yanıtlarını da reddediyordu. Bu süzgeçlerin hepsi yalnızca acil yanıtlarına takılır ("acil değil"
yanıtları `need_type: none`, konum null olduğu için her zaman geçer); bu yüzden hem TP hem FP sıfıra iner.
Hangi süzgecin v0.3'te ne kadar kayba yol açtığı `scripts/diagnose_run.py` ile kayıtlı çıktılardan ölçülür.

**Eklendi**
- `schema.validate(mode="soft")`: yalnızca karar alanları zorunlu; need_type eş anlamlı eşleme (metinde ilk geçen),
  metinde geçmeyen konum atılır, gerekçe temizlenir, kanıt `evidence_ok` olarak işaretlenir; boşluk/harf/tırnak ve
  baştaki-sondaki noktalamaya duyarsız eşleşme; tüm düzeltmeler `warnings` alanına yazılır.
- `decision`: `need_evidence` kuralı (acil kararı urgent_need + kanıttan; sınıf karara katılmaz) ve `review_reason`
  (`unsupported_urgent`, `llm_failed`) → insan incelemesi kuyruğu (etiketi değiştirmez).
- `prompt`: v0.4, `PROMPT_DEFAULTS`, `PROMPT_HISTORY`; `PROMPT_HISTORY.md`.
- `scripts/diagnose_run.py`: çevrimdışı tanı ve 2×3 yeniden puanlama (yeni model çağrısı yok; çıktılar ayrı ve
  zaman damgalı klasöre).
- `scripts/colab.py`: `check`, `run`, `diagnose`, `list`; Drive'da kalıcı klasör düzeni.
- `sampling_eval.budget_table`: yönlendirilen negatiflerde yanlış alarm oranı, inceleme kuyruğu sütunları.
- `run_devA_pool`: `--schema`; sürüme göre varsayılan kural/şema; ML sayımları ve `require_evidence` yapılandırmaya yazılır.
- Testler: `tests/test_stage3.py` (43 test), `tests/test_colab_cli.py` (1 test). Toplam 141.

**Düzeltildi**
- Tamamen boş `warnings` sütunu CSV'den sayı olarak okununca `.str` hatası (run_devA_pool).
- need_type eşlemesi metindeki sıraya göre değil eş anlamlı listesinin sırasına göre seçiyordu ("food and water" → water).
- Tanı betiğinde tüm gruplarda tek hata kodu olduğunda `groupby().apply` biçim hatası.

**Değişmedi**
- v0.1/v0.2 varsayılan davranışı (`strict` + `urgent_consensus`); `strict` doğrulama kuralları birebir aynı.

## 0.2.0 — 2026-10-28
Prompt v0.2 (kanıt zorunlu), `HFChatBackend`, `sampling_eval`, `hf_data`, `scripts/run_devA_pool.py`; 97 test.

## 0.1.1 — 2026-10-28
Kod incelemesi: `urgent_consensus` varsayılanı, prompt injection önlemleri, sınıf listesi kontrolü, τ için parça
kontrolü, duvar saati gecikmesi; 77 test.

## 0.1.0 — 2026-10-28
MockLLM, JSON doğrulama, yönlendirme, güvenli geri dönüş, metrikler, baseline v2 okuyucu; 55 test.
