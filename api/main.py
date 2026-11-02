"""Afet Yardım REST API (v1). Çalıştırma:  api\\run_api.ps1   ·   Belgeler: http://127.0.0.1:8765/docs

Vatandaş uçları (girişsiz, IP başına sınırlı):
  POST /api/v1/analiz            mesaj (+ isteğe bağlı GPS/harita noktası, il/ilçe) → ihtiyaç, konum, birim; kaydetmez
  POST /api/v1/talepler          aynısı + kaydeder → takip kodu
  POST /api/v1/talepler/durumlar birden çok takip kodunun durumu tek istekte (Taleplerim ekranı)
  GET  /api/v1/talepler/{kod}    takip koduyla durum + koordinasyon merkeziyle yazışma (talep metni dönmez)
  POST /api/v1/talepler/{kod}/mesajlar   koordinasyon merkezine yanıt yaz
  DELETE /api/v1/talepler/{kod}/telefon  geri aranma numarasını sil
  (POST /talepler: "sos": true → SOS düğmesi, konumsuz da kabul; "telefon" → ekipler geri arayabilir;
   "ses" → base64 sesli mesaj (≤ 60 sn), konumsuz da kabul; "dil" → tr | en | ar, otomatik bilgiler bu dilde)
  GET  /api/v1/yonetici/talepler/{kod}/ses   sesli mesaj dosyası (yönetici)
Yönetici uçları (Bearer jeton):
  POST  /api/v1/yonetici/giris               kullanıcı adı + şifre → jeton (8 sa)
  GET   /api/v1/yonetici/talepler            tüm talepler (açık / tümü)
  PATCH /api/v1/yonetici/talepler/{kod}      durum güncelle
  GET/POST /api/v1/yonetici/talepler/{kod}/mesajlar   gönderenle yazışma
Çekirdek mantık demo/ modüllerindedir (tr, service, routing, store, auth, geocode); Streamlit demosu da aynılarını
kullanır, ikisi aynı SQLite kaydını paylaşır.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import re
import sys
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (os.path.join(ROOT, "demo"), ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from api.security import RateLimiter, load_secret, make_token, read_token, TOKEN_TTL  # noqa: E402
from auth import Throttle, check_login, load_users  # noqa: E402
from routing import PRIORITY_ORDER  # noqa: E402
from service import (Analysis, analyze, apply_device_location, apply_pin, change_status, make_sos,  # noqa: E402
                     make_voice, parse_sms, sms_reply, submit)
from store import Store, Talep  # noqa: E402
from tr import ILLER, Address, extract_address  # noqa: E402

API_VERSION = "0.1.0"
LIMITS = {"analiz": (30, 60), "talep": (10, 60), "sorgu": (30, 60), "giris": (10, 60),   # (istek, sn) / IP
          "mesaj": (10, 60), "cihaz": (5, 3600)}                                                              # talep / cihaz / saat
CIHAZ_RE = re.compile(r"[0-9a-f]{16,64}")
TELEFON_RE = re.compile(r"\+?\d{10,15}")
VOICE_MAX = 1_500_000                                   # bayt (60 sn AAC ~ 0,5 MB; pay bırakıldı)
VOICE_MIME = {"m4a": "audio/mp4", "webm": "audio/webm", "wav": "audio/wav", "mp3": "audio/mpeg",
              "caf": "audio/x-caf"}


# ---- bağımlılıklar --------------------------------------------------------------------------------------------------
@dataclass
class Core:
    """Model, adres arayıcı, kayıt ve kullanıcılar. Testlerde sahteleriyle değiştirilir."""
    probs: Callable[[list], list]                      # mesajlar → [{etiket: olasılık}]
    geocoder: object
    store: Store
    users: Callable[[], dict] = load_users
    secret: bytes = b""
    throttle: Throttle = field(default_factory=Throttle)
    limiter: RateLimiter = field(default_factory=RateLimiter)
    ready: Callable[[], bool] = lambda: True
    sms_secret: str = ""                               # SMS sağlayıcısının webhook anahtarı; boşsa SMS hattı kapalı


def default_core() -> Core:
    from geocode import Geocoder
    from tr import TurkishPredictor
    state = {"model": None}
    lock = threading.Lock()

    def model():
        with lock:
            if state["model"] is None:
                state["model"] = TurkishPredictor()
            return state["model"]

    threading.Thread(target=model, daemon=True).start()          # açılışta arka planda yükle (~20-30 sn)
    return Core(probs=lambda texts: model().probs(texts), geocoder=Geocoder(), store=Store(), secret=load_secret(),
                ready=lambda: state["model"] is not None, sms_secret=os.environ.get("HUMAID_SMS_SECRET", ""))


# ---- şemalar --------------------------------------------------------------------------------------------------------
class Konum(BaseModel):
    lat: float = Field(ge=35.0, le=43.0, description="Enlem (Türkiye sınırları)")
    lon: float = Field(ge=25.0, le=45.5, description="Boylam (Türkiye sınırları)")
    kaynak: Literal["gps", "harita"] = "gps"


class AdresSecimi(BaseModel):
    il: str
    ilce: str = ""
    detay: str = Field("", max_length=200, description="Mahalle, sokak, bina (serbest metin)")

    @field_validator("il")
    @classmethod
    def _il(cls, v):
        if v not in ILLER:
            raise ValueError("bilinmeyen il")
        return v


class MesajIstegi(BaseModel):
    mesaj: str = Field(min_length=10, max_length=600)
    konum: Konum | None = None
    adres: AdresSecimi | None = None
    cihaz_konumu: Konum | None = Field(
        default=None, description="Cihazın kendi GPS'i (kullanıcı onaylamadı): mesajdaki yeri ezmez; mesajda yer "
                                  "yoksa ya da yakınsa kullanılır, uzaksa mesajdaki yer kalır")
    sos: bool = Field(False, description="SOS düğmesi (tek dokunuş): arama kurtarma, Kritik; konum yoksa da kaydedilir")
    telefon: str | None = Field(None, description="İsteğe bağlı geri aranma numarası (yalnızca görevli görür)")
    dil: Literal["tr", "en", "ar"] = Field("tr", description="Uygulama dili: otomatik bilgilendirmeler bu dilde")
    ses: str | None = Field(None, max_length=2_100_000, description="Sesli mesaj, base64 (en fazla ~1,5 MB)")
    ses_turu: Literal["m4a", "webm", "wav", "mp3", "caf"] = "m4a"

    @field_validator("telefon")
    @classmethod
    def _telefon(cls, v):
        if v is None:
            return None
        v = re.sub(r"[\s().-]", "", v)
        if not v:
            return None
        if not TELEFON_RE.fullmatch(v):
            raise ValueError("telefon numarası geçersiz (10-15 rakam)")
        return v

    @field_validator("mesaj")
    @classmethod
    def _mesaj(cls, v):
        v = " ".join(v.split())
        if len(v) < 10:
            raise ValueError("mesaj çok kısa")
        return v


class AnalizYaniti(BaseModel):
    ihtiyaclar: list[str]
    acil: bool
    olasilik: float
    oncelik: str
    birim: str
    diger_birimler: list[str]
    adres: str
    il: str
    ilce: str
    lat: float | None
    lon: float | None
    konum_duzeyi: str = Field(description="sokak | mahalle | semt | ilçe | il | harita | gps | '' (bulunamadı)")
    konum_kesin: bool = Field(description="Ekiplerin bulabileceği kadar ayrıntılı mı")
    ozet: str
    uyarilar: list[str] = Field(description="konum_bulunamadi | konum_kaba | harita_erisilemedi")
    notlar: list[str] = Field(default_factory=list, description="Kullanıcıya gösterilecek açıklamalar")
    gonderen_uzakta: bool = Field(False, description="Cihaz GPS'i mesajdaki yerden uzak: mesajdaki yer kullanıldı")
    oneriler: list[str] = Field(default_factory=list,
                                description="Tespit edilen duruma özel kısa güvenlik önerileri (yangın, sel, gaz …)")


class TalepYaniti(BaseModel):
    kod: str
    yeni: bool = Field(description="False ise aynı mesaj daha önce bildirilmiş; bildirim sayısı arttı")
    durum: str
    oncelik: str
    birim: str
    adres: str
    bildirim: int


class YazismaMesaji(BaseModel):
    zaman: str
    yon: Literal["merkez", "vatandas"] = Field(description="merkez: koordinasyon merkezi yazdı; vatandas: gönderen")
    metin: str


class TalepDurumu(BaseModel):
    kod: str
    durum: str
    birim: str
    adres: str
    guncelleme: str
    olay_bildirim: int = Field(1, description="Aynı olayı bildiren toplam kişi sayısı")
    telefon_var: bool = Field(False, description="Gönderen geri aranma numarası bıraktı mı (numara dönmez)")
    mesajlar: list[YazismaMesaji] = Field(default_factory=list,
                                          description="Koordinasyon merkeziyle yazışma (yalnızca talebi gönderen "
                                                      "cihaz görür)")


class DurumSorgusu(BaseModel):
    kodlar: list[str] = Field(min_length=1, max_length=30, description="Bu telefondan gönderilen takip kodları")


class MesajYaz(BaseModel):
    metin: str = Field(min_length=1, max_length=1000)


class YoneticiTalebi(BaseModel):
    kod: str
    zaman: str
    guncelleme: str
    mesaj: str
    ihtiyaclar: list[str]
    oncelik: str
    olasilik: float
    birim: str
    diger_birimler: list[str]
    adres: str
    il: str
    ilce: str
    lat: float | None
    lon: float | None
    konum_duzeyi: str
    durum: str
    bildirim: int
    kaynak: str
    supheli: list[str] = Field(default_factory=list,
                               description="Şüphe işaretleri (talep reddedilmez; koordinatör değerlendirir)")
    sos: bool = False
    telefon: str = Field("", description="Gönderenin geri aranma numarası (verdiyse)")
    sesli: bool = Field(False, description="Sesli mesaj var (GET .../ses)")
    dil: str = "tr"


class GirisIstegi(BaseModel):
    kullanici: str = Field(min_length=1, max_length=64)
    sifre: str = Field(min_length=1, max_length=256)


class GirisYaniti(BaseModel):
    jeton: str
    tur: str = "bearer"
    sure_sn: int


class GelenSms(BaseModel):
    gonderen: str = Field(min_length=3, max_length=32, description="Gönderen numara (saklanmaz; yalnızca özeti)")
    metin: str = Field(min_length=10, max_length=1000)


class SmsYaniti(BaseModel):
    kod: str
    yeni: bool
    birim: str
    yanit: str = Field(description="Sağlayıcının gönderene geri SMS olarak ileteceği metin")


class DurumGuncelleme(BaseModel):
    durum: Literal["Yeni", "Yönlendirildi", "Ekip yolda", "Çözüldü"]


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


def _thread(store: Store, t: Talep) -> list[YazismaMesaji]:
    return [YazismaMesaji(zaman=_iso(m.zaman), yon=m.yon, metin=m.metin) for m in store.messages(t.id)]


def _can_chat(t: Talep, cihaz: str) -> bool:
    """Yazışmayı yalnızca talebi gönderen görür: uygulamadan gelen talepte aynı cihaz kimliği gerekir; web
    talebinde (cihaz kimliği yok) takip kodu yeterlidir. SMS taleplerine uygulamadan yazılamaz."""
    if t.kaynak == "sms":
        return False
    return not t.cihaz or hmac.compare_digest(t.cihaz, cihaz.strip().lower())


def _to_admin(t: Talep) -> YoneticiTalebi:
    return YoneticiTalebi(kod=t.kod, zaman=_iso(t.zaman), guncelleme=_iso(t.guncelleme), mesaj=t.mesaj,
                          ihtiyaclar=t.ihtiyaclar, oncelik=t.oncelik, olasilik=round(t.olasilik, 4), birim=t.birim,
                          diger_birimler=t.diger_birimler, adres=t.adres, il=t.il, ilce=t.ilce, lat=t.lat, lon=t.lon,
                          konum_duzeyi=t.konum_duzeyi, durum=t.durum, bildirim=t.bildirim, kaynak=t.kaynak,
                          supheli=t.supheli, sos=t.sos, telefon=t.telefon, sesli=bool(t.ses), dil=t.dil)


# ---- uygulama -------------------------------------------------------------------------------------------------------
def create_app(core: Core | None = None) -> FastAPI:
    holder = {"core": core}
    core_lock = threading.Lock()

    def get_core() -> Core:
        with core_lock:
            if holder["core"] is None:
                holder["core"] = default_core()
            return holder["core"]

    @asynccontextmanager
    async def lifespan(_app):
        get_core()                      # sunucu açılır açılmaz model arka planda yüklenmeye başlasın
        yield

    app = FastAPI(title="Afet Yardım API", version=API_VERSION, lifespan=lifespan,
                  description="Afet yardım talebi: Türkçe ihtiyaç tespiti, konum bulma, birime yönlendirme. "
                              "Araştırma demosudur; hiçbir kuruma gerçek bildirim gönderilmez.")
    origins = [o.strip() for o in os.environ.get("HUMAID_API_CORS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PATCH", "DELETE"],
                           allow_headers=["Authorization", "Content-Type", "X-Cihaz-Kimligi"])

    def client_ip(request: Request) -> str:
        """İstemci IP'si. Yerel tünelin (cloudflared) arkasında bütün istekler 127.0.0.1'den gelir; o zaman gerçek
        adres tünelin başlığından alınır (başlığa yalnızca yerel bağlantıda güvenilir)."""
        ip = request.client.host if request.client else "?"
        if ip in ("127.0.0.1", "::1"):
            fwd = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "")
            ip = fwd.split(",")[0].strip() or ip
        return ip

    def limit(name: str):
        def dep(request: Request, c: Core = Depends(get_core)):
            n, window = LIMITS[name]
            ip = client_ip(request)
            if not c.limiter.allow(f"{name}:{ip}", n, window):
                raise HTTPException(429, "Çok fazla istek. Lütfen biraz sonra tekrar deneyin.")
        return dep

    def admin(authorization: str = Header(default=""), c: Core = Depends(get_core)) -> str:
        token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
        user = read_token(token, c.secret) if token else None
        if not user or user not in c.users():
            raise HTTPException(401, "Geçerli bir yönetici oturumu gerekli.", headers={"WWW-Authenticate": "Bearer"})
        return user

    def run_analysis(req: MesajIstegi, c: Core) -> Analysis:
        if not c.ready():
            raise HTTPException(503, "Model yükleniyor, birkaç saniye sonra tekrar deneyin.",
                                headers={"Retry-After": "10"})
        address = None
        if req.adres:
            d = extract_address(req.adres.detay) if req.adres.detay.strip() else Address()
            address = Address(il=req.adres.il, ilce=req.adres.ilce.strip(), mahalle=d.mahalle, cadde=d.cadde,
                              sokak=d.sokak, bina=d.bina)
        a = analyze(req.mesaj, c.probs([req.mesaj])[0], c.geocoder, address=address)
        if req.konum:
            apply_pin(a, req.konum.lat, req.konum.lon, req.konum.kaynak, c.geocoder)
        elif req.cihaz_konumu:
            apply_device_location(a, req.cihaz_konumu.lat, req.cihaz_konumu.lon, c.geocoder)
        return a

    def to_reply(a: Analysis) -> AnalizYaniti:
        warn = []
        if not a.place and a.lat is None:
            warn.append("konum_bulunamadi")
        elif not a.exact:
            warn.append("konum_kaba")
        if a.geocode_error:
            warn.append("harita_erisilemedi")
        return AnalizYaniti(ihtiyaclar=a.needs, acil=a.urgent, olasilik=round(a.probability, 4),
                            oncelik=a.route.priority, birim=a.route.unit, diger_birimler=a.route.other_units,
                            adres=a.place, il=a.address.il, ilce=a.address.ilce, lat=a.lat, lon=a.lon,
                            konum_duzeyi=a.level, konum_kesin=a.exact, ozet=a.summary, uyarilar=warn,
                            notlar=a.notes, gonderen_uzakta=a.sender_far, oneriler=a.advice)

    @app.get("/api/v1/saglik", tags=["sistem"])
    def saglik(c: Core = Depends(get_core)):
        return {"durum": "hazir" if c.ready() else "model_yukleniyor", "surum": API_VERSION}

    @app.post("/api/v1/analiz", response_model=AnalizYaniti, tags=["vatandaş"],
              dependencies=[Depends(limit("analiz"))])
    def analiz(req: MesajIstegi, c: Core = Depends(get_core)):
        """Mesajı değerlendirir, kaydetmez (uygulamadaki "bilgileri kontrol edin" ekranı için)."""
        return to_reply(run_analysis(req, c))

    @app.post("/api/v1/talepler", response_model=TalepYaniti, status_code=201, tags=["vatandaş"],
              dependencies=[Depends(limit("talep"))])
    def talep_olustur(req: MesajIstegi, c: Core = Depends(get_core),
                      x_cihaz_kimligi: str = Header(default="", description="Uygulamanın ürettiği rastgele kimlik")):
        # Cihaz başına sınır (IP sınırına ek): aynı telefondan kısa sürede çok talep → 429. Kimlik kişisel veri
        # değildir; uygulama kurulumunda rastgele üretilir.
        cihaz = x_cihaz_kimligi.strip().lower() if CIHAZ_RE.fullmatch(x_cihaz_kimligi.strip().lower()) else ""
        if cihaz:
            n, window = LIMITS["cihaz"]
            if not c.limiter.allow(f"cihaz:{cihaz}", n, window):
                raise HTTPException(429, "Bu cihazdan çok sayıda talep gönderildi. Lütfen biraz bekleyin; "
                                         "acil durumda 112'yi arayın.")
        voice = None
        if req.ses:
            try:
                voice = base64.b64decode(req.ses, validate=True)
            except (binascii.Error, ValueError):
                raise HTTPException(422, "Ses kaydı okunamadı.")
            if not 1000 <= len(voice) <= VOICE_MAX:
                raise HTTPException(422, "Ses kaydı çok kısa ya da çok uzun (en fazla 60 sn).")
        if req.sos and not req.mesaj.upper().startswith("SOS"):
            req = req.model_copy(update={"mesaj": f"SOS: {req.mesaj}"[:600]})
        a = run_analysis(req, c)
        if req.sos:
            make_sos(a)                     # konumsuz da kaydedilir: görevli yazışarak / arayarak sorar
        if voice is not None:
            make_voice(a)                   # görevli dinler; konumsuz da kaydedilir
        if not req.sos and voice is None and not a.place and a.lat is None:
            raise HTTPException(422, "Konum gerekli: mesajda yer adı yok. GPS/harita noktası veya il gönderin.")
        t, new = submit(c.store, a, kaynak="mobil", cihaz=cihaz, sos=req.sos, telefon=req.telefon or "",
                        dil=req.dil, ses=voice is not None)
        if voice is not None:
            c.store.save_voice(t.id, voice, req.ses_turu)
        return TalepYaniti(kod=t.kod, yeni=new, durum=t.durum, oncelik=t.oncelik, birim=t.birim, adres=t.adres,
                           bildirim=t.bildirim)

    @app.post("/api/v1/sms-gelen", response_model=SmsYaniti, status_code=201, tags=["sms hattı"])
    def sms_gelen(req: GelenSms, c: Core = Depends(get_core), x_sms_anahtari: str = Header(default="")):
        """SMS sağlayıcısının (Netgsm, Twilio …) webhook'u: koordinasyon hattına gelen SMS → talep.
        İnternet yokken uygulamanın hazırladığı SMS (mesaj + GPS) ya da elle yazılmış SMS kabul edilir."""
        if not c.sms_secret:
            raise HTTPException(503, "SMS hattı yapılandırılmamış (HUMAID_SMS_SECRET).")
        if not hmac.compare_digest(x_sms_anahtari.encode(), c.sms_secret.encode()):
            raise HTTPException(401, "Geçersiz SMS anahtarı.")
        cihaz = hashlib.sha256(("sms:" + re.sub(r"\D", "", req.gonderen)).encode()).hexdigest()[:32]
        n, window = LIMITS["cihaz"]
        if not c.limiter.allow(f"cihaz:{cihaz}", n, window):
            raise HTTPException(429, "Bu numaradan çok sayıda talep geldi.")
        mesaj, gps = parse_sms(req.metin)
        if len(mesaj) < 10:
            raise HTTPException(422, "SMS'te anlaşılır bir mesaj yok.")
        a = run_analysis(MesajIstegi(mesaj=mesaj[:600]), c)
        if gps and 35.0 <= gps[0] <= 43.0 and 25.0 <= gps[1] <= 45.5:
            apply_device_location(a, gps[0], gps[1], c.geocoder)
        if not a.place and a.lat is None:
            raise HTTPException(422, "Konum gerekli: SMS'te yer adı ya da GPS yok.")
        t, new = submit(c.store, a, kaynak="sms", cihaz=cihaz)
        return SmsYaniti(kod=t.kod, yeni=new, birim=t.birim, yanit=sms_reply(t.kod, t.birim, new))

    def find(kod: str, c: Core) -> Talep:
        t = c.store.by_code(kod) if len(kod) <= 16 else None
        if t is None:
            raise HTTPException(404, "Bu kodla bir talep bulunamadı.")
        return t

    def status_reply(t: Talep, c: Core, cihaz: str) -> TalepDurumu:
        n = sum(o.bildirim for o in c.store.all() if o.olay == t.olay)
        chat = _can_chat(t, cihaz)
        if chat:
            c.store.mark_read(t.id, "merkez")
        return TalepDurumu(kod=t.kod, durum=t.durum, birim=t.birim, adres=t.adres, guncelleme=_iso(t.guncelleme),
                           olay_bildirim=n, mesajlar=_thread(c.store, t) if chat else [],
                           telefon_var=bool(t.telefon) if chat else False)

    @app.post("/api/v1/talepler/durumlar", response_model=dict[str, TalepDurumu], tags=["vatandaş"],
              dependencies=[Depends(limit("sorgu"))])
    def talep_durumlari(req: DurumSorgusu, c: Core = Depends(get_core), x_cihaz_kimligi: str = Header(default="")):
        """Uygulamanın "Taleplerim" ekranı: birden çok talebin durumu tek istekte (ekran açıkken birkaç saniyede bir
        sorulur; tek tek sormak istek sınırını hızla doldurur). Bulunamayan kodlar yanıtta yer almaz."""
        out = {}
        for kod in dict.fromkeys(k.strip().upper() for k in req.kodlar):
            t = c.store.by_code(kod) if len(kod) <= 16 else None
            if t is not None:
                out[t.kod] = status_reply(t, c, x_cihaz_kimligi)
        return out

    @app.get("/api/v1/talepler/{kod}", response_model=TalepDurumu, tags=["vatandaş"],
             dependencies=[Depends(limit("sorgu"))])
    def talep_durumu(kod: str, c: Core = Depends(get_core), x_cihaz_kimligi: str = Header(default="")):
        return status_reply(find(kod, c), c, x_cihaz_kimligi)

    @app.delete("/api/v1/talepler/{kod}/telefon", response_model=TalepDurumu, tags=["vatandaş"],
                dependencies=[Depends(limit("mesaj"))])
    def telefon_sil(kod: str, c: Core = Depends(get_core), x_cihaz_kimligi: str = Header(default="")):
        """Gönderen, verdiği geri aranma numarasını siler."""
        t = find(kod, c)
        if not _can_chat(t, x_cihaz_kimligi):
            raise HTTPException(403, "Bu talebi yalnızca gönderen cihaz değiştirebilir.")
        c.store.set_phone(t.id, "")
        return status_reply(c.store.get(t.id), c, x_cihaz_kimligi)

    @app.post("/api/v1/talepler/{kod}/mesajlar", response_model=TalepDurumu, status_code=201, tags=["vatandaş"],
              dependencies=[Depends(limit("mesaj"))])
    def vatandas_mesaj(kod: str, req: MesajYaz, c: Core = Depends(get_core),
                       x_cihaz_kimligi: str = Header(default="")):
        """Gönderen, koordinasyon merkezine yanıt / ek bilgi yazar."""
        t = find(kod, c)
        if not _can_chat(t, x_cihaz_kimligi):
            raise HTTPException(403, "Bu talebe yalnızca talebi gönderen cihazdan yazılabilir.")
        if not c.store.send_message(t.id, "vatandas", req.metin):
            raise HTTPException(422, "Mesaj boş olamaz.")
        return status_reply(t, c, x_cihaz_kimligi)

    @app.post("/api/v1/yonetici/giris", response_model=GirisYaniti, tags=["yönetici"],
              dependencies=[Depends(limit("giris"))])
    def giris(req: GirisIstegi, c: Core = Depends(get_core)):
        ok, msg = check_login(req.kullanici, req.sifre, c.users(), c.throttle)
        if not ok:
            raise HTTPException(401, msg)
        return GirisYaniti(jeton=make_token(req.kullanici.strip().lower(), c.secret), sure_sn=TOKEN_TTL)

    @app.get("/api/v1/yonetici/talepler", response_model=list[YoneticiTalebi], tags=["yönetici"])
    def yonetici_talepler(sadece_acik: bool = True, user: str = Depends(admin), c: Core = Depends(get_core)):
        """Öncelik sırasıyla (Kritik → İncelenecek), aynı öncelikte yeniden eskiye."""
        rows = [t for t in c.store.all() if not sadece_acik or t.durum != "Çözüldü"]
        rows.sort(key=lambda t: (t.durum == "Çözüldü", PRIORITY_ORDER.index(t.oncelik), -t.zaman))
        return [_to_admin(t) for t in rows]

    @app.patch("/api/v1/yonetici/talepler/{kod}", response_model=YoneticiTalebi, tags=["yönetici"])
    def durum_guncelle(kod: str, req: DurumGuncelleme, user: str = Depends(admin), c: Core = Depends(get_core)):
        t = c.store.by_code(kod)
        if t is None:
            raise HTTPException(404, "Talep bulunamadı.")
        change_status(c.store, t.id, req.durum, by=user, incident=True)   # gönderenlere otomatik bilgi gider
        return _to_admin(c.store.get(t.id))

    @app.get("/api/v1/yonetici/talepler/{kod}/ses", tags=["yönetici"],
             response_class=FileResponse, responses={404: {"description": "Sesli mesaj yok"}})
    def yonetici_ses(kod: str, user: str = Depends(admin), c: Core = Depends(get_core)):
        t = find(kod, c)
        path = c.store.voice_path(t)
        if not path or not os.path.exists(path):
            raise HTTPException(404, "Bu talepte sesli mesaj yok.")
        return FileResponse(path, media_type=VOICE_MIME.get(t.ses.rsplit(".", 1)[-1], "application/octet-stream"))

    @app.get("/api/v1/yonetici/talepler/{kod}/mesajlar", response_model=list[YazismaMesaji], tags=["yönetici"])
    def yonetici_yazisma(kod: str, user: str = Depends(admin), c: Core = Depends(get_core)):
        t = find(kod, c)
        c.store.mark_read(t.id, "vatandas")
        return _thread(c.store, t)

    @app.post("/api/v1/yonetici/talepler/{kod}/mesajlar", response_model=list[YazismaMesaji], status_code=201,
              tags=["yönetici"])
    def yonetici_mesaj(kod: str, req: MesajYaz, user: str = Depends(admin), c: Core = Depends(get_core)):
        """Görevli, talebi gönderen kişiye yazar (gönderen uygulamada / takip koduyla görür)."""
        t = find(kod, c)
        if not c.store.send_message(t.id, "merkez", req.metin, yazan=user):
            raise HTTPException(422, "Mesaj boş olamaz.")
        return _thread(c.store, t)

    # Uygulamanın web sürümü (mobile/ → npx expo export -p web): HUMAID_WEB_DIR verilirse aynı adresten sunulur;
    # böylece tek bir bağlantı (ör. tünel) hem uygulamayı hem API'yi açar. Bilinmeyen yol → index.html (tek sayfa).
    web_dir = os.environ.get("HUMAID_WEB_DIR", "")
    if web_dir and os.path.isdir(web_dir):
        root = os.path.realpath(web_dir)

        @app.get("/{path:path}", include_in_schema=False)
        def web_app(path: str):
            if path.startswith("api/"):
                raise HTTPException(404, "Böyle bir API ucu yok.")
            file = os.path.realpath(os.path.join(root, path))
            if path and file.startswith(root + os.sep) and os.path.isfile(file):
                return FileResponse(file)
            return FileResponse(os.path.join(root, "index.html"))

    return app


app = create_app()
