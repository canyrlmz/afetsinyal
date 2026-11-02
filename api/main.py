"""Afet Yardım REST API (v1). Çalıştırma:  api\\run_api.ps1   ·   Belgeler: http://127.0.0.1:8765/docs

Vatandaş uçları (girişsiz, IP başına sınırlı):
  POST /api/v1/analiz            mesaj (+ isteğe bağlı GPS/harita noktası, il/ilçe) → ihtiyaç, konum, birim; kaydetmez
  POST /api/v1/talepler          aynısı + kaydeder → takip kodu
  GET  /api/v1/talepler/{kod}    takip koduyla durum (mesaj metni dönmez)
Yönetici uçları (Bearer jeton):
  POST  /api/v1/yonetici/giris               kullanıcı adı + şifre → jeton (8 sa)
  GET   /api/v1/yonetici/talepler            tüm talepler (açık / tümü)
  PATCH /api/v1/yonetici/talepler/{kod}      durum güncelle
Çekirdek mantık demo/ modüllerindedir (tr, service, routing, store, auth, geocode); Streamlit demosu da aynılarını
kullanır, ikisi aynı SQLite kaydını paylaşır.
"""
from __future__ import annotations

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
from pydantic import BaseModel, Field, field_validator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (os.path.join(ROOT, "demo"), ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from api.security import RateLimiter, load_secret, make_token, read_token, TOKEN_TTL  # noqa: E402
from auth import Throttle, check_login, load_users  # noqa: E402
from routing import PRIORITY_ORDER  # noqa: E402
from service import (Analysis, analyze, apply_device_location, apply_pin, parse_sms, sms_reply,  # noqa: E402
                     submit)
from store import Store, Talep  # noqa: E402
from tr import ILLER, Address, extract_address  # noqa: E402

API_VERSION = "0.1.0"
LIMITS = {"analiz": (30, 60), "talep": (10, 60), "sorgu": (30, 60), "giris": (10, 60),   # (istek, sn) / IP
          "cihaz": (5, 3600)}                                                              # talep / cihaz / saat
CIHAZ_RE = re.compile(r"[0-9a-f]{16,64}")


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


class TalepDurumu(BaseModel):
    kod: str
    durum: str
    birim: str
    adres: str
    guncelleme: str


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


def _to_admin(t: Talep) -> YoneticiTalebi:
    return YoneticiTalebi(kod=t.kod, zaman=_iso(t.zaman), guncelleme=_iso(t.guncelleme), mesaj=t.mesaj,
                          ihtiyaclar=t.ihtiyaclar, oncelik=t.oncelik, olasilik=round(t.olasilik, 4), birim=t.birim,
                          diger_birimler=t.diger_birimler, adres=t.adres, il=t.il, ilce=t.ilce, lat=t.lat, lon=t.lon,
                          konum_duzeyi=t.konum_duzeyi, durum=t.durum, bildirim=t.bildirim, kaynak=t.kaynak,
                          supheli=t.supheli)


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
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PATCH"],
                           allow_headers=["Authorization", "Content-Type", "X-Cihaz-Kimligi"])

    def limit(name: str):
        def dep(request: Request, c: Core = Depends(get_core)):
            n, window = LIMITS[name]
            ip = request.client.host if request.client else "?"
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
        a = run_analysis(req, c)
        if not a.place and a.lat is None:
            raise HTTPException(422, "Konum gerekli: mesajda yer adı yok. GPS/harita noktası veya il gönderin.")
        t, new = submit(c.store, a, kaynak="mobil", cihaz=cihaz)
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

    @app.get("/api/v1/talepler/{kod}", response_model=TalepDurumu, tags=["vatandaş"],
             dependencies=[Depends(limit("sorgu"))])
    def talep_durumu(kod: str, c: Core = Depends(get_core)):
        t = c.store.by_code(kod) if len(kod) <= 16 else None
        if t is None:
            raise HTTPException(404, "Bu kodla bir talep bulunamadı.")
        return TalepDurumu(kod=t.kod, durum=t.durum, birim=t.birim, adres=t.adres, guncelleme=_iso(t.guncelleme))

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
        c.store.set_status(t.id, req.durum)
        return _to_admin(c.store.get(t.id))

    return app


app = create_app()
