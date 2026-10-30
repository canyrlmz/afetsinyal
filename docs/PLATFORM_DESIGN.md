# AfetSinyal — afet mesajlarında aciliyet tespiti ve koordinasyon platformu (tasarım v0.1)

Çalışma adı: **AfetSinyal** (değiştirilebilir). Tarih: 2026-10-30. Durum: tasarım; kod yazılmadı.

## 1. Amaç ve kapsam
Afet (öncelikle deprem) sonrası gelen mesajları **aciliyetine ve ihtiyaç türüne göre önceliklendirip haritada
gösteren**, koordinatörlere bölge bazlı bildirim gönderen bir web + mobil uygulama.

İki mesaj kaynağı:
1. **Vatandaş bildirimi:** uygulamadan yazılan mesaj + (izinle) GPS konumu.
2. **Geçmiş sosyal medya verisi:** deprem etiketli geçmiş mesajlar "canlı akış" gibi oynatılır (afet anı benzetimi).

Kapsam dışı (bilerek): resmî kurumlara (AFAD, 112) otomatik bildirim; gerçek zamanlı sosyal medya izleme.

## 2. Veri kaynakları — API ve kazıma (scraping) olmadan
X/Twitter'dan izinsiz veri kazımak platform kurallarını ihlal eder ve tez etiği açısından risklidir; kullanılmaz.

| Kaynak | Dil | İçerik | Kullanım | Lisans / not |
|---|---|---|---|---|
| HumAID (QCRI/HumAID-all) | EN | Etiketli afet tweet metinleri; içinde deprem tweet'leri (Ekvador, Meksika, Pakistan vb.) | Geçmiş akış (EN), model eğitimi | Araştırma amaçlı; test kümesi demo akışında kullanılmaz |
| avaapm/deprem ("Tweets Under the Rubble") | TR | 2023 depremi, 1.000 tweet, yardım çağrısı etiketi + adres/şehir/kişi etiketleri | Yalnızca **tweet kimliği** paylaşılmış; metin API olmadan alınamaz → doğrudan kullanılamaz. Etiket şeması tasarıma referans | CC BY-NC-SA 4.0, atıf gerekli |
| deprem-ml/multilabel_earthquake_tweet_intent_bert_base_turkish_cased | TR | Hazır model: 10 ihtiyaç etiketi (Kurtarma, Su, Yemek, Sağlık, Barınma, Giysi, Elektronik, Lojistik, Yağma, Alakasız); macro-F1 0,75 (kendi özel verisinde) | Türkçe ihtiyaç türü sınıflandırma | Apache-2.0 |
| ctoraman/deprem-berturk-binary | TR | Hazır model: "yardım çağrısı mı?" ikili sınıflandırma (2023, ilk 12 saat) | Türkçe aciliyet sinyali | CC BY-NC-SA 4.0 (ticari olmayan; tez için uygun, atıf gerekli) |
| HDX "Türkiye Earthquake (Twitter data)" | — | 2023 için ilçe düzeyinde toplulaştırılmış yardım talebi sayıları | Haritada gerçek veriye dayalı arka plan katmanı | Lisansı indirmeden önce doğrulanacak |
| Sentetik Türkçe senaryo seti | TR | Bizim yazacağımız, açıkça "uydurma" işaretli ~100 mesaj | Türkçe canlı akış demosu ve uçtan uca test | Kendi içeriğimiz |

**Önemli sınır:** Herkese açık, etiketli Türkçe deprem tweet *metni* bulunamadı. Bu yüzden Türkçe modellerin başarısını
kendi verimizle ölçemeyiz; tezde "hazır modeller, model kartındaki sonuçlarla" diye raporlanır. Türkçe değerlendirme
için ileride küçük bir elle etiketlenmiş set (sentetik değil, izinli kaynaktan) gerekir.

## 3. Teknoloji kararları

