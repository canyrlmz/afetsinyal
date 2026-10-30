# v0.5 ile v0.4 karşılaştırması — dev-A, aynı 241 mesaj

Çalıştırmalar: `experiments/devA_v04_t4_r2` ve `experiments/devA_v05_t4_r2`. İkisi de Kaggle T4, fp16,
Qwen2.5-1.5B-Instruct `989aa798`, soft şema, `need_evidence`, R1 %2 (78) + R2 (163). Fark yalnızca prompt
(v0.4 `2435782e0cab168c` → v0.5 `09f451fe8cfa9b94`; v0.5 paket commit `acb719d`).

## Çalıştırma
| | v0.4 | v0.5 |
|---|---|---|
| Geçerli JSON | %100 | %100 |
| Ortalama gecikme | 2,45 sn | 2,61 sn |
| Prompt token (ort.) | 531 | 875 |
| Alan tutarsızlığı (urgent_need ↔ sınıf) | %56 | **%19** |
| `evidence_not_in_text` uyarısı | 6 | 24 |
| İnsan incelemesi (`unsupported_urgent`) | 0 | 3 (hepsi acil değil) |

## Sonuç (dev-A tam küme, 3.898 mesaj; destek 134)
| Sistem | R1 | R2 | P | R | F1 |
|---|---|---|---|---|---|
| ML (S0) | — | — | 0,497 | 0,604 | 0,545 |
| v0.4 | %1: +2 TP / +2 FP | — | 0,497 | 0,619 | 0,551 |
| v0.4 | — | −12 TP / −17 FP | 0,515 | 0,515 | 0,515 |
| v0.5 | %1: +4 TP / +6 FP | — | 0,491 | 0,634 | 0,554 |
| v0.5 | %2: +6 TP / +13 FP | — | 0,478 | 0,649 | 0,551 |
| v0.5 | — | −14 TP / **−38 FP** | **0,604** | 0,500 | 0,547 |
| v0.5 | %1 | açık | 0,587 | 0,530 | 0,557 |

**R2 artık ayırt edici:** v0.5'in düşürdüğü 52 mesajın %73'ü ML'in yanlış alarmı (taban oran %50; v0.4'te %59).
Precision 0,497 → 0,604, recall 0,604 → 0,500. F1 değişmiyor ama precision/recall dengesi ayarlanabilir hâle geliyor.
**R1:** v0.4'e göre kapsanan acilleri daha çok buluyor (%1'de 4/5, v0.4'te 2/5), yanlış alarm da artıyor.

## Belirsizlik (eşleştirilmiş bootstrap, 2.000 tekrar, dev-A)
| Sistem | F1 [%95] | ML'e göre fark [%95] | P(fark > 0) |
|---|---|---|---|
| v0.4 R1 %1 | 0,551 [0,483–0,614] | +0,006 [−0,006, +0,022] | 0,78 |
| v0.5 R1 %1 | 0,554 [0,487–0,615] | +0,008 [−0,011, +0,031] | 0,79 |
| v0.5 R2 | 0,547 [0,472–0,619] | +0,001 [−0,043, +0,046] | 0,54 |
| v0.5 R1 %1 + R2 | 0,557 [0,484–0,629] | +0,011 [−0,037, +0,062] | 0,70 |

Hiçbir sistemin ML'e üstünlüğü istatistiksel olarak gösterilemiyor; tüm aralıklar 0'ı içeriyor. Seçim dev-A'ya
bakılarak yapıldığından bu sayılar ayrıca iyimserdir.

## Yorum
- v0.5, v0.4 analizindeki iki sorunu kısmen çözdü: alan tutarsızlığı %56 → %19; R2'de model artık ML'in doğru ve
  yanlış acil kararlarını ayırt ediyor.
- F1'de kazanç yok: R2'de kaybedilen 14 gerçek acil, ayıklanan 38 yanlış alarmın kazancını götürüyor.
  Kaybedilen aciller büyük ölçüde etiket sınırındaki mesajlar (bkz. ANALYSIS_v0.4.md B2).
- 1,5B model + prompt düzeyinde kalan alan dar. Sonraki seçenekler:
  1. **Daha büyük model** (Qwen2.5-7B-Instruct 4-bit veya 3B fp16) + v0.5, aynı 241 mesaj; tutarlılık ve sınır ayrımı
     ölçülür.
  2. **Precision odaklı kullanım:** uygulama yanlış alarmı daha pahalı sayıyorsa v0.5 R2 bir seçenek (P 0,60).
     Bu bir hedef/maliyet kararıdır; dev-A'da seçilip test kümesinde tek sefer doğrulanmalı.
- Test kümesi ve dev-B kullanılmadı.
