# v0.4 R2 kolu (ML'in acil dediği mesajların LLM ile doğrulanması) — dev-A

Çalıştırma: `experiments/devA_v04_t4_r2` (Kaggle T4, fp16, Qwen2.5-1.5B-Instruct `989aa798`, prompt v0.4
`2435782e0cab168c`, soft şema, `need_evidence`; paket commit `2188a46`). R1 %2 (78) + R2 (163) = 241 çağrı,
JSON geçerliliği %100, ortalama 2,45 sn/mesaj.

## Tekrar üretilebilirlik
R1'deki 78 mesaj, tam çalıştırmanın (`devA_v04_t4`) ilk %2'siyle aynı. 78/78'de ham model çıktısı (`llm_raw`)
**birebir aynı**: aynı GPU türü + fp16 + greedy + sabit model commit'i ile çıktılar deterministik.

## R2 sonucu
ML'in acil dediği 163 dev-A mesajı: 81 gerçek acil (ML TP), 82 değil (ML FP).

| Düşürme kuralı (dev-A, keşif) | Düşürülen gerçek acil | Düşürülen yanlış alarm | P | R | F1 |
|---|---|---|---|---|---|
| (R2 yok — ML) | 0 | 0 | 0,497 | 0,604 | **0,545** |
| kayıtlı: `need_evidence` | 12 | 17 | 0,515 | 0,515 | 0,515 |
| `urgent_need=false` | 49 | 71 | 0,744 | 0,239 | 0,362 |
| sınıf ≠ acil ve need_type = none | 9 | 11 | 0,503 | 0,537 | 0,520 |

R1 %1 + R2 (kayıtlı) birlikte de ML'in altında kalır.

**Yorum:** Model, ML'in doğru ve yanlış "acil" kararlarını ayırt edemiyor. Düşürdüğü 29 mesajın %41'i gerçek acil;
R2 havuzunun taban oranı %50. Sınıf alanı da ayırt etmiyor: gerçek acillerin %84'ünü, yanlış alarmların %79'unu
acil sınıfına koyuyor. ML'in yanlış alarmlarının çoğu `rescue_volunteering_or_donation_effort` sınırında
(B2, `ANALYSIS_v0.4.md`); 1,5B model + v0.4 tanımı bu sınırı çözmüyor.

## Sonuç ve öneri
- v0.4 + Qwen2.5-1.5B ile ne R1 (recall kurtarma) ne R2 (precision doğrulama) ML'i anlamlı geçmiyor
  (en iyi: R1 %1, F1 0,551; +0,006, dev-A, iyimser).
- Sonraki adayların önceliği:
  1. **v0.5 prompt:** acil tanımı HumAID sınıf açıklamasıyla birebir; `requests_or_urgent_needs` ile
     `rescue_volunteering_or_donation_effort` sınırını gösteren uydurma kısa örnekler. Önce R1 %2 + R2 (241 mesaj,
     ~15 dk) ile karşılaştırılır.
  2. **Daha büyük model** (Qwen2.5-7B-Instruct 4-bit veya 3B fp16, T4'e sığar): alan tutarlılığı ve sınır ayrımı
     için. Yeni arka uç; tüm karşılaştırılan sürümler aynı modelde yeniden koşulmalı.
- Test kümesi ve dev-B kullanılmadı.
