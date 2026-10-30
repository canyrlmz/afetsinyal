# Değişiklik günlüğü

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
