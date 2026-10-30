"""Deney klasörü için kesintiye dayanıklı (atomik) yazma ve devam etme.

- Her yazma önce aynı klasörde geçici dosyaya yapılır, diske zorlanır (fsync) ve os.replace ile yerine konur.
  Yazma ortasında kesinti olursa eski dosya bozulmadan kalır; yarım satır oluşmaz.
- records.csv'ye ekleme, mevcut dosyanın baytları + yeni parçanın satırları birleştirilerek yapılır (eski satırlar
  yeniden ayrıştırılıp yazılmaz, birebir korunur). Sütun düzeni ilk parçanın başlığına sabitlenir.
- Devam ederken records.csv doğrulanır (son satır tam mı, kimlikler tekil mi, başlık uyuyor mu). Sorun varsa hiçbir
  dosya silinmez/değiştirilmez; açık hata verilir.
- progress.json bilgi amaçlıdır (ilerleme, kayıt dosyasının SHA-256'sı); karar için records.csv esas alınır.

Windows notu: hedef dosya başka bir süreçte (OneDrive, antivirüs, Excel) açıksa os.replace PermissionError verebilir;
kısa beklemelerle birkaç kez yeniden denenir.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import time
from datetime import datetime, timezone

import pandas as pd


class CheckpointError(RuntimeError):
    pass


def _replace(tmp: str, path: str, retries: int = 5) -> None:
    for i in range(retries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == retries - 1:
                raise
            time.sleep(0.5 * (i + 1))


def atomic_write_bytes(path: str, data: bytes) -> None:
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    _replace(tmp, path)


def atomic_write_json(path: str, obj) -> None:
    atomic_write_bytes(path, json.dumps(obj, indent=2, ensure_ascii=False, default=str).encode("utf-8"))


def read_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_records(path: str) -> pd.DataFrame | None:
    """Mevcut records.csv'yi doğrulayarak okur; yoksa None."""
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        data = f.read()
    if not data:
        raise CheckpointError(f"{path} boş. Dosya silinmedi; inceleyip yeni bir --out kullanın.")
    if not data.endswith(b"\n"):
        raise CheckpointError(f"{path} son satırı yarım (eski, atomik olmayan yazmadan kalmış olabilir). "
                              "Dosya değiştirilmedi; yedekleyip son satırı elle inceleyin veya yeni bir --out kullanın.")
    try:
        df = pd.read_csv(io.BytesIO(data), dtype={"id": str})
    except Exception as e:                                       # noqa: BLE001
        raise CheckpointError(f"{path} okunamadı: {type(e).__name__}: {e}") from e
    if "id" not in df.columns:
        raise CheckpointError(f"{path}: 'id' sütunu yok")
    if df["id"].isna().any() or df["id"].duplicated().any():
        raise CheckpointError(f"{path}: boş veya yinelenen kimlik var")
    return df


def append_records(path: str, new: pd.DataFrame) -> int:
    """Yeni satırları atomik olarak ekler; toplam satır sayısını döndürür."""
    old = load_records(path)
    if old is None:
        cols, prefix, n_old = list(new.columns), b"", 0
        header = True
    else:
        cols, n_old, header = list(old.columns), len(old), False
        if set(new.columns) != set(cols):
            raise CheckpointError(f"sütunlar uyuşmuyor: eksik {sorted(set(cols) - set(new.columns))}, "
                                  f"fazla {sorted(set(new.columns) - set(cols))}")
        dup = set(old["id"]) & set(new["id"].astype(str))
        if dup:
            raise CheckpointError(f"zaten kayıtlı kimlik(ler) yeniden yazılmak istendi: {sorted(dup)[:5]}")
        with open(path, "rb") as f:
            prefix = f.read()
    chunk = new[cols].to_csv(index=False, header=header, lineterminator="\n").encode("utf-8")
    atomic_write_bytes(path, prefix + chunk)
    return n_old + len(new)


def write_progress(run_dir: str, n_done: int, n_total: int, started: float) -> None:
    rec = os.path.join(run_dir, "records.csv")
    atomic_write_json(os.path.join(run_dir, "progress.json"), {
        "done": n_done, "total": n_total, "complete": n_done >= n_total,
        "updated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_this_session_s": round(time.time() - started, 1),
        "records_sha256": sha256_file(rec) if os.path.exists(rec) else None,
    })
