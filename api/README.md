# Afet Yardım API (Faz 0)

Mobil uygulamanın (Faz 1, Expo / React Native) ve yönetici panelinin konuşacağı REST API. Çekirdek mantık
`demo/` modüllerindedir (Türkçe model, adres çıkarımı, yönlendirme, kayıt); Streamlit demosu ile **aynı SQLite
kaydını** paylaşır: API'den gelen talep Koordinasyon merkezinde de görünür (`kaynak = "mobil"`).

## Çalıştırma
```powershell
D:\HumAID\humaid_agent\api\run_api.ps1          # yalnızca bu bilgisayar
D:\HumAID\humaid_agent\api\run_api.ps1 -Ag      # aynı Wi-Fi'deki telefonlar da erişir
```
Etkileşimli belge: http://127.0.0.1:8765/docs (her ucu tarayıcıdan denemek için). Türkçe model açılışta arka planda
~20-30 sn'de yüklenir; bu sürede `/api/v1/saglik` → `model_yukleniyor`, analiz uçları `503` + `Retry-After: 10`.
Bağımlılıklar: `requirements-demo.txt` + `requirements-api.txt` (FastAPI 0.162, httpx 0.28).

## Uçlar
| Yöntem | Yol | Kimlik | Ne yapar |
|---|---|---|---|
| GET | `/api/v1/saglik` | — | `hazir` / `model_yukleniyor` |
| POST | `/api/v1/analiz` | — | mesaj → ihtiyaç, öncelik, birim, adres, koordinat, uyarılar. **Kaydetmez** |
| POST | `/api/v1/talepler` | — | aynısı + kaydeder → `201`, takip kodu (`TR-K7M2QX`) |
| GET | `/api/v1/talepler/{kod}` | — | durum, birim, adres (mesaj metni **dönmez**) |
| POST | `/api/v1/yonetici/giris` | — | kullanıcı adı + şifre → jeton (8 sa) |
| GET | `/api/v1/yonetici/talepler?sadece_acik=true` | Bearer | öncelik sırasıyla tüm talepler |
| PATCH | `/api/v1/yonetici/talepler/{kod}` | Bearer | `{"durum": "Ekip yolda"}` |

### Örnek: talep
```json
POST /api/v1/talepler
{ "mesaj": "Annem diyabet hastası, insülini bitti",
  "konum": { "lat": 36.1889, "lon": 36.1561, "kaynak": "gps" } }
```
`konum` (GPS veya haritada işaretlenen nokta) ve `adres` (`{"il": "Hatay", "ilce": "Defne", "detay": "Sümerler Mah."}`)
isteğe bağlıdır; ikisi de yoksa konum mesajdan çıkarılır. Hiç konum bulunamazsa `/talepler` → `422` ("Konum gerekli")
— uygulama bu durumda kullanıcıdan GPS / harita / il seçimi ister. `/analiz` yanıtındaki `uyarilar`:
`konum_bulunamadi`, `konum_kaba` (yalnızca ilçe/il; kullanıcıdan haritada işaretlemesi istenmeli), `harita_erisilemedi`.

## Güvenlik
- **Yönetici jetonu:** HMAC-SHA256 imzalı, 8 saat geçerli. Anahtar `HUMAID_API_SECRET` ortam değişkeninden ya da ilk
  çalıştırmada üretilen `D:\HumAID\demo_data\api_secret.key` dosyasından (repo dışında). Hesaplar Streamlit
  demosuyla ortak: `scripts/set_admin_password.py`. Silinen kullanıcının jetonu hemen geçersiz olur.
- **İstek sınırı (IP başına, dakikada):** analiz 30, talep 10, durum sorgusu 30, giriş 10 → aşılırsa `429`.
  Girişte ayrıca kullanıcı başına 5 hatalı denemede 60 sn kilit.
- **Takip kodu:** 6 karakter, ~729 milyon olasılık (eski 4 haneli kodlar tahminle bulunabilirdi).
- **Doğrulama:** mesaj 10–600 karakter; koordinat yalnızca Türkiye sınırları içinde; il 81 il listesinden.
- **CORS:** varsayılan kapalı. Web istemcisi gerekirse: `$env:HUMAID_API_CORS = "http://localhost:8081"`.
  (Mobil uygulama CORS'a takılmaz.)
- **Sınır:** HTTPS yok (Faz 4: ters vekil sunucu + sertifika). `-Ag` ile yerel ağa açıldığında trafik şifresizdir;
  yalnızca güvendiğiniz ağda kullanın.

## Testler
`python -m pytest -q tests/test_api.py` — sahte model, sahte adres arayıcı, geçici veritabanı (ağ ve gerçek model yok).
