# Afet Yardım — HumAID tez demosu

İki ayrı ekran, tek kayıt:

1. **Vatandaş ekranı — AfetSinyal uygulaması** (`mobile/`, telefonda Expo Go ile, bilgisayarda webde
   `localhost:8081`): kişi ne olduğunu ve nerede olduğunu yazar → API (`api/`, port 8765) ihtiyacı (Türkçe model) ve
   konumu bulur → talep kaydedilir, takip kodu verilir. **Taleplerim** ekranında durum ve koordinasyon merkeziyle
   yazışma görünür. Ayrıntı: `mobile/README.md`.
2. **Koordinasyon Merkezi — bu site** (Streamlit, port 8501, yalnızca görevliler): açılınca yalnızca görevli girişi
   görünür; vatandaş menüsü yoktur. Girişten sonra:
   - **Koordinasyon merkezi**: olaylar canlı düşer (5 sn'de bir, yeni ihbar ve mesajda bildirim); en yeni üstte
     (istenirse önceliğe göre); aynı yerdeki aynı olayın ihbarları tek olayda birleşir; harita ve **yoğunluk
     haritası** (yangın, sel, kaza, kurtarma…); olay ayrıntısında durum, **gönderenle yazışma**, iç notlar ve işlem
     geçmişi; tablo, CSV ve **zaman analizi**.
   - **Mesaj akışı taraması**: sosyal medya akışı gibi toplu mesajları sınıflandırır (kayıt açmaz).
   - **Yönetim**: sistem durumu, görevliler, örnek senaryo, araştırma sayfalarını menüde gösterme.

`app_pages/yardim.py` eski Streamlit vatandaş formudur; menüde yoktur (vatandaş ekranı artık uygulamadadır).

## Yönetici hesabı
İlk kullanımdan önce bir hesap oluşturun (şifre ekranda görünmez; yalnızca PBKDF2 özeti
`D:\HumAID\demo_data\yoneticiler.toml` dosyasına yazılır, repo dışında):
```powershell
D:\HumAID\.venv\Scripts\python.exe D:\HumAID\humaid_agent\scripts\set_admin_password.py
```
Aynı komut şifre değiştirir; `--sil kullanici_adi` hesabı siler. 5 dakikada 5 hatalı denemede giriş 60 sn kilitlenir.
Gerçek bir dağıtımda bunun yerine kurumun kimlik sağlayıcısıyla (OIDC) giriş kullanılmalıdır.

## Başlatma
Bu bilgisayarda (yalnızca bu bilgisayardan erişilir):
```powershell
D:\HumAID\humaid_agent\demo\run_demo.ps1
```
Telefondan da denemek için (aynı Wi-Fi ağı): `run_mobil.ps1` — aşağıya bakın. İlk açılışta Türkçe model arka planda
~20-30 sn'de yüklenir; sunumdan önce uygulamayı bir kez açın.

### Telefondan erişim (aynı Wi-Fi)
```powershell
D:\HumAID\humaid_agent\demo\run_mobil.ps1
```
Betik bilgisayarın yerel ağ adresini yazar (ör. `http://192.168.1.25:8501`); koordinasyon merkezini tabletten /
telefondan bu adresle açabilirsiniz (görevli girişi gerekir). Windows güvenlik duvarı ilk seferde izin isteyebilir —
**yalnızca "Özel ağlar"** için izin verin. Yalnızca güvendiğiniz ağda çalıştırın, iş bitince Ctrl+C ile kapatın.

### İnternetten erişim (başka şehirdeki telefon, hoca)
Ücretsiz Cloudflare tüneli (hesap gerekmez). `D:\HumAID\tools\cloudflared.exe` gerekir
([GitHub sürümleri](https://github.com/cloudflare/cloudflared/releases), `cloudflared-windows-amd64.exe`).
```powershell
D:\HumAID\humaid_agent\scripts\run_internet.ps1          # -Derle: uygulamanın web sürümünü yeniden derler
```
İki link yazar: **Uygulama** (vatandaş; telefonda linke tıklanır, kurulum gerekmez, HTTPS olduğu için GPS ve mikrofon
çalışır) ve **Koordinasyon merkezi** (görevli girişi). Uygulamanın web sürümünü API aynı adresten sunar
(`HUMAID_WEB_DIR`). Bilgisayar açık kaldıkça çalışır; adresler her başlatışta değişir. Panel internete açıldığı için
güçlü şifre kullanın ve başkalarına süper yönetici değil **görevli** hesabı verin.

## Sunum akışı (5 dk)
1. Koordinasyon merkezine giriş → **Yönetim → Örnek senaryoyu yükle**: 14 talep haritaya düşer (Hatay, Kahramanmaraş, Malatya…).
   Kritikler (enkaz, sağlık) üstte; "Battalgazi'de kardeşimden haber alamıyorum, enkazda olabilir" → model emin değil
   → **İncelenecek** (insan okuması gerekir).
2. Telefonda **AfetSinyal** uygulamasında: ör. "Hatay Defne Sümerler mahallesinde annem diyabet hastası,
   insülini bitti" → konum haritada mahalle düzeyinde, ihtiyaç **Sağlık**, birim **112 Acil Sağlık** → gönder →
   takip kodu.
3. Koordinasyon merkezine dön: birkaç saniye içinde **bildirim** çıkar, talep en üstte. Durumu "Ekip yolda" yap,
   **Yazışma**'dan gönderene soru sor; telefonda **Taleplerim**'de durum ve mesaj görünür, oradan yanıtla.
4. Sınırlar: modelin yanıldığı örnek ("Samandağ sahil yolunda çatlaklar" → yanlışlıkla Lojistik/acil), Türkçe modelin
   bu veride ölçülmediği, eşiklerin kalibre edilmediği.

## Bileşenler
| Dosya | Görev |
|---|---|
| `app.py` | menü (girişten önce yalnızca giriş sayfası); Türkçe modeli açılışta arka planda yükler |
| `app_pages/merkez.py` | koordinasyon merkezi (olaylar, harita, yoğunluk, yazışma, zaman analizi) |
| `app_pages/koordinasyon.py` | mesaj akışı taraması (kayıt açmaz) |
| `app_pages/yonetim.py` | sistem durumu, görevliler, örnek senaryo |
| `app_pages/yardim.py` | eski Streamlit vatandaş formu (menüde yok) |
| `service.py` | mesaj → ihtiyaç → adres → koordinat → birim → kayıt |
| `tr.py` | Türkçe model + adres çıkarımı (81 il, tüm ilçeler, mahalle/cadde/sokak/bina) |
| `data/ilceler.json` | il → ilçe listesi, OpenStreetMap'ten (ODbL) `scripts/build_ilceler.py` ile üretildi |
| `map_picker.py` | haritada işaretleme + "Konumumu bul" (Streamlit Custom Component v2, Leaflet) |
| `auth.py`, `app_pages/giris.py` | görevli girişi (PBKDF2, deneme sınırı) |
| `routing.py` | ihtiyaç → öncelik ve birim (aşağıdaki tablo) |
| `store.py` | talepler, olay gruplama, yazışma, işlem geçmişi (SQLite, `D:\HumAID\demo_data\talepler.sqlite`, repo dışında) |
| `geocode.py` | OpenStreetMap Nominatim (önbellekli, 1 istek/sn) |
| `leaflet_map.py` | harita (Leaflet + OSM karoları; mesajlar düz metin olarak basılır) |

### Yönlendirme kuralları (`routing.py`, demo)
| İhtiyaç | Birim | Öncelik |
|---|---|---|
| Kurtarma (enkaz, mahsur) | AFAD Arama Kurtarma | Kritik |
| Sağlık | 112 Acil Sağlık | Kritik |
| Güvenlik (yağma) | Emniyet / Jandarma | Yüksek |
| Su, Gıda | Kızılay | Yüksek |
| Barınma | AFAD Barınma | Yüksek |
| Giysi | Kızılay | Normal |
| Elektrik / iletişim, Lojistik | AFAD Lojistik | Normal |
| Model emin değil / ihtiyaç yok | Koordinasyon merkezi (insan incelemesi) | İncelenecek |

Birden çok ihtiyaç varsa en yüksek öncelikli birim birincil, diğerleri "ayrıca" olarak gösterilir. **Hiçbir kuruma
gerçek bildirim gönderilmez**; birimler yöneticinin ekranında öneri olarak görünür.

## Türkçe model
`deprem-ml/multilabel_earthquake_tweet_intent_bert_base_turkish_cased` (Apache-2.0; 2023 depreminde Afet Harita
gönüllü ekibinin modeli), sürüm `51070bd`, `pytorch_model.bin` SHA-256 `1581c622…41d7` (yüklenirken doğrulanır).
Yer: `D:\HumAID\cache\hub\models--deprem-ml--…\snapshots\51070bd…` (yalnızca çıkarım dosyaları, ~443 MB; depodaki
`optimizer.pt` indirilmedi). Çok etiketli: Kurtarma, Sağlık, Su, Gıda, Barınma, Giysi, Elektrik/iletişim, Lojistik,
Güvenlik (yağma), Yardım talebi değil. Bir ihtiyacın olasılığı ≥ 0,5 ise **acil**; değilse ve en yüksek ihtiyaç
olasılığı > 0,15 ise **incelenecek** (demo eşikleri, kalibre edilmedi). Model kartındaki F1 0,75 yazarların özel
verisindedir; elimizde etiketli Türkçe veri olmadığından bu demoda başarısı **ölçülmedi**.

## Gizlilik ve ağ
- Sınıflandırma bu bilgisayarda (CPU) yapılır. Talepler yalnızca yerel SQLite dosyasında tutulur; Koordinasyon
  merkezi → Demo → "Tüm talepleri sil" ile temizlenir.
- OpenStreetMap Nominatim'e yalnızca **adres** gider (ör. "Sümerler Mahallesi, Defne, Hatay"), mesaj metni gitmez;
  sonuçlar `D:\HumAID\cache\geocode_nominatim.json` dosyasında önbelleğe alınır.
- Harita karoları (OpenStreetMap), Leaflet (unpkg, SRI özetiyle) ve yazı tipi (Google Fonts) internetten yüklenir.

## İngilizce model (Araştırma)
`D:\HumAID\models\baseline_v2\model.joblib` — `scripts/train_baseline_model.py` ile HumAID train (53.531 tweet)
üzerinde yeniden eğitildi; 7.793 dev tahmininin tamamı baseline v2 ile birebir aynı, karar skoru farkı ≤ 4,4e-16.
Yüklenirken SHA-256 özeti `model_info.json` ile doğrulanır. Dev'de acil F1 0,565, acil recall 0,636.

## Sınırlar
Araştırma demosudur; gerçek bir afette tek başına karar aracı değildir. Konum çıkarımı kural tabanlıdır; aynı adlı
ilçelerde (Yenice, Gölbaşı …) il yazılmadıysa il tahmin edilmez, kullanıcı haritada işaretler. "Konumumu bul"
(GPS) yalnızca güvenli bağlamda çalışır: bu bilgisayarda `localhost` evet; telefondan yerel ağ adresiyle (HTTP)
açıldığında tarayıcı izin vermez, düğme gizlenir ve haritaya dokunarak işaretleme kullanılır. Sokak düzeyinde
OpenStreetMap benzer adlı başka bir sokak döndürürse sonuç kullanılmaz, mahalleye düşülür.
