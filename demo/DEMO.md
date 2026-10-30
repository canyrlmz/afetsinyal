# HumAID tez demosu

Yerel bir web sayfası: İngilizce bir afet mesajı yazılır ya da yapıştırılır; model 10 HumAID sınıfından birini seçer,
mesajın "acil ihtiyaç" olup olmadığını, sınıf skorlarını ve karara en çok katkı yapan kelimeleri gösterir.
GPU, internet ve LLM gerekmez; mesajlar bilgisayardan çıkmaz.

## Başlatma
PowerShell'de:
```powershell
D:\HumAID\humaid_agent\demo\run_demo.ps1
```
Tarayıcıda `http://localhost:8501` açılır (açılmazsa adresi elle yazın). Kapatmak için PowerShell penceresinde Ctrl+C.

## Sekmeler
- **Tek mesaj:** örnek düğmeleri (uydurma mesajlar) veya kendi mesajınız → sınıf, acil uyarısı, acil marjı, kelime
  katkıları, sınıf skorları grafiği.
- **Toplu deneme:** her satıra bir mesaj → tablo (en fazla 200 satır).
- **Araştırma bulguları:** LLM ikinci görüş deneylerinin özeti (dev-A, bootstrap güven aralıklarıyla).

## Model
`D:\HumAID\models\baseline_v2\model.joblib` — `scripts/train_baseline_model.py` ile HumAID train (53.531 tweet)
üzerinde yeniden eğitildi; 7.793 dev tahmininin tamamı baseline v2 ile birebir aynı, karar skoru farkı ≤ 4,4e-16.
Yüklenirken SHA-256 özeti `model_info.json` ile doğrulanır. Test kümesi bu adımda indirilmedi; kenar çubuğundaki test
sonuçları aynı yapılandırmanın baseline v1'deki tek seferlik değerlendirmesidir.

## Hocaya gösterirken önerilen akış (5 dk)
1. "Acil ihtiyaç" ve "Gönüllü yardımı" örnekleri: iki yakın sınıfın ayrımı; kelime katkıları.
2. "Mahsur kalanlar": acil marjı küçük (+0,6) → modelin kararsız olduğu bölge; LLM denemelerinin hedeflediği alan.
3. Kendi yazacağınız bir mesaj (ör. bir bölgede ilaç ihtiyacı).
4. "Araştırma bulguları": LLM ikinci görüşünün F1'i anlamlı artırmadığı ve etiket sınırı bulgusu.

## Sınırlar
Yalnızca İngilizce afet tweet'leri; dev'de acil F1 0,565, acil recall 0,636 (acil mesajların ~üçte biri kaçar).
Araştırma demosudur; gerçek bir afette tek başına karar aracı değildir.
