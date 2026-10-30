"""Atomik kayıt ve kesinti sonrası devam — agent/checkpoint.py ve run_devA_pool.py (MockLLM, gerçek model yok)."""
import json
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent import checkpoint as ck                                          # noqa: E402
from test_run_devA_pool import make, run                                    # noqa: E402


def df(ids, extra="x"):
    return pd.DataFrame({"id": ids, "llm_raw": [f'{{"a": "{extra}, ""q"""}}\n2. satır' for _ in ids], "n": range(len(ids))})


def test_append_preserves_existing_bytes_and_header(tmp_path):
    p = str(tmp_path / "records.csv")
    assert ck.append_records(p, df(["dev:1", "dev:2"])) == 2
    before = open(p, "rb").read()
    assert ck.append_records(p, df(["dev:3"])[["n", "llm_raw", "id"]]) == 3     # sütun sırası başlığa uyarlanır
    after = open(p, "rb").read()
    assert after.startswith(before) and after.endswith(b"\n")
    r = ck.load_records(p)
    assert list(r.columns) == ["id", "llm_raw", "n"] and list(r.id) == ["dev:1", "dev:2", "dev:3"]
    assert r.llm_raw[2].endswith("2. satır")                                     # çok satırlı ham çıktı korunur


def test_append_rejects_duplicates_and_column_mismatch(tmp_path):
    p = str(tmp_path / "records.csv")
    ck.append_records(p, df(["dev:1"]))
    before = open(p, "rb").read()
    with pytest.raises(ck.CheckpointError, match="zaten kayıtlı"):
        ck.append_records(p, df(["dev:1"]))
    with pytest.raises(ck.CheckpointError, match="sütunlar uyuşmuyor"):
        ck.append_records(p, df(["dev:2"]).drop(columns="n"))
    assert open(p, "rb").read() == before


def test_crash_during_replace_leaves_old_file_intact(tmp_path, monkeypatch):
    p = str(tmp_path / "records.csv")
    ck.append_records(p, df(["dev:1"]))
    before = open(p, "rb").read()

    def boom(src, dst):
        raise OSError("güç kesildi")
    monkeypatch.setattr(ck.os, "replace", boom)
    with pytest.raises(OSError):
        ck.append_records(p, df(["dev:2"]))
    assert open(p, "rb").read() == before
    assert len(ck.load_records(p)) == 1


def test_replace_retries_on_permission_error(tmp_path, monkeypatch):
    p, calls, real = str(tmp_path / "x.json"), [], os.replace

    def flaky(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("OneDrive kilidi")
        real(src, dst)
    monkeypatch.setattr(ck.os, "replace", flaky)
    monkeypatch.setattr(ck.time, "sleep", lambda s: None)
    ck.atomic_write_json(p, {"ş": 1})
    assert len(calls) == 3 and ck.read_json(p) == {"ş": 1}


def test_load_records_detects_partial_last_line_without_modifying(tmp_path):
    p = tmp_path / "records.csv"
    p.write_bytes(b"id,n\ndev:1,0\ndev:2,1\ndev:3,")
    with pytest.raises(ck.CheckpointError, match="yarım"):
        ck.load_records(str(p))
    assert p.read_bytes().endswith(b"dev:3,")
    p.write_bytes(b"id,n\ndev:1,0\ndev:1,1\n")
    with pytest.raises(ck.CheckpointError, match="yinelenen"):
        ck.load_records(str(p))


def test_run_writes_progress_and_resumes_after_interrupt(tmp_path):
    res, hf, _, _ = make(tmp_path)
    out = tmp_path / "run"
    assert run(res, hf, out).returncode == 0
    full = pd.read_csv(out / "records.csv", dtype={"id": str})
    prog = json.load(open(out / "progress.json", encoding="utf-8"))
    assert prog["complete"] and prog["done"] == len(full) and prog["records_sha256"] == ck.sha256_file(str(out / "records.csv"))
    cfg = json.load(open(out / "run_config.json", encoding="utf-8"))
    assert cfg["dtype"] == "float16" and cfg["device"] and "versions" in cfg and cfg["started_utc"]

    # Kesinti benzetimi: yalnızca ilk 10 kayıt kalmış bir klasör → devam eden çalıştırma eksikleri tamamlar.
    out2 = tmp_path / "run2"; out2.mkdir()
    (out2 / "run_config.json").write_bytes((out / "run_config.json").read_bytes())
    head = open(out / "records.csv", "rb").read().split(b"\n")
    ck.atomic_write_bytes(str(out2 / "records.csv"), b"\n".join(head[:11]) + b"\n")
    p = run(res, hf, out2)
    assert p.returncode == 0 and "tamamlanmış: 10" in p.stdout, p.stderr[-2000:]
    again = pd.read_csv(out2 / "records.csv", dtype={"id": str})
    assert again.id.is_unique and set(again.id) == set(full.id)
    assert len(json.load(open(out2 / "run_config.json", encoding="utf-8"))["resumed_utc"]) == 1


def test_run_refuses_corrupt_or_foreign_records_before_loading_model(tmp_path):
    res, hf, _, _ = make(tmp_path)
    out = tmp_path / "run"; out.mkdir()
    (out / "records.csv").write_bytes(b"id,x\ndev:00000,1\ndev:000")
    p = run(res, hf, out)
    assert p.returncode != 0 and "yarım" in (p.stdout + p.stderr)
    assert (out / "records.csv").read_bytes().endswith(b"dev:000")
    (out / "records.csv").write_bytes(b"id,x\ndev:99999,1\n")
    p = run(res, hf, out)
    assert p.returncode != 0 and "havuzunda olmayan" in (p.stdout + p.stderr)


def test_legacy_config_without_new_fields_still_resumes(tmp_path):
    res, hf, _, _ = make(tmp_path)
    out = tmp_path / "run"
    assert run(res, hf, out).returncode == 0
    cfg = json.load(open(out / "run_config.json", encoding="utf-8"))
    legacy = {k: v for k, v in cfg.items() if k not in {"dtype", "model_revision", "device", "model_commit", "versions",
                                                          "started_utc", "resumed_utc"}}
    (out / "run_config.json").write_text(json.dumps(legacy), encoding="utf-8")
    assert run(res, hf, out).returncode == 0                                  # eski Colab yapılandırması kabul edilir
    (out / "run_config.json").write_text(json.dumps({**legacy, "dtype": "float32"}), encoding="utf-8")
    p = run(res, hf, out)
    assert p.returncode != 0 and "farklı yapılandırma" in (p.stdout + p.stderr)  # kayıtlı dtype farklıysa reddedilir
