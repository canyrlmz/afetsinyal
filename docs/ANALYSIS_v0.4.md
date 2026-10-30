# v0.4 dev-A hata analizi

Çalıştırma: `experiments/devA_v04_t4` (Kaggle T4, fp16, Qwen2.5-1.5B-Instruct `989aa798`, prompt v0.4 `2435782e0cab168c`,
soft şema, `need_evidence`). Havuz: ML'in acil demediği dev-A mesajlarından marjı en yüksek 780 (%20 bütçe).
Analiz kayıtlı çıktılar üzerinde yapıldı (`scripts/analyze_run.py`); yeni model çağrısı yok. Tablolar ve metinli
inceleme dosyası: `D:\HumAID\results\agent_error_analysis\devA_v04_t4_<zaman>\` (yerel; tweet metinleri git'e girmez).

**Uyarı:** dev-A geliştirme kümesidir. Aşağıdaki gözlemlere bakarak seçilecek prompt/kural için dev-A sayıları
iyimser olur; bağımsız değerlendirme yalnızca dondurulmuş yapılandırmayla test kümesinde yapılır.

## 1. Sayılar

| Grup | n |
|---|---|
| Doğru eklenen acil (TP) | 6 |
| Kaçırılan acil (FN) | 32 (+1 insan incelemesinde) |
| Yanlış alarm (FP) | 24 (+2 insan incelemesinde) |
| Doğru red (TN) | 715 |

Modelin iki alanı ayrı ayrı (780 mesaj):

| | urgent_need=false | urgent_need=true |
|---|---|---|
| gerçek acil (39) | 32 (bunların 22'sinde sınıf=acil) | 7 |
| acil değil (741) | 715 (bunların 225'inde sınıf=acil) | 26 |

## 2. Bulgular

**B1 — Prompt'un "acil" tanımı ile HumAID etiket tanımı uyuşmuyor (ana neden).**
v0.4 prompt'u "somut, şu anki ihtiyacı olmayan bağış/gönüllü kampanyaları" için `false` istiyor. HumAID ise
`requests_or_urgent_needs` sınıfına "gıda, su, giysi, para, tıbbi malzeme veya kan gibi acil ihtiyaç ya da malzeme
bildirimlerini" de koyuyor. Kaçırılan 32 mesajın büyük kısmı tam bu türden: kan bağışı çağrıları, toplama noktası
duyuruları, "X bölgesi Y'ye ihtiyaç duyuyor" bildirimleri, gönüllü çağrıları, su/benzin kıtlığı haberleri.
Model prompt'a uyarak bunlara `false` diyor; etiket ise acil.

**B2 — Tersine, yanlış alarmların bir kısmı etiket sınırı belirsizliği.**
24 yanlış alarmın 13'ünün gerçek etiketi `rescue_volunteering_or_donation_effort`. Aralarında ilk okumada acil
görünen mesajlar var (mahsur kalan kişi, su basan huzurevi, "malzemeye ihtiyacımız var" diyen yardım uçuşu).
ML de en çok bu iki sınıfı karıştırıyor: kaçırılan 39 gerçek acilin 17'sini ML `rescue_volunteering...` olarak
tahmin etmiş. Bu sınır hem insan etiketinde hem modelde belirsiz; tek başına prompt ile tamamen çözülmesi beklenmemeli.

**B3 — 1,5B model `urgent_need` alanında kendi gerekçesiyle çelişiyor.**
Kaçırılan acillerin 21'inde `need_type` doluydu (gıda 7, tıbbi 3, su 2, para 1, diğer 8) ve gerekçe ihtiyaçtan
söz ediyordu ("kan bağışı gerekiyor", "gıda için iletişim numaraları"), ama `urgent_need=false`. Alanlar arası
tutarsızlık 252 çıktıda (%32) var.

**B4 — Gevşek sinyaller F1'i düşürüyor.** Kayıtlı çıktılarla yeniden puanlama (dev-A, keşif amaçlı):

| Sinyal | %2 bütçe | %5 | %20 |
|---|---|---|---|
| `urgent_need` | +3 TP / +6 FP → F1 0,549 | +6/+12 → 0,552 | +7/+26 → 0,533 |
| `need_type ≠ none` | +9/+42 → 0,517 | +17/+95 → 0,479 | +28/+324 → 0,336 |
| sınıf = acil | +9/+44 → 0,514 | +18/+86 → 0,494 | +29/+246 → 0,385 |
| sınıf = acil ve `need_type ≠ none` | +8/+39 → 0,517 | +16/+74 → 0,501 | +26/+221 → 0,393 |

ML tek başına F1 0,545. Recall'ü artıran her gevşetme precision'ı daha hızlı düşürüyor; en iyi sonuç hâlâ dar
`urgent_need` + küçük bütçe ve kazanç ihmal edilebilir (≤ +0,007).

**B5 — Bütçe %5'in ötesinde israf.** Marj dilimine göre gerçek acil oranı: ilk %2'de 11/78 (%14), %2–5'te 12/117,
%5–10'da 10/195, %10–20'de 6/390 (%1,5). Son dilimde (390 mesaj) hiç acil yakalanmadı.

**B6 — Asıl darboğaz precision.** ML'in kendi precision'ı 0,497 (82 yanlış alarm). Yönlendirilen havuzda acil oranı
%5 olduğundan LLM'in eklediği her işaretin F1'i artırması için yaklaşık %50'nin üzerinde isabet gerekir; v0.4'ün
`urgent_need` isabeti 7/33 (%21).

## 3. v0.5 için öneriler (öncelik sırasıyla; her biri ayrı onayla)

1. **R2 kolu — ML'in acil dediği 163 dev-A mesajını LLM'le doğrulamak** (`--include_r2`, mevcut kodda var).
   Hedef: ML'in 82 yanlış alarmının bir kısmını düşürüp precision'ı artırmak. B6'ya göre en büyük kazanç alanı burası.
   Maliyet: T4'te ~6–7 dk.
2. **Tanımı HumAID'e hizalamak:** prompt'taki acil tanımına HumAID'in kendi sınıf açıklamasını (gıda, su, giysi,
   para, tıbbi malzeme, kan ihtiyacı/bildirimi) birebir koymak; "bağış kampanyası → false" kuralını, "belirli bir
   ihtiyaç adı geçiyorsa true" ile değiştirmek. B1'i hedefler; B2 nedeniyle FP artışı beklenir, ölçülmeli.
3. **Bütçeyi %5 ile sınırlamak** (B5): aynı kota ile daha çok prompt sürümü denenebilir.
4. **Az örnekli (few-shot) gösterim:** iki sınıfın sınırını gösteren 4–6 kısa, uydurma (dev/test'ten alınmamış) örnek.
5. **Model büyüklüğü:** B3 1,5B modelin alan tutarlılığı sınırını gösteriyor. Qwen2.5-3B/7B T4'e sığar
   (7B için 4-bit gerekir); daha yavaş ve karşılaştırma için yeni bir arka uç demektir — ancak 1–4 yetmezse.

Seçim kuralı: v0.5 adayları dev-A'da (≤ %5 bütçe) karşılaştırılır; seçilen yapılandırma dondurulur; dev-B ikincil
kontrol; test kümesi en sonda tek sefer.
