"""Türkçe afet mesajları: hazır ihtiyaç modeli + Türkçe adres (il / ilçe / mahalle / sokak / bina) çıkarımı.

Model: deprem-ml/multilabel_earthquake_tweet_intent_bert_base_turkish_cased (Apache-2.0; dbmdz/bert-base-turkish-cased
üzerinde 2023 depremi tweet'leriyle eğitilmiş, çok etiketli). Model kartındaki F1 0,75 kendi özel verilerindedir;
bizim elimizde etiketli Türkçe veri olmadığından başarısı burada ölçülmedi. Yalnızca yerel CPU'da çalışır.

Adres çıkarımı kural tabanlıdır: il ve deprem bölgesindeki 11 ilin ilçeleri gömülü listeyle, mahalle / cadde / sokak /
bina kalıp eşlemesiyle bulunur. Koordinat, OpenStreetMap'te en ayrıntılı bulunan düzeyden (mahalle → ilçe → il) alınır.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from predictor import Prediction

TR_MODEL_REPO = "deprem-ml/multilabel_earthquake_tweet_intent_bert_base_turkish_cased"
TR_MODEL_REV = "51070bd67ae08c7a933df9996c28e6bd99716e42"
TR_MODEL_SHA256 = "1581c622dfa7c3e98bcb82a245e2eba7cba77e73134a7ff16a2f3ede2fbe41d7"   # pytorch_model.bin
TR_MODEL_DIR = os.environ.get("HUMAID_TR_MODEL_DIR", os.path.join(
    os.environ.get("HF_HOME") or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "cache"),
    "hub", "models--" + TR_MODEL_REPO.replace("/", "--"), "snapshots", TR_MODEL_REV))

# Model etiketi → ekranda gösterilen ad
NEED_TR = {"Kurtarma": "Kurtarma", "Saglik": "Sağlık", "Su": "Su", "Yemek": "Gıda", "Barinma": "Barınma",
           "Giysi": "Giysi", "Elektronik": "Elektrik / iletişim", "Lojistik": "Lojistik", "Yagma": "Güvenlik (yağma)"}
LABELS_TR_MODEL = {**{k: v for k, v in NEED_TR.items()}, "Alakasiz": "Yardım talebi değil"}
PRIORITY = ["Kurtarma", "Saglik", "Su", "Yemek", "Barinma", "Giysi", "Elektronik", "Yagma", "Lojistik"]
URGENT_THRESHOLD = 0.5                   # bir ihtiyaç etiketinin olasılığı ≥ 0,5 ise mesaj acil
TR_REVIEW_MARGIN = 0.35                  # acil değil ama en yüksek ihtiyaç olasılığı > 0,15 → insan incelemesi


def tr_lower(s: str) -> str:
    """Türkçe küçük harf; uzunluğu korur (konumlar özgün metinle eşleşsin diye). Şapkalı harfler düzleştirilir."""
    return (s.replace("I", "ı").replace("İ", "i").lower()
            .replace("â", "a").replace("î", "i").replace("û", "u"))


# ---- model ----------------------------------------------------------------------------------------------------------
class TurkishPredictor:
    def __init__(self, model_dir: str = TR_MODEL_DIR):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        from agent.checkpoint import sha256_file
        weights = os.path.join(model_dir, "pytorch_model.bin")
        if not os.path.exists(weights):
            raise FileNotFoundError(f"Türkçe model bulunamadı: {model_dir}")
        if sha256_file(weights) != TR_MODEL_SHA256:
            raise RuntimeError(f"Türkçe model dosyasının SHA-256 özeti beklenenle uyuşmuyor: {weights}")
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_dir).eval()
        self.labels = [self.model.config.id2label[i] for i in range(self.model.config.num_labels)]

    def probs(self, texts: list, batch_size: int = 32) -> list:
        """Her mesaj için {etiket: olasılık} (sigmoid; çok etiketli)."""
        out = []
        with self.torch.no_grad():
            for k in range(0, len(texts), batch_size):
                enc = self.tok(texts[k:k + batch_size], truncation=True, max_length=128, padding=True,
                               return_tensors="pt")
                for row in self.torch.sigmoid(self.model(**enc).logits).tolist():
                    out.append(dict(zip(self.labels, row)))
        return out


def to_prediction(probs: dict) -> Prediction:
    """Model olasılıklarını rapor katmanının beklediği Prediction'a çevirir.
    urgent_margin = en yüksek ihtiyaç olasılığı − 0,5 (>0 ise acil); label = öncelikli en olası ihtiyaç."""
    needs = {k: v for k, v in probs.items() if k in NEED_TR}
    best = max(needs.values(), default=0.0)
    urgent = [k for k in PRIORITY if needs.get(k, 0.0) >= URGENT_THRESHOLD]
    label = urgent[0] if urgent else ("Alakasiz" if best < URGENT_THRESHOLD else max(needs, key=needs.get))
    return Prediction(label=label, is_urgent=bool(urgent), urgent_margin=best - URGENT_THRESHOLD, scores=probs,
                      top_words=[])


def needs_from_prediction(p: Prediction, floor: float = 0.3) -> list:
    """Ekranda gösterilecek ihtiyaçlar, öncelik sırasıyla. Acil değilse en olası ihtiyaç (incelemede ipucu olsun)."""
    found = [NEED_TR[k] for k in PRIORITY if p.scores.get(k, 0.0) >= floor]
    if not found and not p.is_urgent:
        k = max(PRIORITY, key=lambda k: p.scores.get(k, 0.0))
        if p.scores.get(k, 0.0) > 0.1:
            found = [NEED_TR[k]]
    return found


# ---- adres ----------------------------------------------------------------------------------------------------------
ILLER = ["Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Amasya", "Ankara", "Antalya", "Artvin", "Aydın", "Balıkesir",
         "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa", "Çanakkale", "Çankırı", "Çorum", "Denizli",
         "Diyarbakır", "Edirne", "Elazığ", "Erzincan", "Erzurum", "Eskişehir", "Gaziantep", "Giresun", "Gümüşhane",
         "Hakkari", "Hatay", "Isparta", "Mersin", "İstanbul", "İzmir", "Kars", "Kastamonu", "Kayseri", "Kırklareli",
         "Kırşehir", "Kocaeli", "Konya", "Kütahya", "Malatya", "Manisa", "Kahramanmaraş", "Mardin", "Muğla", "Muş",
         "Nevşehir", "Niğde", "Ordu", "Rize", "Sakarya", "Samsun", "Siirt", "Sinop", "Sivas", "Tekirdağ", "Tokat",
         "Trabzon", "Tunceli", "Şanlıurfa", "Uşak", "Van", "Yozgat", "Zonguldak", "Aksaray", "Bayburt", "Karaman",
         "Kırıkkale", "Batman", "Şırnak", "Bartın", "Ardahan", "Iğdır", "Yalova", "Karabük", "Kilis", "Osmaniye",
         "Düzce"]
# 6 Şubat 2023 depreminden etkilenen 11 ilin ilçeleri ("Merkez" hariç)
ILCELER = {
    "Hatay": ["Altınözü", "Antakya", "Arsuz", "Belen", "Defne", "Dörtyol", "Erzin", "Hassa", "İskenderun", "Kırıkhan",
              "Kumlu", "Payas", "Reyhanlı", "Samandağ", "Yayladağı"],
    "Kahramanmaraş": ["Afşin", "Andırın", "Çağlayancerit", "Dulkadiroğlu", "Ekinözü", "Elbistan", "Göksun", "Nurhak",
                      "Onikişubat", "Pazarcık", "Türkoğlu"],
    "Adıyaman": ["Besni", "Çelikhan", "Gerger", "Gölbaşı", "Kahta", "Samsat", "Sincik", "Tut"],
    "Malatya": ["Akçadağ", "Arapgir", "Arguvan", "Battalgazi", "Darende", "Doğanşehir", "Doğanyol", "Hekimhan", "Kale",
                "Kuluncak", "Pütürge", "Yazıhan", "Yeşilyurt"],
    "Gaziantep": ["Araban", "İslahiye", "Karkamış", "Nizip", "Nurdağı", "Oğuzeli", "Şahinbey", "Şehitkamil",
                  "Yavuzeli"],
    "Osmaniye": ["Bahçe", "Düziçi", "Hasanbeyli", "Kadirli", "Sumbas", "Toprakkale"],
    "Adana": ["Aladağ", "Ceyhan", "Çukurova", "Feke", "İmamoğlu", "Karaisalı", "Karataş", "Kozan", "Pozantı",
              "Saimbeyli", "Sarıçam", "Seyhan", "Tufanbeyli", "Yumurtalık", "Yüreğir"],
    "Diyarbakır": ["Bağlar", "Bismil", "Çermik", "Çınar", "Çüngüş", "Dicle", "Eğil", "Ergani", "Hani", "Hazro",
                   "Kayapınar", "Kocaköy", "Kulp", "Lice", "Silvan", "Sur", "Yenişehir"],
    "Elazığ": ["Ağın", "Alacakaya", "Arıcak", "Baskil", "Karakoçan", "Keban", "Kovancılar", "Maden", "Palu", "Sivrice"],
    "Kilis": ["Elbeyli", "Musabeyli", "Polateli"],
    "Şanlıurfa": ["Akçakale", "Birecik", "Bozova", "Ceylanpınar", "Eyyübiye", "Halfeti", "Haliliye", "Harran", "Hilvan",
                  "Karaköprü", "Siverek", "Suruç", "Viranşehir"],
}
# Tüm Türkiye: OpenStreetMap'ten üretilmiş il → ilçe listesi (scripts/build_ilceler.py, ODbL). Yoksa yalnızca
# yukarıdaki deprem bölgesi listesi kullanılır.
_ILCE_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ilceler.json")
if os.path.exists(_ILCE_JSON):
    import json as _json
    with open(_ILCE_JSON, encoding="utf-8") as _f:
        for _il, _cs in _json.load(_f)["iller"].items():
            ILCELER[_il] = sorted(set(ILCELER.get(_il, [])) | set(_cs))
ILCE_ILS = {}                                   # aynı adlı ilçe birden çok ilde olabilir (Yenice, Gölbaşı, Kale …)
for _il, _cs in ILCELER.items():
    for _c in _cs:
        if _il not in ILCE_ILS.setdefault(tr_lower(_c), []):      # "Kahta" / "Kâhta" aynı ilçe
            ILCE_ILS[tr_lower(_c)].append(_il)
# Kişi adı olarak da çok kullanılan ilçe adları: başka bir yer adı varsa o tercih edilir
PERSON_LIKE = {"fatih", "selçuk", "gülnar", "evren", "ulaş", "kartal", "eflani", "ceyhan", "hilvan", "kenan",
               "erdemli", "mustafakemalpaşa", "emirdağ", "orhangazi", "orhaneli", "yunus", "kemalpaşa", "kozan"}
ILCE_IL = {k: v[0] for k, v in ILCE_ILS.items()}
ILCE_NAME = {tr_lower(c): c for cs in ILCELER.values() for c in cs}
IL_NAME = {tr_lower(il): il for il in ILLER}
IL_NAME["maraş"] = "Kahramanmaraş"; IL_NAME["urfa"] = "Şanlıurfa"; IL_NAME["antep"] = "Gaziantep"
# Günlük dilde / kişi adı olarak da geçen yer adları: yalnızca büyük harfle başlıyorsa yer adı sayılır
AMBIGUOUS = {"hani", "tut", "kale", "bahçe", "sur", "maden", "kumlu", "kulp", "lice", "ordu", "tokat", "aydın", "van",
             "muş", "belen", "araban", "eğil", "çınar", "dicle", "kars", "hassa", "bolu", "rize", "palu", "ağın",
             "bodrum", "perşembe", "çarşamba", "pazar", "of", "saray", "bor", "kemer", "kaş", "aralık", "evren", "ılıca",
             "kiraz", "hamur", "kavak", "kumru", "çan", "ulus", "kangal", "ulaş", "termal", "karasu", "elmalı",
             "fındıklı", "kulu", "yenice", "tuzla", "kartal", "adalar", "akdeniz", "konak", "menemen", "çeşme",
             "avcılar", "yenimahalle", "bala", "çay", "merkez", "fatih", "selçuk", "gülnar", "mut", "tire", "buca",
             "esenler", "beykoz", "kazan", "derinkuyu", "ova", "güney", "eşme", "yalvaç", "uzunköprü", "sarayönü"}
# Yer adlarına gelen yaygın ekler (Antakya'da, ANTAKYAYA, İskenderunun, Hatay'dan …)
SUFFIXES = {"", "da", "de", "ta", "te", "dan", "den", "tan", "ten", "a", "e", "ya", "ye", "ı", "i", "u", "ü", "yı",
            "yi", "yu", "yü", "ın", "in", "un", "ün", "nın", "nin", "nun", "nün", "na", "ne", "nda", "nde", "ndan",
            "nden", "lı", "li", "lu", "lü", "daki", "deki", "taki", "teki", "daydı", "deydi", "taydı", "teydi",
            "dayız", "deyiz", "tayız", "teyiz", "dayım", "deyim", "tayım", "teyim", "daymış", "deymiş", "ya", "yken",
            "dayken", "deyken", "nda", "nde", "lılar", "liler", "luyuz", "lıyız", "liyiz"}

# OpenStreetMap sonuç türleri (Nominatim addresstype): düzeye uymayan sonuç (istasyon, durak, dükkân …) kabul edilmez
MAHALLE_KINDS = frozenset({"suburb", "quarter", "neighbourhood", "city_district", "village", "hamlet", "residential",
                           "isolated_dwelling", "croft"})
ILCE_KINDS = frozenset({"town", "city", "county", "district", "municipality", "city_district", "village", "suburb",
                        "borough"})
ROAD_KINDS = frozenset({"road"})
# Semt adayı olamayacak sık kelimeler (aday yine de haritada semt/mahalle türünde bulunursa kullanılır)
_NOT_SEMT = {"merkez", "merkezde", "merkezi", "il", "ilçe", "ilçesi", "ilçesinde", "kardan", "yüzünden", "dolayı",
             "yollar", "yol", "yolu", "acil", "yardım", "su", "yemek", "gıda", "ihtiyaç", "lazım", "var", "yok", "çok",
             "bir", "iki", "üç", "kişi", "enkaz", "deprem", "sel", "kar", "için", "gibi", "şu", "an", "şimdi", "hemen",
             "lütfen", "bizim", "annem", "babam", "evimiz", "ev", "bina", "binada", "bölgesi", "köyü", "köyünde",
             "mahalle", "mahallesi", "mahallesinde", "mahalesi", "mah", "mh", "sokak", "sokağı", "sokakta", "sok",
             "cadde", "caddesi", "caddesinde", "cad", "apartmanı", "apartman", "apt", "sitesi", "blok", "no"}

# Semt adayından atılan ekler (uzundan kısaya): bulunma/ayrılma ve "-daki", "-dayım" gibi biçimler
_SEMT_SUFFIXES = ("daymış", "deymiş", "dayız", "deyiz", "dayım", "deyim", "taydı", "teydi", "daydı", "deydi",
                  "daki", "deki", "taki", "teki", "dan", "den", "tan", "ten", "da", "de", "ta", "te")

_W = r"[a-zçğıöşü0-9]+"
# Ad kısmı en fazla iki kelime; ikinci (öndeki) kelime yalnızca özgün metinde büyük harfle başlıyorsa alınır
_ADDR = {
    "mahalle": re.compile(rf"\b((?:{_W}\s+)?{_W})\s+(mahallesi|mahalesi|mah\b\.?|mh\b\.?)"),
    "cadde": re.compile(rf"\b((?:{_W}\s+)?{_W})\s+(caddesi|cad\b\.?|cd\b\.?)"),
    "sokak": re.compile(rf"\b(\d+)\s*\.?\s*(sokak|sokağı|sok\b\.?|sk\b\.?)|\b((?:{_W}\s+)?{_W})\s+(sokak|sokağı|sok\b\.?|sk\b\.?)"),
    "bina": re.compile(rf"\b((?:{_W}\s+)?{_W})\s+(apartmanı|apartman|apt\b\.?|sitesi)"),
}
_STOP = {"ve", "ile", "de", "da", "bu", "şu", "o", "bir", "lütfen", "acil", "yardım", "enkaz", "altında", "ki", "no",
         "numara", "sokak", "cadde", "mahalle", "kat", "blok", "ev", "evi", "bina", "binası", "yanı", "karşısı"}


def _name(text: str, low: str, start: int, end: int, places: set) -> str:
    """Eşleşen ad kısmını özgün metinden alır; dolgu kelimelerini atar. Öndeki kelimeyi yalnızca büyük harfle
    başlıyor ve il/ilçe adı değilse tutar ("Fevzi Çakmak" evet; "kardeşim Cumhuriyet", "Antakya Cumhuriyet" hayır).
    Son kelime ilçe adı olabilir (Yeşilyurt Mahallesi)."""
    lw, ow = low[start:end].split(), text[start:end].split()
    keep = []
    for i, (l, o) in enumerate(zip(lw, ow)):
        l = l.strip("'.,")
        last = i == len(lw) - 1
        if l in _STOP or (not last and (l in places or not o[:1].isupper())):
            keep = []
            continue
        keep.append(o.strip("'.,"))
    return _title(tr_lower(" ".join(keep))) if keep else ""


@dataclass
class Address:
    """Mesajdan çıkarılan adres. queries() OpenStreetMap sorgularını üretir."""
    il: str = ""
    ilce: str = ""
    mahalle: str = ""
    cadde: str = ""
    sokak: str = ""
    bina: str = ""
    semt: str = ""                               # il/ilçe adından hemen sonra gelen kelime ("ankara ulus") — aday;
                                                 # haritada semt/mahalle olarak bulunursa kullanılır, etikette yok
    komsu_ilce: str = ""                         # mesajdaki ile değil başka ile bağlı ilçe ("kastamonu ılgaz":
    komsu_il: str = ""                           # Ilgaz → Çankırı); yakınsa kullanılır (service.locate)

    def __bool__(self):
        return bool(self.il or self.ilce)            # şehri belli olmayan sokak/mahalle haritaya konamaz

    @property
    def label(self) -> str:
        parts = [f"{self.mahalle} Mah." if self.mahalle else "", f"{self.cadde} Cad." if self.cadde else "",
                 (self.sokak if self.sokak.endswith("Sokak") else f"{self.sokak} Sk.") if self.sokak else "",
                 self.bina]
        city = " / ".join(x for x in (self.ilce, self.il) if x)
        return ", ".join([p for p in parts if p] + ([city] if city else []))

    def queries(self) -> list:
        """Nominatim sorguları, en ayrıntılıdan en genele: [(sorgu, düzey, kabul edilen türler, featureType)].
        OSM'de mahalleler bazen "X Mahallesi", bazen yalnızca "X" adıyla kayıtlı olduğundan ikisi de denenir. Tür
        kontrolü şart: "Karabük Mahallesi, Karabük" ilk sonuç olarak tren istasyonu döndürür. İl düzeyinde
        featureType=city ile şehir merkezi istenir; yoksa il sınırının geometrik ortası (çoğu zaman kırsal) gelir."""
        city = ", ".join(x for x in (self.ilce, self.il) if x)
        q = []
        street = (f"{self.cadde} Caddesi" if self.cadde else
                  (self.sokak if self.sokak.endswith("Sokak") else f"{self.sokak} Sokak") if self.sokak else "")
        if street and self.mahalle and city:
            q.append((f"{street}, {self.mahalle} Mahallesi, {city}", "sokak", ROAD_KINDS, ""))
        if self.mahalle and city:
            q.append((f"{self.mahalle} Mahallesi, {city}", "mahalle", MAHALLE_KINDS, ""))
            q.append((f"{self.mahalle}, {city}", "mahalle", MAHALLE_KINDS, ""))
        if self.semt and city and not self.mahalle:
            q.append((f"{self.semt}, {city}", "semt", MAHALLE_KINDS, ""))
        if self.komsu_ilce and not self.ilce:
            q.append((f"{self.komsu_ilce}, {self.komsu_il}", "komsu", ILCE_KINDS, ""))
        if self.ilce:
            q.append((city, "ilçe", ILCE_KINDS, ""))
        if self.il:
            q.append((self.il, "il", None, "city"))
            q.append((self.il, "il", None, ""))
        return q


def _title(s: str) -> str:
    return " ".join(w[:1].replace("i", "İ").replace("ı", "I").upper() + w[1:] for w in s.split())


def extract_address(text: str) -> Address:
    low = tr_lower(text)
    a = Address()
    ils, ilces = [], []
    toks = list(re.finditer(r"[a-zçğıöşü]+", low))
    matched = {}                                    # kelime sırası → tanınan il/ilçe adları
    weak = []                                       # büyük harf şartını karşılamayan ilçe adayları
    for i, m in enumerate(toks):
        tok, orig = m.group(0), text[m.start():m.end()]
        for table, bucket in ((IL_NAME, ils), (ILCE_NAME, ilces)):
            for n in range(len(tok), 1, -1):
                stem, suf = tok[:n], tok[n:]
                if stem in table and suf in SUFFIXES:
                    if stem in AMBIGUOUS and not orig[:1].isupper():
                        if table is ILCE_NAME:
                            weak.append((i, table[stem]))      # küçük harfli çok anlamlı ilçe ("kaş"): il tutarsa al
                        break
                    if table[stem] not in bucket:
                        bucket.append(table[stem])
                    matched.setdefault(i, set()).add(table[stem])
                    break
    # "antalya kaş": il yazılmışsa ve kelime o ilin ilçesiyse günlük dildeki anlamı (kaş, tut, bahçe …) değil yerdir
    for i, c in weak:
        if set(ILCE_ILS[tr_lower(c)]) & set(ils) and c not in ilces:
            ilces.append(c)
            matched.setdefault(i, set()).add(c)
    if ilces:
        cands = [(c, il) for c in ilces for il in ILCE_ILS[tr_lower(c)]]
        if ils:                                     # il yazılmışsa o ilin ilçesi
            hit = next(((c, il) for c, il in cands if il in ils), None)
            a.ilce, a.il = hit if hit else ("", ils[0])
            if not hit:                             # başka ilin ilçesi: yakınsa kullanılmak üzere sakla
                other = next(((c, il) for c, il in cands if len(ILCE_ILS[tr_lower(c)]) == 1), None)
                if other:
                    a.komsu_ilce, a.komsu_il = other
        else:                                       # il yok: adı tek bir ilde geçen, kişi adı olmayan ilçe tercih edilir
            uniq = sorted((c for c in ilces if len(ILCE_ILS[tr_lower(c)]) == 1),
                          key=lambda c: tr_lower(c) in PERSON_LIKE)
            a.ilce = (uniq or ilces)[0]
            a.il = ILCE_IL[tr_lower(a.ilce)] if uniq else ""      # "Yenice" tek başına: il belirsiz
    elif ils:
        a.il = ils[0]
    # Semt adayı: seçilen il/ilçe adından hemen sonra gelen, sık kelime olmayan ilk kelime ("ankara ulus"). Başka
    # ilin ilçesi olduğu için elenen ad da aday olabilir ("Ankara Ulus'ta": Ulus, Bartın'ın ilçesi ama semttir).
    used = {i for i, names in matched.items() if names & {a.il, a.ilce} - {""}}
    for i in sorted(used):
        if i + 1 < len(toks) and i + 1 not in used:
            w = toks[i + 1].group(0)
            follows = low[toks[i].end():toks[i + 1].start()]
            if len(w) >= 3 and w not in _NOT_SEMT and w not in _STOP and "," not in follows and "." not in follows:
                # "ulusta", "kızılaydan" → kesme işareti olmadan yazılan bulunma/ayrılma ekini at
                stem = next((w[:-len(s)] for s in _SEMT_SUFFIXES if w.endswith(s) and len(w) - len(s) >= 3), w)
                a.semt = _title(stem)
                break
    places = set(IL_NAME) | set(ILCE_NAME)
    for kind, rx in _ADDR.items():
        m = rx.search(low)
        if not m:
            continue
        if kind == "sokak" and m.group(1):
            a.sokak = f"{m.group(1)}. Sokak"
            continue
        g = 3 if kind == "sokak" else 1
        name = _name(text, low, m.start(g), m.end(g), places)
        if not name:
            continue
        if kind == "bina":
            name += " Sitesi" if m.group(2).startswith("site") else " Apt."
        setattr(a, kind, name)
    if a.mahalle and tr_lower(a.mahalle) == tr_lower(a.il):
        a.mahalle = ""      # "Karabük mahallesi" (il Karabük) → şehrin kendisi; ilçe adlı mahalleler (Yeşilyurt) kalır
    if a.semt and (a.mahalle or a.cadde or a.sokak or a.bina):
        a.semt = ""         # daha ayrıntılı adres varsa semt adayına gerek yok
    return a
