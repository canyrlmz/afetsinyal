# Yerel çalışma alanı + bulut GPU planı

Durum: 2026-10-30. Bu belgede **hiçbir ücretli işlem başlatılmadı**, Qwen indirilmedi, deney çalıştırılmadı.

## 1. Yerel çalışma alanı (hazır)

```
D:\HumAID\
  humaid_agent\            kod (git; bu depo)
  results\baseline_v2\     baseline v2 çıktıları — salt okunur öznitelikli; SHA-256: docs/baseline_v2.sha256
  results\...              baseline v1, EDA, hata analizi
  notebooks\, archive\     not defterleri ve orijinal dosyaların kopyaları
  experiments\             deney çıktıları (her deney ayrı klasör)
  cache\                   HF_HOME: HumAID dev parquet'i (Qwen yok)
  .venv\                   Python 3.12.10 (requirements-local.txt)
  COPY_FROM_ONEDRIVE_SHA256.txt   OneDrive'dan kopyanın 216 dosyalık doğrulama listesi
```

- OneDrive klasörü (`C:\Users\can78\OneDrive\Belgeler\humaid`) silinmedi/taşınmadı; 2026-10-30 anlık görüntüsü olarak durur.
  Bundan sonraki çalışma D:\HumAID üzerindedir.
- Oturum başında: `. D:\HumAID\humaid_agent\scripts\env_local.ps1` (yalnızca o oturumun değişkenleri; kalıcı ayar değiştirmez).
- Yerelde doğrulananlar: 151 test (MockLLM/sahte model) geçti; baseline v2 SHA-256 eşleşti; dev-A 3.898 satırın
  tamamında metin SHA-1'i HF dev parquet'i ile doğrulandı. HumAID dev parquet: `QCRI/HumAID-all` revizyon
  `0666e0ecc7da0c14ca5c82cc29a59556172a2fdd`, `default/validation/0000.parquet`,
  SHA-256 `eacbb171c04392afa0096961ae30c87ed013bb08a259cf904d2b2268941c7952`. Train ve test indirilmedi.

## 2. Checkpoint / devam mekanizması (bu sürümde)

- `agent/checkpoint.py`: tüm deney dosyaları geçici dosya → fsync → `os.replace` ile yazılır; kesinti eski dosyayı bozmaz.
- `records.csv`: eski baytlar birebir korunarak eklenir; sütun uyumu, tekil kimlik, yarım son satır kontrol edilir.
  Sorunlu dosyada hiçbir şey silinmez/değiştirilmez, açık hata verilir.
- Kayıtlar **model yüklenmeden önce** doğrulanır; havuz dışı kimlik varsa çalıştırma reddedilir.
- `progress.json`: tamamlanan/toplam, zaman, `records.csv` SHA-256'sı.
- `run_config.json`: `dtype`, `device`, `model_revision`, gerçekte yüklenen `model_commit`, paket sürümleri,
  `started_utc` / `resumed_utc`. Devamda dtype/cihaz/model commit'i değişirse reddedilir; eski (Colab v0.3)
  yapılandırmalarda bu alanlar yoksa geriye dönük uyumlu kabul edilir.
- Yeni bayraklar: `--dtype --device --revision --threads --chunk` (`colab.py run` üzerinden de).
  Varsayılanlar eski davranışla aynı (`float16`, chunk 25). Bulutta `--chunk 10` önerilir.

## 3. Bulut GPU seçenekleri

Gereksinim: Qwen2.5-1.5B fp16 ≈ 3,1 GB ağırlık + küçük KV önbelleği → **≥ 8 GB VRAM yeterli**; tek GPU, ~5 GB disk.
Süre dayanağı: projenin kendi tahmini T4'te 780 mesaj ≈ 40 dk (README; ölçüm değil). Toplu olmayan (batch=1)
greedy üretim bellek bant genişliği ve Python ek yüküyle sınırlıdır; diğer GPU'lar için süreler bu orandan
**kaba tahmindir** — ilk 23 mesajlık duman testi gerçek süreyi verir. Kurulum (paketler + 3 GB model) ~10–15 dk ekler.

