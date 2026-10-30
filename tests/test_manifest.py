"""scripts/manifest.py — aktarım manifestosu oluşturma ve doğrulama."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import manifest  # noqa: E402


def test_make_and_verify_detects_changes(tmp_path):
    d = tmp_path / "bundle"; (d / "a" / ".git").mkdir(parents=True); (d / "a" / "__pycache__").mkdir()
    (d / "x.csv").write_text("id\n1\n"); (d / "a" / "y.json").write_text("{}")
    (d / "a" / ".git" / "HEAD").write_text("ref"); (d / "a" / "__pycache__" / "z.pyc").write_bytes(b"0")
    (d / "records.csv.tmp-123").write_text("yarım")
    man = tmp_path / "m.sha256"
    assert manifest.make(str(d), str(man)) == 2
    assert "*a/y.json" in man.read_text() and ".git" not in man.read_text()
    assert manifest.verify(str(d), str(man)) == []
    (d / "x.csv").write_text("id\n2\n"); (d / "new.txt").write_text("n"); os.remove(d / "a" / "y.json")
    probs = manifest.verify(str(d), str(man))
    assert "farklı: x.csv" in probs and "eksik: a/y.json" in probs and "manifestoda yok: new.txt" in probs
    assert "manifestoda yok: new.txt" not in manifest.verify(str(d), str(man), allow_extra=True)


def test_manifest_inside_root_is_ignored(tmp_path):
    (tmp_path / "f.txt").write_text("1")
    man = tmp_path / "MANIFEST.sha256"
    assert manifest.make(str(tmp_path), str(man)) == 1 and manifest.verify(str(tmp_path), str(man)) == []