| Karar | Seçim | Gerekçe |
|---|---|---|
| Mobil + web | **Tek kod tabanı: React + TypeScript web uygulaması, PWA** (telefona "uygulama olarak" yüklenir, çevrimdışı önbellek, push bildirim) | Web ve mobil aynı kod; mağaza onayı gerekmez; hoca telefondan link ile açar. Flutter/Android SDK bu bilgisayarda yok ve C:'de 6 GB boş yer var. Gerekirse sonra Capacitor ile Play Store paketi çıkarılır. |
| Arayüz | Vite + React + TypeScript, Tailwind CSS + shadcn/ui bileşenleri, Türkçe/İngilizce (i18n) | Profesyonel, erişilebilir, koyu/açık tema |
| Harita | MapLibre GL + OpenStreetMap karoları; kümeleme (supercluster) | Ücretsiz, API anahtarı yok |
| Sunucu | **FastAPI (Python)** | Modeller zaten Python; otomatik OpenAPI belgesi |
| Veritabanı | **PostgreSQL 18** (bu bilgisayarda kurulu, çalışıyor) + SQLAlchemy + Alembic göçleri | PostGIS şimdilik yok → enlem/boylam sütunları + sınır kutusu sorguları; PostGIS sonra eklenebilir |
| Gerçek zaman | WebSocket (yeni acil mesaj → panel anında güncellenir) | |
| Bildirim | Web Push (koordinatörün abone olduğu bölgeye yeni yüksek öncelikli mesaj) + panel içi uyarı | Resmî kurumlara gönderim yok |
| Yer bulma | GPS (izinle); metinden yer adı: TR için il/ilçe sözlüğü + Nominatim (OSM) önbellekli | Ücretsiz; sonuç "tahmini konum" olarak işaretlenir |
| Kimlik | Vatandaş: hesapsız (anonim cihaz kimliği); Koordinatör: e-posta + parola (argon2), JWT | Kişisel veri en aza indirilir |
| Kalite | pytest + Playwright (uçtan uca), ruff/eslint, GitHub Actions'a hazır yapı, Docker'sız yerel kurulum | |

## 4. Mimari
```
 ┌──────────── PWA (React) ─────────────┐        ┌──────────────── FastAPI ────────────────┐
 │ Vatandaş: mesaj yaz, konum paylaş     │ HTTPS  │ /reports  POST  → doğrula → sınıflandır  │
 │ Koordinatör: harita, liste, filtre,   │◄──────►│ /feed     GET   → harita/ liste          │
 │   durum güncelle, bölge aboneliği     │  WS    │ /ws       canlı akış                     │
 └───────────────────────────────────────┘        │ /replay   geçmiş veri oynatıcı           │
                                                  │ /auth, /subscriptions, /admin            │
                                                  └──────┬───────────────────────┬───────────┘
                                                         │                       │
                                        ┌────────────────▼──────┐    ┌───────────▼────────────┐
                                        │ Sınıflandırma servisi  │    │ PostgreSQL             │
                                        │ • dil tespiti (TR/EN)  │    │ reports, classifications│
                                        │ • EN: HumAID modeli    │    │ locations, users,       │
                                        │ • TR: yardım çağrısı + │    │ subscriptions, audit    │
                                        │   ihtiyaç türü modelleri│   └─────────────────────────┘
                                        │ • öncelik puanı        │
                                        │ • yer adı → koordinat  │
                                        └────────────────────────┘
```

**Öncelik puanı (0–100):** acil olasılığı/marjı + ihtiyaç türü ağırlığı (Kurtarma > Sağlık > Su/Yemek/Barınma > diğer)
+ aynı bölgede kısa sürede gelen benzer mesaj sayısı (küme yoğunluğu). Ağırlıklar yapılandırma dosyasında; tezde
açıklanır. Her karar "neden" alanıyla (model, skor, öne çıkan kelimeler) saklanır.

## 5. Ekranlar
**Vatandaş (mobil öncelikli):**
1. Ana ekran: kırmızı "Acil yardım bildir" düğmesi + üstte sabit "Hayati tehlike varsa 112'yi arayın" şeridi.
2. Bildirim formu: serbest metin, hızlı seçimler (enkaz altında kişi, yaralı, su, gıda, barınma, ilaç), konum izni / haritadan
   işaretleme, kişi sayısı. Gönderince: alındı onayı + öncelik bilgisi değil, "ekiplere iletildi" mesajı.
