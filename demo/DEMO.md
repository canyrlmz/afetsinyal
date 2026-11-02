# Afet Yardım — HumAID tez demosu

İki ekranlı yerel bir web uygulaması (Streamlit):

1. **Yardım iste** (vatandaş, telefona göre tasarlandı): kişi ne olduğunu ve nerede olduğunu yazar → sistem
   mesajdan ihtiyacı (Türkçe model) ve konumu (81 il, ~920 ilçe, mahalle / sokak) bulur → haritada gösterir.
   Adres tam bulunamazsa açıkça söyler ("ilçe merkezi gösteriliyor") ve kişiden **haritaya dokunarak** veya iğneyi
   sürükleyerek tam yerini işaretlemesini ister; işaretlenen noktanın adresi ters aramayla yazılır. Güvenli
   bağlamda (bu bilgisayarda localhost veya HTTPS) **"Konumumu bul"** düğmesi GPS'i kullanır. Haritayı
   kullanamayan için il / ilçe seçimi var. Talep gönderilir, **takip kodu** verilir (ör. `TR-4821`).
2. **Koordinasyon merkezi** (yalnızca **yönetici girişiyle**; menüde giriş yapmayana görünmez, adresi doğrudan
   yazan da açamaz): talepler canlı düşer (4 sn'de bir yenilenir, yeni talepte bildirim çıkar);
   Kritik / Yüksek / Normal / İncelenecek renkleriyle harita ve öncelik kartları; her kartta konum, mesaj, önerilen
   birim ve tek dokunuşla durum (Yeni → Yönlendirildi → Ekip yolda → Çözüldü). Aynı mesaj ikinci kez gelirse yeni
   kayıt açılmaz, "2 kişi bildirdi" olarak sayılır.

**Araştırma** menüsünde (yalnızca yönetici): toplu mesaj analizi (ör. sosyal medya akışı, kayıt açmaz), İngilizce
HumAID bulguları ve İngilizce model.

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
Betik bilgisayarın yerel ağ adresini yazar (ör. `http://192.168.1.25:8501`); telefonda bu adresi açın. Windows
güvenlik duvarı ilk seferde izin isteyebilir — **yalnızca "Özel ağlar"** için izin verin. Bu modda uygulama aynı
ağdaki herkese açıktır ve giriş/şifre yoktur; yalnızca güvendiğiniz ağda (ev, kendi telefonunuzun erişim noktası)
çalıştırın, iş bitince Ctrl+C ile kapatın.

## Sunum akışı (5 dk)
1. Koordinasyon merkezi → **Demo → Örnek senaryoyu yükle**: 14 talep haritaya düşer (Hatay, Kahramanmaraş, Malatya…).
   Kritikler (enkaz, sağlık) üstte; "Battalgazi'de kardeşimden haber alamıyorum, enkazda olabilir" → model emin değil
   → **İncelenecek** (insan okuması gerekir).
2. Telefonda (veya ikinci sekmede) **Yardım iste**: ör. "Hatay Defne Sümerler mahallesinde annem diyabet hastası,
   insülini bitti" → konum haritada mahalle düzeyinde, ihtiyaç **Sağlık**, birim **112 Acil Sağlık** → gönder →
   takip kodu.
3. Koordinasyon merkezine dön: birkaç saniye içinde **bildirim** çıkar, talep en üstte. Durumu "Ekip yolda" yap;
   telefonda takip koduyla sorgula.
4. Sınırlar: modelin yanıldığı örnek ("Samandağ sahil yolunda çatlaklar" → yanlışlıkla Lojistik/acil), Türkçe modelin
   bu veride ölçülmediği, eşiklerin kalibre edilmediği.

## Bileşenler
| Dosya | Görev |
|---|---|
| `app.py` | menü; Türkçe modeli açılışta arka planda yükler |
| `app_pages/yardim.py` | vatandaş ekranı (3 adım: yaz → kontrol et → gönderildi) |
| `app_pages/merkez.py` | koordinasyon merkezi (canlı liste, harita, durum) |
| `app_pages/koordinasyon.py` | toplu mesaj analizi (kayıt açmaz) |
| `service.py` | mesaj → ihtiyaç → adres → koordinat → birim → kayıt |
| `tr.py` | Türkçe model + adres çıkarımı (81 il, tüm ilçeler, mahalle/cadde/sokak/bina) |
| `data/ilceler.json` | il → ilçe listesi, OpenStreetMap'ten (ODbL) `scripts/build_ilceler.py` ile üretildi |
| `map_picker.py` | haritada işaretleme + "Konumumu bul" (Streamlit Custom Component v2, Leaflet) |
| `auth.py`, `app_pages/giris.py` | yönetici girişi (PBKDF2, deneme sınırı) |
| `routing.py` | ihtiyaç → öncelik ve birim (aşağıdaki tablo) |
| `store.py` | talepler (SQLite, `D:\HumAID\demo_data\talepler.sqlite`, repo dışında) |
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
