# Prompt sürüm geçmişi

| Sürüm | Nerede | Önerilen şema / kural | Değişiklik | Gerçek model sonucu |
|---|---|---|---|---|
| v0.1 | `agent/prompt.py` (`build_prompt`) | strict / urgent_consensus | İlk taslak; 10 sınıf + urgent_need | — |
| v0.2 | `agent/prompt.py` (`build_prompt_v2`) | strict / urgent_consensus | Önce acil kararı; birebir kanıt (`urgent_evidence`) zorunlu; "emin değilsen false" | — |
| strict (kullanıcı) | kullanıcının Colab'ı | — | Gevşek prompt'a göre yanlış alarmı azalttı (dev-A 97 negatif: 44 → 23) | dev-B dengeli: recall 28/43, yanlış alarm 82/300 (dev-B artık incelenmiş sayılır) |
| v0.3 | kullanıcının Colab'ı — **metin bu depoda yok** | (kayıtlı: urgent_consensus, strict) | JSON boolean düzeltmesi | dev-A %20 havuz (780): geçerli %90,26; eklenen TP 0, FP 0 |
| v0.4 | `agent/prompt.py` (`build_prompt_v4`) | soft / need_evidence | v0.2 anlamı korunur; need_type tek kelime ve listeden, konum yalnızca birebir ya da null, kanıt 3–12 kelime birebir, gerekçe ≤ 20 kelime, tek satır JSON | Kaggle T4 fp16, Qwen 1.5B `989aa798`: dev-A %20 (780) geçerli %100, +6 TP / +24 FP, F1 0,545→0,532; R2 F1 0,515 (bkz. docs/ANALYSIS_v0.4*.md) |
| v0.5 | `agent/prompt.py` (`build_prompt_v5`) | soft / need_evidence | Acil tanımı HumAID'e hizalandı (bildirilen ihtiyaç da sayılır); bağış/gönüllü sınırı tanımlandı; urgent_need ⇔ sınıf; 6 uydurma örnek (dev'de birebir yok) | Kaggle T4 fp16, Qwen 1.5B `989aa798`, dev-A R1 %2 + R2 (241): tutarsızlık %19 (v0.4 %56); R2 P 0,604 / R 0,500; en iyi F1 0,557 (R1 %1+R2), ML'e fark CI 0'ı içeriyor (docs/ANALYSIS_v0.5.md) |

v0.3 metnini bu depoya eklemek için kullanıcının Colab'daki `agent/prompt.py` dosyası gereklidir.
Her çalıştırmanın `run_config.json` dosyası prompt hash'ini içerir; aynı sürüm adı farklı metinle kullanılırsa hash farkı görünür.
