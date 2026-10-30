# Model büyüklüğü: Qwen2.5-1.5B (fp16) ve Qwen2.5-7B (4bit NF4) — dev-A, aynı 241 mesaj

Tüm çalıştırmalar Kaggle T4, greedy, soft şema, `need_evidence`, R1 %2 (78) + R2 (163).
1,5B: `989aa798`, fp16 (paket `2188a46` / `acb719d`). 7B: `a09a3545`, bitsandbytes NF4 + fp16 hesaplama (paket `5bc3e69`;
torch 2.11.0+cu128, transformers 4.57.6, bitsandbytes 0.50.2, accelerate 1.15.0).
Çalıştırmalar: `experiments/devA_v04_t4_r2`, `devA_v05_t4_r2`, `devA_v04_t4_7b_r2`, `devA_v05_t4_7b_r2`.

## Çalıştırma özellikleri
| | 1,5B v0.4 | 1,5B v0.5 | 7B v0.4 | 7B v0.5 |
|---|---|---|---|---|
| Geçerli JSON | %100 | %100 | %100 | %100 |
| Alan tutarsızlığı | %56 | %19 | %12 | **%0** |
| Gecikme (ort.) | 2,45 sn | 2,61 sn | 4,11 sn | 4,29 sn |
| R1 %2: +TP / +FP | 3 / 6 | 6 / 13 | 4 / 16 | 4 / 9 |
| R2: düşürülen gerçek acil / yanlış alarm | 12 / 17 | 14 / 38 | 19 / 34 | 28 / 54 |

## Sonuç (dev-A tam küme; destek 134; ML: P 0,497 R 0,604 F1 0,545)
Eşleştirilmiş bootstrap (2.000 tekrar), ML'e göre F1 farkı:

| Sistem | P | R | F1 | Fark [%95] |
|---|---|---|---|---|
| 1,5B v0.5 R1 %1 | 0,491 | 0,634 | 0,554 | +0,008 [−0,011, +0,031] |
| 1,5B v0.5 R1 %1 + R2 | 0,587 | 0,530 | **0,557** | +0,011 [−0,037, +0,062] |
| 7B v0.4 R1 %1 | 0,475 | 0,627 | 0,540 | −0,005 [−0,024, +0,016] |
| 7B v0.4 R2 | 0,564 | 0,463 | 0,508 | −0,037 [−0,092, +0,010] |
| 7B v0.5 R1 %2 | 0,483 | 0,634 | 0,548 | +0,003 [−0,018, +0,025] |
| 7B v0.5 R2 | **0,654** | 0,396 | 0,493 | −0,052 [−0,122, +0,011] |

## Yorum
- 7B, biçim ve tutarlılıkta açıkça daha iyi (v0.5'te alan tutarsızlığı %0), ama **etiketle uyumda daha iyi değil.**
  R2'de daha agresif düşürüyor; düşürdüklerinin yanlış alarm oranı (%66) 1,5B v0.5'ten (%73) düşük.
  En yüksek precision (0,654) 7B v0.5 R2'de, ancak recall 0,396'ya iniyor.
- Hiçbir model × prompt × kol birleşimi ML'i istatistiksel olarak geçmiyor; tüm aralıklar 0'ı içeriyor.
- **Modeller arası uzlaşı etiket sınırına işaret ediyor:** R2'de dört çalıştırmanın üçü veya dördü tarafından düşürülen
  36 mesajın 28'i ML'in yanlış alarmı, 8'i gerçek acil. Dördünün birden düşürdüğü 4 gerçek acil, büyük olasılıkla
  `requests_or_urgent_needs` / `rescue_volunteering_or_donation_effort` sınırındaki tartışmalı etiketler.
  Bu, sınırın modelden çok etiket tanımı/tutarlılığı sorunu olduğu yönündeki B1–B2 bulgusunu destekliyor.
  (Uzlaşıya dayalı bir düşürme kuralı dev-A'da seçilmiş olacağından burada önerilmiyor.)
- Bu kurulumda (yönlendirme + tek mesajlık LLM kararı) LLM'in F1 katkısı ölçülebilir değil. Sonraki adım bir araştırma
  kararıdır: (a) bir yapılandırmayı dondurup test kümesinde tek sefer raporlamak, (b) sınırdaki mesajların etiket
  tutarlılığını elle incelemek, (c) ML tabanını güçlendirmek veya hedefi precision odaklı tanımlamak.
- Test kümesi ve dev-B kullanılmadı.
