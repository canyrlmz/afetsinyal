"""Yardım talepleri kaydı (yerel SQLite). Vatandaş ekranı yazar, koordinasyon merkezi okur / durumunu günceller.

Demo verisidir: yalnızca bu bilgisayarda, `D:\\HumAID\\demo_data\\talepler.sqlite` dosyasında tutulur (repo dışında).
Aynı mesaj (normalleştirilmiş) çözülmemiş bir talep olarak zaten varsa yeni kayıt açılmaz, bildirim sayısı artar.
Farklı kişilerin aynı yerdeki aynı olayı bildiren ihbarları tek bir olayda (olay = ilk ihbarın id'si) birleştirilir.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
from dataclasses import dataclass, field
from math import asin, cos, radians, sin, sqrt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.environ.get("HUMAID_DEMO_DB", os.path.join(os.path.dirname(ROOT), "demo_data", "talepler.sqlite"))
STATUSES = ["Yeni", "Yönlendirildi", "Ekip yolda", "Çözüldü"]
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
# Olay gruplama: iki ihbar aynı olay sayılır ← aynı ana ihtiyaç + yakın konum + yakın zaman (ikisi de açık).
# Mesafe toleransı konumun kesinliğine göre; yalnızca ilçe bilinen ihbarlar yalnızca aynı ilçedeki ilçe düzeyli
# ihbarlarla, il düzeyindekiler hiç gruplanmaz (çok kaba). Karşılaştırma olayın ilk ihbarıyla yapılır (zincirlenmez).
INCIDENT_KM = {"gps": 0.5, "harita": 0.5, "sokak": 0.5, "mahalle": 1.5, "semt": 1.5, "ilçe": 3.0}
INCIDENT_WINDOW = 12 * 3600

_SCHEMA = """
CREATE TABLE IF NOT EXISTS talepler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kod TEXT UNIQUE NOT NULL,
    zaman REAL NOT NULL,
    guncelleme REAL NOT NULL,
    mesaj TEXT NOT NULL,
    norm TEXT NOT NULL,
    ihtiyaclar TEXT NOT NULL,          -- JSON liste
    oncelik TEXT NOT NULL,
    olasilik REAL NOT NULL,
    birim TEXT NOT NULL,
    diger_birimler TEXT NOT NULL,      -- JSON liste
    adres TEXT NOT NULL,
    il TEXT NOT NULL,
    ilce TEXT NOT NULL,
    lat REAL,
    lon REAL,
    konum_duzeyi TEXT NOT NULL,
    durum TEXT NOT NULL,
    bildirim INTEGER NOT NULL DEFAULT 1,
    kaynak TEXT NOT NULL,              -- vatandaş | örnek | mobil
    cihaz TEXT NOT NULL DEFAULT '',    -- uygulamanın ürettiği rastgele cihaz kimliği (kişisel veri değil)
    supheli TEXT NOT NULL DEFAULT '[]', -- JSON liste: şüphe işaretleri (service.suspicion)
    olay INTEGER NOT NULL DEFAULT 0,
    sos INTEGER NOT NULL DEFAULT 0,    -- uygulamadaki SOS düğmesiyle (tek dokunuş) gönderildi
    telefon TEXT NOT NULL DEFAULT '',  -- gönderen "ekipler beni arayabilir" dediyse; yalnızca görevli görür
    ses TEXT NOT NULL DEFAULT '',      -- sesli mesaj dosyasının adı (veritabanının yanındaki sesler/ klasöründe)
    dil TEXT NOT NULL DEFAULT 'tr'     -- gönderenin uygulama dili (otomatik bilgilendirme bu dilde gider)
);
CREATE INDEX IF NOT EXISTS ix_norm ON talepler(norm);
CREATE TABLE IF NOT EXISTS islemler (  -- koordinatör işlem geçmişi (durum değişikliği, not)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    talep_id INTEGER NOT NULL,
    zaman REAL NOT NULL,
    yonetici TEXT NOT NULL,
    eylem TEXT NOT NULL,               -- "durum" | "not"
    deger TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_islem_talep ON islemler(talep_id);
CREATE TABLE IF NOT EXISTS yazisma (   -- koordinasyon merkezi ↔ talebi gönderen kişi
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    talep_id INTEGER NOT NULL,
    zaman REAL NOT NULL,
    yon TEXT NOT NULL,                 -- "merkez" (görevli yazdı) | "vatandas" (gönderen yazdı)
    yazan TEXT NOT NULL,               -- görevli kullanıcı adı; vatandaş için boş
    metin TEXT NOT NULL,
    okundu INTEGER NOT NULL DEFAULT 0  -- karşı taraf okudu mu
);
CREATE INDEX IF NOT EXISTS ix_yazisma_talep ON yazisma(talep_id);
"""
# Eski veritabanlarına sonradan eklenen sütunlar (ad, tanım)
_MIGRATIONS = [("cihaz", "TEXT NOT NULL DEFAULT ''"), ("supheli", "TEXT NOT NULL DEFAULT '[]'"),
               ("olay", "INTEGER NOT NULL DEFAULT 0"), ("sos", "INTEGER NOT NULL DEFAULT 0"),
               ("telefon", "TEXT NOT NULL DEFAULT ''"), ("ses", "TEXT NOT NULL DEFAULT ''"),
               ("dil", "TEXT NOT NULL DEFAULT 'tr'")]
COLS = ["id", "kod", "zaman", "guncelleme", "mesaj", "norm", "ihtiyaclar", "oncelik", "olasilik", "birim",
        "diger_birimler", "adres", "il", "ilce", "lat", "lon", "konum_duzeyi", "durum", "bildirim", "kaynak",
        "cihaz", "supheli", "olay", "sos", "telefon", "ses", "dil"]
_SELECT = f"SELECT {', '.join(COLS)} FROM talepler"


@dataclass
class Islem:
    zaman: float
    yonetici: str
    eylem: str
    deger: str


@dataclass
class Mesaj:
    zaman: float
    yon: str
    yazan: str
    metin: str
    okundu: bool


@dataclass
class Talep:
    id: int
    kod: str
    zaman: float
    guncelleme: float
    mesaj: str
    norm: str
    ihtiyaclar: list
    oncelik: str
    olasilik: float
    birim: str
    diger_birimler: list
    adres: str
    il: str
    ilce: str
    lat: float | None
    lon: float | None
    konum_duzeyi: str
    durum: str
    bildirim: int
    kaynak: str
    cihaz: str = ""
    supheli: list = field(default_factory=list)
    olay: int = 0                      # aynı olayın ihbarları aynı değeri taşır (ilk ihbarın id'si)
    sos: bool = False
    telefon: str = ""
    ses: str = ""
    dil: str = "tr"


def km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    h = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(h))


def fold_tr(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower().strip()


def same_incident(a: Talep, b: Talep) -> bool:
    """İki ihbar aynı olayı mı anlatıyor (ortak ihtiyaç, yakın yer, yakın zaman)?"""
    ra, rb = INCIDENT_KM.get(a.konum_duzeyi), INCIDENT_KM.get(b.konum_duzeyi)
    if ra is None or rb is None or a.lat is None or b.lat is None:
        return False
    if abs(a.zaman - b.zaman) > INCIDENT_WINDOW or not a.ihtiyaclar or a.ihtiyaclar[:1] != b.ihtiyaclar[:1]:
        return False
    if "ilçe" in (a.konum_duzeyi, b.konum_duzeyi) and (a.konum_duzeyi != b.konum_duzeyi
                                                       or fold_tr(a.ilce) != fold_tr(b.ilce)):
        return False
    return km(a.lat, a.lon, b.lat, b.lon) <= max(ra, rb)


class Store:
    def __init__(self, path: str = DEFAULT_DB):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(path), exist_ok=True)
        self._mem = sqlite3.connect(":memory:", check_same_thread=False) if path == ":memory:" else None
        with self._conn() as c:
            c.executescript(_SCHEMA)
            have = {r[1] for r in c.execute("PRAGMA table_info(talepler)")}
            for name, decl in _MIGRATIONS:
                if name not in have:
                    c.execute(f"ALTER TABLE talepler ADD COLUMN {name} {decl}")
            if "olay" not in have:              # eski kayıtlar: açık ihbarları bir kez olaylara grupla
                self._regroup(c)

    def _conn(self):
        if self._mem is not None:
            return self._mem
        c = sqlite3.connect(self.path, timeout=10)
        c.execute("PRAGMA journal_mode=WAL")
        return c

    @staticmethod
    def _row(r) -> Talep:
        d = dict(zip(COLS, r))
        for k in ("ihtiyaclar", "diger_birimler", "supheli"):
            d[k] = json.loads(d[k])
        d["olay"] = d["olay"] or d["id"]
        d["sos"] = bool(d["sos"])
        return Talep(**d)

    def _regroup(self, c):
        groups = []                                     # [(olay_id, [Talep])]
        for t in [self._row(r) for r in c.execute(f"{_SELECT} ORDER BY id")]:
            hit = None
            if t.durum != "Çözüldü":
                hit = next((g for g in groups if g[1][0].durum != "Çözüldü" and same_incident(t, g[1][0])), None)
            if hit:
                hit[1].append(t)
            else:
                groups.append((t.id, [t]))
            c.execute("UPDATE talepler SET olay=? WHERE id=?", (hit[0] if hit else t.id, t.id))
        c.commit()

    def _join_incident(self, c, t: Talep) -> int:
        """Yeni ihbarı ilişkili en yakın açık olaya bağlar; yoksa kendisi yeni bir olaydır. Olay no döner."""
        cand = [self._row(r) for r in c.execute(                       # açık olayların ilk ihbarları
            f"{_SELECT} WHERE id!=? AND (olay=0 OR olay=id) AND durum!='Çözüldü' AND lat IS NOT NULL AND zaman>=?",
            (t.id, t.zaman - INCIDENT_WINDOW))]
        cand = [o for o in cand if same_incident(t, o)]
        if not cand:
            c.execute("UPDATE talepler SET olay=? WHERE id=?", (t.id, t.id))
            return t.id
        best = min(cand, key=lambda o: km(t.lat, t.lon, o.lat, o.lon))
        # yeni ihbar olayın güncel durumunu alır (ekip yoldaysa gönderen de bunu görsün)
        c.execute("UPDATE talepler SET olay=?, durum=? WHERE id=?", (best.olay, best.durum, t.id))
        return best.olay

    def _new_code(self, c) -> str:
        """TR-XXXXXX: 6 karakter, karışan harfler (0/O, 1/I) yok → ~729 milyon olasılık; tahminle bulunamaz."""
        while True:
            kod = "TR-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            if not c.execute("SELECT 1 FROM talepler WHERE kod=?", (kod,)).fetchone():
                return kod

    def add(self, *, mesaj, norm, ihtiyaclar, oncelik, olasilik, birim, diger_birimler, adres, il, ilce, lat, lon,
            konum_duzeyi, kaynak="vatandaş", zaman=None, cihaz="", supheli=None, sos=False, telefon="", dil="tr") -> tuple:
        """(Talep, yeni_mi). Aynı mesaj çözülmemiş bir talep olarak varsa bildirim sayısı artar."""
        now = time.time() if zaman is None else zaman
        c = self._conn()
        try:
            hit = c.execute("SELECT id FROM talepler WHERE norm=? AND durum!='Çözüldü' ORDER BY id DESC LIMIT 1",
                            (norm,)).fetchone()
            if hit:
                c.execute("UPDATE talepler SET bildirim=bildirim+1, guncelleme=? WHERE id=?", (now, hit[0]))
                if telefon:                     # aynı kişi sonradan numarasını eklediyse kaybolmasın
                    c.execute("UPDATE talepler SET telefon=? WHERE id=? AND telefon=''", (telefon, hit[0]))
                c.commit()
                return self.get(hit[0], c), False
            kod = self._new_code(c)
            cur = c.execute(
                "INSERT INTO talepler (kod, zaman, guncelleme, mesaj, norm, ihtiyaclar, oncelik, olasilik, birim, "
                "diger_birimler, adres, il, ilce, lat, lon, konum_duzeyi, durum, kaynak, cihaz, supheli, sos, telefon, "
                "dil) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (kod, now, now, mesaj, norm, json.dumps(ihtiyaclar, ensure_ascii=False), oncelik, float(olasilik),
                 birim, json.dumps(diger_birimler, ensure_ascii=False), adres, il, ilce, lat, lon, konum_duzeyi,
                 "Yeni", kaynak, cihaz, json.dumps(supheli or [], ensure_ascii=False), int(bool(sos)), telefon, dil))
            self._join_incident(c, self.get(cur.lastrowid, c))
            c.commit()
            return self.get(cur.lastrowid, c), True
        finally:
            if self._mem is None:
                c.close()

    def get(self, id_: int, c=None):
        own = c is None
        c = c or self._conn()
        try:
            r = c.execute(f"{_SELECT} WHERE id=?", (id_,)).fetchone()
            return self._row(r) if r else None
        finally:
            if own and self._mem is None:
                c.close()

    def by_code(self, kod: str):
        c = self._conn()
        try:
            r = c.execute(f"{_SELECT} WHERE kod=?", (kod.strip().upper(),)).fetchone()
            return self._row(r) if r else None
        finally:
            if self._mem is None:
                c.close()

    def all(self) -> list:
        c = self._conn()
        try:
            return [self._row(r) for r in c.execute(f"{_SELECT} ORDER BY id DESC")]
        finally:
            if self._mem is None:
                c.close()

    def set_status(self, id_: int, durum: str, by: str = "", zaman: float | None = None, incident=False):
        """Durumu değiştirir; yönetici verilirse işlem geçmişine yazılır. incident=True: olayın bütün ihbarları.
        Durumu gerçekten değişen ihbarların id'lerini döner (zaten o durumdakilere dokunulmaz)."""
        if durum not in STATUSES:
            raise ValueError(durum)
        now = time.time() if zaman is None else zaman
        c = self._conn()
        try:
            ids = [id_]
            if incident and (t := self.get(id_, c)):
                ids = [r[0] for r in c.execute("SELECT id FROM talepler WHERE id=? OR olay=?", (t.olay, t.olay))]
            changed = [i for i in ids
                       if (r := c.execute("SELECT durum FROM talepler WHERE id=?", (i,)).fetchone()) and r[0] != durum]
            for i in changed:
                c.execute("UPDATE talepler SET durum=?, guncelleme=? WHERE id=?", (durum, now, i))
                if by:
                    c.execute("INSERT INTO islemler (talep_id, zaman, yonetici, eylem, deger) VALUES (?,?,?,?,?)",
                              (i, now, by, "durum", durum))
            c.commit()
            return changed
        finally:
            if self._mem is None:
                c.close()

    # ---- sesli mesaj ----------------------------------------------------------------------------------------------
    def voice_dir(self) -> str:
        base = os.path.dirname(self.path) if self.path != ":memory:" else os.path.join(ROOT, ".sesler_test")
        return os.path.join(base, "sesler")

    def voice_path(self, t: Talep) -> str:
        return os.path.join(self.voice_dir(), t.ses) if t.ses else ""

    def save_voice(self, id_: int, data: bytes, ext: str = "m4a") -> str:
        """Sesli mesajı talep koduyla dosyaya yazar ve talebe bağlar. Dosya adı döner."""
        t = self.get(id_)
        if t is None:
            raise KeyError(id_)
        os.makedirs(self.voice_dir(), exist_ok=True)
        name = f"{t.kod}.{ext}"
        with open(os.path.join(self.voice_dir(), name), "wb") as f:
            f.write(data)
        c = self._conn()
        try:
            c.execute("UPDATE talepler SET ses=? WHERE id=?", (name, id_))
            c.commit()
        finally:
            if self._mem is None:
                c.close()
        return name

    def set_phone(self, id_: int, telefon: str):
        """Gönderenin geri aranma numarasını yazar ya da ("" ile) siler."""
        c = self._conn()
        try:
            c.execute("UPDATE talepler SET telefon=? WHERE id=?", (telefon, id_))
            c.commit()
        finally:
            if self._mem is None:
                c.close()

    def add_note(self, id_: int, by: str, text: str):
        text = " ".join(text.split())[:500]
        if not text:
            return
        c = self._conn()
        try:
            c.execute("INSERT INTO islemler (talep_id, zaman, yonetici, eylem, deger) VALUES (?,?,?,?,?)",
                      (id_, time.time(), by, "not", text))
            c.commit()
        finally:
            if self._mem is None:
                c.close()

    def detach(self, id_: int, by: str = ""):
        """İhbarı olayından ayırır (görevli bunun ayrı bir olay olduğuna karar verdi). Olayın ilk ihbarı ayrılırsa
        kalanlar sıradaki ihbarın altında birlikte kalır."""
        c = self._conn()
        try:
            t = self.get(id_, c)
            if t is None:
                return
            if t.olay == t.id:
                rest = c.execute("SELECT MIN(id) FROM talepler WHERE olay=? AND id!=?", (t.id, t.id)).fetchone()[0]
                if rest:
                    c.execute("UPDATE talepler SET olay=? WHERE olay=? AND id!=?", (rest, t.id, t.id))
            c.execute("UPDATE talepler SET olay=? WHERE id=?", (t.id, t.id))
            if by:
                c.execute("INSERT INTO islemler (talep_id, zaman, yonetici, eylem, deger) VALUES (?,?,?,?,?)",
                          (t.id, time.time(), by, "not", "olaydan ayrıldı (ayrı olay)"))
            c.commit()
        finally:
            if self._mem is None:
                c.close()

    # ---- yazışma ---------------------------------------------------------------------------------------------------
    def send_message(self, id_: int, yon: str, metin: str, yazan: str = "", zaman: float | None = None) -> bool:
        if yon not in ("merkez", "vatandas"):
            raise ValueError(yon)
        metin = " ".join(metin.split())[:1000]
        if not metin:
            return False
        c = self._conn()
        try:
            c.execute("INSERT INTO yazisma (talep_id, zaman, yon, yazan, metin) VALUES (?,?,?,?,?)",
                      (id_, time.time() if zaman is None else zaman, yon, yazan, metin))
            c.commit()
            return True
        finally:
            if self._mem is None:
                c.close()

    def messages(self, id_: int) -> list:
        c = self._conn()
        try:
            return [Mesaj(z, y, w, m, bool(o)) for z, y, w, m, o in c.execute(
                "SELECT zaman, yon, yazan, metin, okundu FROM yazisma WHERE talep_id=? ORDER BY id", (id_,))]
        finally:
            if self._mem is None:
                c.close()

    def mark_read(self, id_: int, yon: str):
        """yon tarafının yazdıklarını okundu say (ör. görevli açtı → gönderenin mesajları okundu)."""
        c = self._conn()
        try:
            c.execute("UPDATE yazisma SET okundu=1 WHERE talep_id=? AND yon=? AND okundu=0", (id_, yon))
            c.commit()
        finally:
            if self._mem is None:
                c.close()

    def unread(self, yon: str = "vatandas") -> dict:
        """talep_id → okunmamış mesaj sayısı (varsayılan: gönderenlerin yazıp görevlinin okumadıkları)."""
        c = self._conn()
        try:
            return dict(c.execute("SELECT talep_id, COUNT(*) FROM yazisma WHERE yon=? AND okundu=0 "
                                  "GROUP BY talep_id", (yon,)))
        finally:
            if self._mem is None:
                c.close()

    def history(self, id_: int) -> list:
        """Talebin işlem geçmişi, eskiden yeniye."""
        c = self._conn()
        try:
            return [Islem(*r) for r in c.execute(
                "SELECT zaman, yonetici, eylem, deger FROM islemler WHERE talep_id=? ORDER BY id", (id_,))]
        finally:
            if self._mem is None:
                c.close()

    def first_actions(self) -> dict:
        """talep_id → ilk durum değişikliği zamanı (ilk müdahale süresi için)."""
        c = self._conn()
        try:
            return dict(c.execute("SELECT talep_id, MIN(zaman) FROM islemler WHERE eylem='durum' GROUP BY talep_id"))
        finally:
            if self._mem is None:
                c.close()

    def clear(self, kaynak: str | None = None):
        """Demo kayıtlarını siler (bu tablolardaki satırlar ve bu taleplerin ses dosyaları). kaynak verilirse yalnızca
        o kaynaktakiler."""
        for t in self.all():
            if t.ses and (kaynak is None or t.kaynak == kaynak):
                try:
                    os.remove(self.voice_path(t))
                except OSError:
                    pass
        c = self._conn()
        try:
            if kaynak:
                for tbl in ("islemler", "yazisma"):
                    c.execute(f"DELETE FROM {tbl} WHERE talep_id IN (SELECT id FROM talepler WHERE kaynak=?)",
                              (kaynak,))
                c.execute("DELETE FROM talepler WHERE kaynak=?", (kaynak,))
            else:
                c.execute("DELETE FROM islemler")
                c.execute("DELETE FROM yazisma")
                c.execute("DELETE FROM talepler")
            c.commit()
        finally:
            if self._mem is None:
                c.close()

    def max_id(self) -> int:
        c = self._conn()
        try:
            return c.execute("SELECT COALESCE(MAX(id), 0) FROM talepler").fetchone()[0]
        finally:
            if self._mem is None:
                c.close()