| Seçenek | GPU / VRAM | Fiyat (Ekim 2026, 3. taraf kaynaklar) | 780 mesaj tahmini | Tahmini toplam maliyet | Artı | Eksi |
|---|---|---|---|---|---|---|
| **Kaggle Notebooks** | T4 16 GB (veya P100) | Ücretsiz; ~30 GPU saat/hafta (resmî sayı yayımlanmıyor), oturum 9–12 saat | ~40 dk | 0 $ | v0.3'ün koştuğu Colab T4 ile **aynı GPU sınıfı** → en adil karşılaştırma; arka planda "Save & Run All" | Not defteri arayüzü; internet için telefon doğrulaması; kota garanti değil |
| **Modal** (sunucusuz, Python betiği) | T4 / L4 24 GB / A10 24 GB | T4 ≈ 0,59 $/sa, L4 ≈ 0,80 $/sa, A10 ≈ 1,10 $/sa; aylık ~30 $ ücretsiz kredi bildiriliyor | T4 ~40 dk, L4 ~30–40 dk, A10 ~20–30 dk | Kredi içinde ≈ 0 $; kredi yoksa < 1 $ | Not defteri yok, saniye bazlı ücret, kod olarak tekrarlanabilir | Yeni araç (modal CLI); bölge seçimi fiyatı 1,5–1,75× artırabilir |
| **RunPod Pods** | L4 24 GB / RTX 4090 24 GB / A40 48 GB | Community: 4090 ≈ 0,34 $/sa, L4 ≈ 0,39–0,44 $/sa, A40 ≈ 0,35–0,44 $/sa; Secure ≈ 0,44–0,69 $/sa | L4 ~30–40 dk, 4090 ~15–25 dk | ≈ 0,3–0,6 $ (kurulum dahil) | Tam Linux + SSH, kalıcı volume, saniye bazlı | Kart/kredi yükleme gerekir; pod kapatılmazsa ücret sürer |
| **Vast.ai** | RTX 4090 vb. | 4090 ≈ 0,14–0,45 $/sa (pazar yeri) | ~15–25 dk | ≈ 0,2–0,4 $ | En ucuz | Barındırıcı güvenilirliği değişken; güvenlik/erişilebilirlik daha zayıf |
| Lambda Cloud | A10 24 GB | ≈ 0,50–1,10 $/sa (kaynaklar çelişkili) | ~20–30 dk | < 1 $ | Kurumsal, sade | Kapasite çoğu zaman dolu; doğrulanmış güncel fiyat yok |

Fiyatlar üçüncü taraf karşılaştırma sitelerinden derlendi ve bölge/stoğa göre değişir; başlatmadan önce sağlayıcının
kendi fiyat sayfasında doğrulanmalı.

### Öneri
1. **Birincil: Kaggle T4 (ücretsiz).** v0.3 Colab T4'te koştu; v0.4'ü aynı GPU sınıfında, aynı fp16 ile koşmak
   karşılaştırmayı en az bozan seçenek. Maliyet sıfır.
2. **Yedek / betik tabanlı: Modal (ücretsiz kredi) veya RunPod L4.** Kaggle kotası/doğrulaması sorun çıkarırsa.
   Hangi GPU seçilirse seçilsin, **karşılaştırılan tüm prompt sürümleri aynı GPU türünde ve aynı dtype'ta** koşmalı
   (v0.3 metni kurtarılırsa v0.3 de orada yeniden koşulmalı); GPU türü `run_config.json → device`'a yazılır.
3. Model commit'i ilk çalıştırmada `run_config.json → model_commit`'e kaydedilir; sonraki tüm çalıştırmalar
   `--revision <o commit>` ile aynı ağırlıklara sabitlenir.

## 4. Güvenli aktarım tasarımı

**Gönderilen paket (yalnızca bunlar):**
- `humaid_agent/` — belirli bir git commit'i (commit hash'i manifestoya yazılır); `.git` hariç.
- `results/baseline_v2/` — `dev_predictions.csv`, `dev_decision_scores.csv`, `dev_split_A_B.csv` (+ metadata).
- `MANIFEST.sha256` — `scripts/manifest.py make` ile.

