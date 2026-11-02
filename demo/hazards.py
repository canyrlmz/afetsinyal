"""Afet ve acil durum kataloğu: anahtar kelime → ihtiyaç, ekip, öncelik, kişiye öneriler.

Türkçe ihtiyaç modeli 2023 depremi tweet'leriyle eğitildi; yangın, sel, heyelan, gaz kaçağı, trafik kazası gibi
durumları bilmiyor ("yangın alarmı" → Elektrik tahmin ediyordu). Bu katman kural tabanlıdır ve modeli tamamlar:
mesajda bu durumlardan biri geçerse ilgili ihtiyaç eklenir, talep acil sayılır ve doğru ekibe yönlendirilir.
Vatandaş için tek numara 112'dir (Türkiye'de itfaiye, polis, jandarma, sahil güvenlik, orman ve AFAD ihbarları
112 Acil Çağrı'da birleşti); "ekip" alanı koordinatörün göndereceği birimi gösterir.

Kelimeler Türkçe küçük harfe çevrilmiş metinde, kelime başından aranır (ekler serbest). Çok anlamlı kökler
(sel/selam, çığ/çığlık, kar/kardeş) yalnızca belirli biçimleriyle eşleşir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from tr import tr_lower


@dataclass(frozen=True)
class Hazard:
    need: str              # ekranda görünen ihtiyaç adı (routing.UNITS anahtarı)
    unit: str              # koordinatörün yönlendireceği ekip
    priority: str          # Kritik | Yüksek | Normal
    pattern: str           # Türkçe küçük harfli metinde aranan düzenli ifade
    advice: tuple          # kişiye kısa güvenlik önerileri
    suppresses: tuple = () # bu durum varsa gereksizleşen genel durumlar (orman yangını → yangın)


HAZARDS = [
    Hazard("Yangın", "İtfaiye", "Kritik",
           r"\b(yang[ıi]n|alev|duman (?:[çc][ıi]k|var|gel|y[üu]ksel)|dumanlar|dumandan|yan[ıi]yor|yand[ıi]|"
           r"tutu[şs]tu|itfaiye|patlama|patlad[ıi])",
           ("Hemen dışarı çıkın, asansör kullanmayın.", "Dumanda eğilerek ilerleyin, ağzınızı ıslak bezle kapatın.",
            "Kapalı kapının kolu sıcaksa açmayın.")),
    Hazard("Orman yangını", "Orman yangın ekipleri", "Kritik",
           r"\b(orman yang|ormanda yang|orman(?:l[ıi]k)? alan(?:da)? yang|makilik|ağaçl[ıi]k alan(?:da)? yang)",
           ("Rüzgârın tersi yönünde, yangından uzağa gidin.", "Araçla kaçarken farlarınızı yakın."),
           suppresses=("Yangın",)),
    Hazard("Kurtarma", "AFAD Arama Kurtarma", "Kritik",
           r"\b(enkaz|göçük|göçt[üu]|altında kal|mahsur|ç[öo]kt[üu]|y[ıi]k[ıi]ld[ıi]|ses geliyor|sıkış)",
           ("Enkaz altındaysanız hareketsiz kalın, sesinizi korumak için duvara veya borulara vurun.",
            "Telefonunuzun şarjını idareli kullanın.")),
    Hazard("Deprem hasarı", "AFAD", "Yüksek",
           r"\b(deprem|sars[ıi]nt[ıi]|art[çc][ıi]|binada çatlak|duvar(?:lar)? çatla)",
           ("Hasarlı binaya girmeyin, açık alanda bekleyin.", "Artçı sarsıntılara karşı hazırlıklı olun.")),
    Hazard("Sel / su baskını", "AFAD ve İtfaiye (su baskını)", "Kritik",
           r"(\bsel\b|\bsel(?:de|den|e|le|ler|lerde|lere)\b|su bask[ıi]n|su bast[ıi]|sular yüksel|ta[şs]k[ıi]n|"
           r"dere ta[şs]t[ıi]|ev(?:imiz)?i? su bas|sular[ıi]n i[çc]inde|suyun i[çc]inde mahsur)",
           ("Yüksek bir kata veya çatıya çıkın; akan suya girmeyin.", "Elektrik şalterini kapatın.",
            "Araçla sular içinden geçmeye çalışmayın.")),
    Hazard("Heyelan", "AFAD Arama Kurtarma", "Kritik",
           r"\b(heyelan|toprak kay|toprak kaym|çamur ak|kaya d[üu][şs]|yamaç kay|toprak alt[ıi]nda)",
           ("Kayma bölgesinden yamaca dik yönde uzaklaşın.", "Yeni kaymalara karşı vadi tabanından uzak durun.")),
    Hazard("Çığ", "Jandarma Arama Kurtarma (JAK) ve AFAD", "Kritik",
           r"(\bçığ\b|\bçığ(?:a|da|dan|ın|ı|lar|altında)\b|\bç[ıi]ğ d[üu][şs])",
           ("Çığ altındaysanız ağzınızın önünde hava boşluğu açın.", "Bölgeye yeniden girmeyin.")),
    Hazard("Fırtına / hortum", "AFAD", "Yüksek",
           r"\b(f[ıi]rt[ıi]na|hortum|kas[ıi]rga|[çc]at[ıi] u[çc]tu|a[ğg]a[çc] devril|kuvvetli r[üu]zgar)",
           ("Pencerelerden uzak, binanın iç kısmında kalın.", "Devrilen ağaç ve direklerden uzak durun.")),
    Hazard("Kar / yol kapanması", "Karayolları ve Jandarma", "Yüksek",
           r"\b(tipi|kar(?:da|dan|a)? mahsur|kar ya[ğg][ıi][şs]|kar ya[ğg][ıi]yor|karda kald|yol(?:lar)? kapal|buzlanma|"
           r"kar(?:dan)? dolay[ıi] yol)",
           ("Aracınızdan ayrılmayın; egzozun karla tıkanmadığından emin olun.",
            "Motoru aralıklarla çalıştırıp ısının.")),
    Hazard("Gaz kaçağı", "İtfaiye", "Kritik",
           r"\b(gaz ka[çc]a[ğg]|gaz kokusu|gaz kokuyor|do[ğg]algaz|t[üu]p patla|t[üu]p s[ıi]z)",
           ("Elektrik düğmelerine, çakmağa dokunmayın; telefonla dışarıda konuşun.", "Kapı ve pencereleri açın.",
            "Vanayı kapatıp binayı terk edin.")),
    Hazard("Kimyasal / radyasyon", "AFAD KBRN ve İtfaiye", "Kritik",
           r"\b(kimyasal|zehirli gaz|s[ıi]z[ıi]nt[ıi]|radyasyon|n[üu]kleer|amonyak|klor)",
           ("Rüzgârın tersi yönünde uzaklaşın.", "Kapalı alandaysanız kapı ve pencereleri kapatın.")),
    Hazard("Trafik kazası", "112 Acil Sağlık, Emniyet / Jandarma", "Kritik",
           r"\b(trafik kaza|kaza yapt|kaza oldu|kaza var|ara[çc] devril|[çc]arp[ıi][şs]|ara[çc] takla|otob[üu]s devril)",
           ("Kaza yerini güvenceye alın, yaralıyı zorunlu değilse hareket ettirmeyin.",)),
    Hazard("Boğulma / suda kaza", "Sahil Güvenlik ve 112 Acil Sağlık", "Kritik",
           r"\b(bo[ğg]ul|denize d[üu][şs]|suya d[üu][şs]|g[öo]le d[üu][şs]|tekne bat|gemi bat|ak[ıi]nt[ıi]ya kap[ıi]l)",
           ("Suya girecekseniz yüzebilen bir şey (simit, şişe) atın; kendinizi tehlikeye atmayın.",)),
    Hazard("Maden kazası", "AFAD ve maden arama kurtarma", "Kritik",
           r"\b(maden oca[ğg]|madende|grizu|ocakta mahsur|maden kaza)",
           ("Ocak girişinden uzak durun; yetkililerin yönlendirmesini bekleyin.",), suppresses=("Yangın",)),
    Hazard("Elektrik tehlikesi", "İtfaiye", "Kritik",
           r"\b(elektrik [çc]arp|kablo\w* kop|ak[ıi]m kap|direk devril|tel\w* kopt|kablo\w* yere|kablo\w* sark)",
           ("Kopan kablolara ve ıslak zemine dokunmayın, en az 10 metre uzak durun.",)),
    Hazard("Sağlık", "112 Acil Sağlık", "Kritik",
           r"\b(kalp krizi|bilinci kapal|bay[ıi]ld|nefes alam|kanama|kan kaybed|felç|inme|do[ğg]um ba[şs]la|"
           r"zehirlen|yaral[ıi]|yaraland)",
           ("Yaralıyı zorunlu değilse hareket ettirmeyin, kanamaya temiz bezle bastırın.",)),
    Hazard("Kayıp kişi", "Emniyet / Jandarma", "Yüksek",
           r"\b(kay[ıi]p|kayboldu|kaybolmu[şs]|haber ala?m[ıi]yor|ula[şs]am[ıi]yor|bulam[ıi]yoruz)",
           ("Kişinin adını, yaşını, son görüldüğü yeri ve kıyafetini ekleyin.",)),
    Hazard("Şiddet / güvenlik", "Emniyet / Jandarma", "Kritik",
           r"\b(silah|b[ıi][çc]ak|sald[ıi]r|darp|kavga|tehdit|h[ıi]rs[ıi]z|ya[ğg]ma|gasp|taciz)",
           ("Güvenli bir yere geçin; saldırganla yüzleşmeyin.",)),
]
_COMPILED = [(h, re.compile(h.pattern)) for h in HAZARDS]


def detect(text: str) -> list:
    """Mesajda geçen acil durumlar (katalog sırasıyla)."""
    low = tr_lower(text)
    found = [h for h, rx in _COMPILED if rx.search(low)]
    drop = {s for h in found for s in h.suppresses}
    return [h for h in found if h.need not in drop]


def units() -> dict:
    """routing.UNITS biçiminde: ihtiyaç → (ekip, acil hat, öncelik). Vatandaş için tek hat 112."""
    return {h.need: (h.unit, "112", h.priority) for h in HAZARDS}


def advice(hazards: list, limit: int = 4) -> list:
    """Öneriler, tekrarsız; ilk durumun önerileri önce."""
    out = []
    for h in hazards:
        for a in h.advice:
            if a not in out:
                out.append(a)
    return out[:limit]
