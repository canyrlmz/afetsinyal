# Afet Yardım — mobil uygulama (Faz 1)

Vatandaşın yardım talebi gönderdiği iOS / Android uygulaması (Expo SDK 58, React Native 0.88, Expo Router).
Arka uç: `../api` (FastAPI). Talepler Streamlit demosundaki **Koordinasyon merkezine** düşer.

## Akış
1. **Yardım isteyin** — mesaj yazılır ("Elbistan'da kar yağıyor, çadır ve battaniye lazım"); 112 düğmesi telefonla arar.
2. **Bilgileri kontrol edin** — API mesajdan ihtiyacı ve konumu bulur. Konum kaba ise (yalnızca ilçe/il) bunu açıkça
   söyler; kişi **"Konumumu kullan (GPS)"** ile konumunu paylaşır ya da **haritaya dokunarak / iğneyi sürükleyerek**
   işaretler (adres ters aramayla yazılır). Harita kullanılamıyorsa il / ilçe listesi. İhtiyaç, öncelik ve
   yönlendirilecek birim gösterilir.
3. **Talebiniz alındı** — takip kodu (`TR-TMZDEZ`), birim, beklerken yapılacaklar.
4. **Taleplerim** — bu telefondan gönderilen talepler ve güncel durumları (kod not etmek gerekmez); kodla sorgu;
   sunucu adresi ayarı.

## Telefonda açma (Expo Go)
1. Telefona **Expo Go** uygulamasını kurun (App Store / Google Play). Telefon ve bilgisayar **aynı Wi-Fi**'de olmalı.
2. Bilgisayarda:
   ```powershell
   D:\HumAID\humaid_agent\mobile\run_telefon.ps1
   ```
   Ayrı bir pencerede API açılır (Türkçe model ~10-30 sn'de yüklenir); bu pencerede QR kod çıkar.
3. Android: Expo Go içinden QR'ı okutun. iPhone: kamera uygulamasıyla okutun.

Uygulama API adresini kendisi bulur (QR'daki bilgisayar IP'si + 8765). Gerekirse: Taleplerim → Sunucu ayarı.
Telefonda GPS çalışır (uygulama yerel bir uygulama olduğu için web sürümündeki HTTPS kısıtı yoktur); ilk kullanımda
konum izni istenir.

## Bilgisayarda web önizlemesi
```powershell
$env:HUMAID_API_CORS = "http://localhost:8081"; D:\HumAID\humaid_agent\api\run_api.ps1     # 1. pencere
cd D:\HumAID\humaid_agent\mobile; npx expo start --web                                       # 2. pencere
```
Web'de harita iframe ile, telefonda WebView ile açılır (ikisi de Leaflet + OpenStreetMap, API anahtarı gerekmez).

## Geliştirme
```powershell
npx tsc --noEmit      # tip kontrolü
npx expo lint         # lint
npx expo install <paket>   # paket eklerken her zaman bu (SDK uyumlu sürüm)
```
| Dosya | Görev |
|---|---|
| `src/app/_layout.tsx` | gezinme (Stack), başlıklar |
| `src/app/index.tsx`, `kontrol.tsx`, `tamam.tsx`, `taleplerim.tsx` | ekranlar |
| `src/lib/api.ts` | API istemcisi, hata mesajları, adres bulma |
| `src/lib/draft.tsx` | ekranlar arası taslak talep |
| `src/lib/saved.ts` | bu telefondaki talep kodları (AsyncStorage) |
| `src/components/MapPicker.tsx` / `.web.tsx` | haritada işaretleme (WebView / iframe) |
| `src/components/ui.tsx`, `styles.ts` | büyük, erişilebilir düğme / kart / uyarı |

## Sınırlar (sonraki fazlar)
- İnternet yokken bekletip sonra gönderme, SMS yedeği, bildirimler, çok dil: Faz 2–3.
- Mağaza yayını (EAS Build) ve HTTPS sunucu: Faz 4. Şu an yalnızca Expo Go ile, aynı ağda çalışır.
- Bu ortamda yalnızca **web önizlemesinde** denendi; gerçek telefonda (Expo Go) henüz denenmedi.