**Gönderilmeyen:** test kümesi (hiçbir aşamada indirilmez/yüklenmez — `hf_data` yalnızca dev dosyasını indirir),
model ağırlıkları (bulutta HF'den indirilir), `archive/`, not defterleri, kişisel dosyalar, API anahtarları/token'lar.
HumAID ve Qwen herkese açık olduğu için HF token gerekmez. dev-B satırları baseline v2 dosyalarında bulunur ama kod
(`load_part`) dev-B'yi `allow_devB=True` olmadan okumaz; komutların hiçbiri bu bayrağı açmaz.

**Gönderme:**
1. Yerelde: `python scripts/manifest.py make <paket kökü> --out <paket kökü>/MANIFEST.sha256`.
2. Aktarım (yeni ZIP oluşturmadan klasör olarak):
   - Kaggle: paket klasörü **özel (private) Kaggle Dataset** olarak yüklenir (web arayüzü veya `kaggle datasets create -p`).
   - RunPod/Vast: `scp -r` / `rsync -a` ile SSH üzerinden (anahtar tabanlı giriş; parola yok).
   - Modal: `modal volume put`.
3. Bulutta: `python humaid_agent/scripts/manifest.py verify <kök> <kök>/MANIFEST.sha256` → `DOĞRULANDI`
   değilse çalıştırma yapılmaz. Ardından `scripts/check_data.py` (baseline SHA-256 + dev-A metin SHA-1'i) ve `pytest`.

**Bulutta çalıştırma:**
`source humaid_agent/scripts/env_cloud.sh <kök>` → `pip install -r humaid_agent/requirements-gpu.txt` →
`python humaid_agent/scripts/colab.py run devA_v04_t4 --prompt v0.4 --smoke` (23 mesaj, süre ölçümü) →
onay sonrası tam çalıştırma. Kesintide aynı komut kaldığı yerden devam eder. Kaggle'da çıktı klasörü
`/kaggle/working/experiments` (oturum sonunda "Output" olarak saklanır); RunPod'da kalıcı volume üzerinde.

**Geri alma:**
1. Bulutta, çalıştırma bitince: `manifest.py make experiments/<ad> --out experiments/<ad>/MANIFEST.sha256`.
2. İndirme hedefi: `D:\HumAID\experiments\_incoming\<ad>\` (asla doğrudan mevcut bir deney klasörüne değil).
3. Yerelde `manifest.py verify` → `DOĞRULANDI` ise klasör `experiments\<ad>` olarak yeniden adlandırılır
   (hedef varsa durur; üzerine yazılmaz). `run_config.json` içinde `backend_is_mock=false`, `device`, `model_commit`
   kontrol edilir.
4. Sonuçlar ve manifest git'e değil (`.gitignore: agent_runs/`) experiments klasörüne; özet sayılar raporlara.

**Maliyet güvenliği:** Ücretli sağlayıcıda harcama limiti/ön ödemeli kredi (ör. 5 $) kullanılır; pod iş bitince
durdurulur; hiçbir ücretli kaynak kullanıcının açık onayı olmadan başlatılmaz.

## 5. Uygulanabilir sıra (her adım ayrı onayla)

1. ✅ Yerel çalışma alanı, sanal ortam, cache, experiments, checkpoint, testler (bu commit).
2. Kaggle hesabında telefon doğrulaması + özel dataset olarak paket yükleme (kullanıcı yapar / onaylar).
3. Kaggle'da manifest doğrulama + `check_data.py` + `pytest` (model yok).
4. 23 mesajlık v0.4 duman testi (Qwen indirilir — onay gerekir) → gerçek süre/VRAM.
5. Tam dev-A v0.4 çalıştırması → sonuçların manifestli geri alınması.
6. v0.3 prompt metni Drive'dan bulunursa: `prompt_hash` ile doğrulanıp aynı T4 ortamında yeniden koşulması.

## Kaynaklar (fiyat ve kota)
- RunPod: [northflank.com](https://northflank.com/blog/runpod-gpu-pricing), [computeprices.com](https://computeprices.com/providers/runpod), [gpuperhour.com](https://gpuperhour.com/providers/runpod), [hivenet.com](https://www.hivenet.com/post/runpod-pricing-complete-guide-to-gpu-cloud-costs)
- Kaggle: [gpuperhour.com — Free Cloud GPUs 2026](https://gpuperhour.com/blog/free-cloud-gpus-and-credits), [gmicloud.ai](https://www.gmicloud.ai/en/blog/best-free-gpu-cloud-options-for-ai-startups-and-researchers)
- Vast.ai / Lambda: [tech-insider.org](https://tech-insider.org/runpod-vs-lambda-vs-vast-ai-2026/), [cloudgputracker.com](https://cloudgputracker.com/blog/rtx-4090-cloud-rental-2026/), [dev.to](https://dev.to/abdulrahman_maslmany/cloud-gpu-pricing-guide-2026-runpod-vs-lambda-vs-aws-vs-vastai-29e4)
- Modal: [continuumcode.ai](https://continuumcode.ai/guides/modal-pricing/), [spheron.network](https://www.spheron.network/blog/modal-gpu-pricing-2026-per-second-billing/), [gpuhosted.com](https://gpuhosted.com/en/modal-pricing-guide/)