3. Gönderdiklerim: durum (alındı / inceleniyor / yönlendirildi / çözüldü).

**Koordinatör (web, masaüstü öncelikli; mobilde de çalışır):**
1. Harita: öncelik renkli kümeler, ihtiyaç türü ikonları, HDX ilçe katmanı (aç/kapa).
2. Öncelik kuyruğu: en acilden sıralı liste; durum değiştirme, not ekleme, atama.
3. Mesaj ayrıntısı: metin, model kararı ve gerekçesi, konum güvenilirliği, benzer mesajlar.
4. Bölge aboneliği: haritada alan çiz → o alandaki yüksek öncelikli mesajlarda push bildirim.
5. Senaryo oynatıcı: geçmiş veri setini seçilen hızda oynat (demo modu).
6. Model ve sistem sayfası: model sürümleri, metrikler, sınırlar (tez için).

## 6. Güvenlik, etik, KVKK
- Konum yalnızca açık izinle; vatandaş hesabı yok; IP adresleri saklanmaz; veriler demo sonunda silinebilir (saklama süresi ayarı).
- Kötüye kullanım: hız sınırı, tekrar mesaj tespiti, koordinatör "sahte/spam" işareti.
- Model kararları **öneri**dir; durum değişikliğini yalnızca insan yapar. Arayüzde açık uyarı.
- Lisanslar: CC BY-NC-SA modeller ticari olmayan kullanım + atıf; "Hakkında" sayfasında kaynaklar.
- Geçmiş tweet'ler demoda kullanıcı adı ve bağlantılar maskelenerek gösterilir.

## 7. Aşamalar ve kabul ölçütleri

| Aşama | Teslim | Kabul ölçütü |
|---|---|---|
| **0. İskelet** | `platform/` deposu: backend + web + ortak tipler; PostgreSQL şeması ve göçler; geliştirme betikleri | `run_dev.ps1` ile API + web açılıyor; testler yeşil |
| **1. Sınıflandırma servisi** | EN (HumAID) + TR (hazır modeller) + dil tespiti + öncelik puanı + yer adı | Birim testleri; EN modeli baseline v2 ile birebir; TR modelleri model kartı sürümüne sabitli |
| **2. Koordinatör paneli** | Harita, kuyruk, ayrıntı, durum, canlı güncelleme, senaryo oynatıcı | 500 mesajlık oynatmada harita akıcı; Playwright testleri |
| **3. Vatandaş PWA** | Bildirim formu, konum, durum takibi, telefona yükleme | Android Chrome'da yüklenip çalışıyor; çevrimdışıyken taslak saklanıyor |
| **4. Bildirimler** | Bölge aboneliği + Web Push | Abone olunan bölgeye düşen yüksek öncelikli mesajda bildirim |
| **5. Cila ve tez** | TR/EN arayüz, tema, erişilebilirlik, "Hakkında/Model" sayfası, kullanım kılavuzu, demo videosu | Hoca sunumu senaryosu baştan sona hatasız |

Her aşama ayrı commit/etiket; her aşamadan sonra size gösterim ve onay.

## 8. Açık sorular
1. Proje adı (AfetSinyal öneri).
2. Hocaya gösterimde internetten erişim gerekecek mi? (Gerekirse ücretsiz barındırma — ayrı onayla.)
3. Türkçe değerlendirme için küçük bir elle etiketleme yapmaya zamanınız var mı? (Tezde Türkçe sonuç raporlamak için.)

## Kaynaklar
- Toraman vd., "Tweets Under the Rubble", arXiv:2302.13403 — https://github.com/avaapm/deprem
- https://huggingface.co/deprem-ml/multilabel_earthquake_tweet_intent_bert_base_turkish_cased
- https://huggingface.co/ctoraman/deprem-berturk-binary
- https://data.humdata.org/dataset/turkiye-earthquake-feb-2023
- Alam vd., HumAID (2021) — https://huggingface.co/datasets/QCRI/HumAID-all
