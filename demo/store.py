"""Yardım talepleri kaydı (yerel SQLite). Vatandaş ekranı yazar, koordinasyon merkezi okur / durumunu günceller.

Demo verisidir: yalnızca bu bilgisayarda, `D:\\HumAID\\demo_data\\talepler.sqlite` dosyasında tutulur (repo dışında).
Aynı mesaj (normalleştirilmiş) çözülmemiş bir talep olarak zaten varsa yeni kayıt açılmaz, bildirim sayısı artar.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.environ.get("HUMAID_DEMO_DB", os.path.join(os.path.dirname(ROOT), "demo_data", "talepler.sqlite"))
STATUSES = ["Yeni", "Yönlendirildi", "Ekip yolda", "Çözüldü"]
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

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
    supheli TEXT NOT NULL DEFAULT '[]' -- JSON liste: şüphe işaretleri (service.suspicion)
);
CREATE INDEX IF NOT EXISTS ix_norm ON talepler(norm);
"""
# Eski veritabanlarına sonradan eklenen sütunlar (ad, tanım)
_MIGRATIONS = [("cihaz", "TEXT NOT NULL DEFAULT ''"), ("supheli", "TEXT NOT NULL DEFAULT '[]'")]
COLS = ["id", "kod", "zaman", "guncelleme", "mesaj", "norm", "ihtiyaclar", "oncelik", "olasilik", "birim",
        "diger_birimler", "adres", "il", "ilce", "lat", "lon", "konum_duzeyi", "durum", "bildirim", "kaynak",
        "cihaz", "supheli"]
_SELECT = f"SELECT {', '.join(COLS)} FROM talepler"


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
        return Talep(**d)

    def _new_code(self, c) -> str:
        """TR-XXXXXX: 6 karakter, karışan harfler (0/O, 1/I) yok → ~729 milyon olasılık; tahminle bulunamaz."""
        while True:
            kod = "TR-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            if not c.execute("SELECT 1 FROM talepler WHERE kod=?", (kod,)).fetchone():
                return kod

    def add(self, *, mesaj, norm, ihtiyaclar, oncelik, olasilik, birim, diger_birimler, adres, il, ilce, lat, lon,
            konum_duzeyi, kaynak="vatandaş", zaman=None, cihaz="", supheli=None) -> tuple:
        """(Talep, yeni_mi). Aynı mesaj çözülmemiş bir talep olarak varsa bildirim sayısı artar."""
        now = time.time() if zaman is None else zaman
        c = self._conn()
        try:
            hit = c.execute("SELECT id FROM talepler WHERE norm=? AND durum!='Çözüldü' ORDER BY id DESC LIMIT 1",
                            (norm,)).fetchone()
            if hit:
                c.execute("UPDATE talepler SET bildirim=bildirim+1, guncelleme=? WHERE id=?", (now, hit[0]))
                c.commit()
                return self.get(hit[0], c), False
            kod = self._new_code(c)
            cur = c.execute(
                "INSERT INTO talepler (kod, zaman, guncelleme, mesaj, norm, ihtiyaclar, oncelik, olasilik, birim, "
                "diger_birimler, adres, il, ilce, lat, lon, konum_duzeyi, durum, kaynak, cihaz, supheli) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (kod, now, now, mesaj, norm, json.dumps(ihtiyaclar, ensure_ascii=False), oncelik, float(olasilik),
                 birim, json.dumps(diger_birimler, ensure_ascii=False), adres, il, ilce, lat, lon, konum_duzeyi,
                 "Yeni", kaynak, cihaz, json.dumps(supheli or [], ensure_ascii=False)))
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

    def set_status(self, id_: int, durum: str):
        if durum not in STATUSES:
            raise ValueError(durum)
        c = self._conn()
        try:
            c.execute("UPDATE talepler SET durum=?, guncelleme=? WHERE id=?", (durum, time.time(), id_))
            c.commit()
        finally:
            if self._mem is None:
                c.close()

    def clear(self, kaynak: str | None = None):
        """Demo kayıtlarını siler (yalnızca bu tablodaki satırlar). kaynak verilirse yalnızca o kaynaktakiler."""
        c = self._conn()
        try:
            if kaynak:
                c.execute("DELETE FROM talepler WHERE kaynak=?", (kaynak,))
            else:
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
