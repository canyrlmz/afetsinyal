"""scripts/kaggle_run.py — paket bulma, kopyalama + manifest doğrulaması, önceki çıktıdan devam (model yok)."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import kaggle_run  # noqa: E402
import manifest  # noqa: E402


def bundle(root, commit="abc"):
    b = root / "humaid-bundle"; (b / "results" / "baseline_v2").mkdir(parents=True)
    (b / "results" / "baseline_v2" / "dev_predictions.csv").write_text("id\n")
    (b / "BUNDLE_INFO.json").write_text(json.dumps({"commit": commit, "created_utc": "t"}))
    manifest.make(str(b), str(b / "MANIFEST.sha256"))
    return b


def test_install_copies_and_verifies(tmp_path):
    inp = tmp_path / "input"; b = bundle(inp)
    work = tmp_path / "work" / "HumAID"; work.parent.mkdir()
    assert kaggle_run.find_bundle(str(inp)) == str(b)
    assert kaggle_run.install_bundle(str(b), str(work))["commit"] == "abc"
    assert (work / "results" / "baseline_v2" / "dev_predictions.csv").exists()
    kaggle_run.install_bundle(str(b), str(work))                      # ikinci kez: yalnızca doğrular
    (work / "results" / "baseline_v2" / "dev_predictions.csv").write_text("id\nx\n")
    with pytest.raises(SystemExit):
        kaggle_run.install_bundle(str(b), str(work))                  # bozulmuş kopya reddedilir


def test_find_bundle_rejects_missing_or_multiple(tmp_path):
    with pytest.raises(SystemExit):
        kaggle_run.find_bundle(str(tmp_path))
    bundle(tmp_path / "a"); bundle(tmp_path / "b")
    with pytest.raises(SystemExit):
        kaggle_run.find_bundle(str(tmp_path))


def test_resume_previous_copies_verified_output_without_overwrite(tmp_path):
    prev = tmp_path / "input" / "nb-output" / "HumAID" / "experiments" / "r1"; prev.mkdir(parents=True)
    (prev / "run_config.json").write_text("{}"); (prev / "records.csv").write_text("id\ndev:1\n")
    manifest.make(str(prev), str(prev / "MANIFEST.sha256"))
    runs = tmp_path / "work" / "experiments"
    kaggle_run.resume_previous(str(tmp_path / "input"), str(runs), "r1")
    assert (runs / "r1" / "records.csv").read_text() == "id\ndev:1\n" and not (runs / "r1" / "MANIFEST.sha256").exists()
    (prev / "records.csv").write_text("id\ndev:2\n")
    kaggle_run.resume_previous(str(tmp_path / "input"), str(runs), "r1")   # hedef var → dokunulmaz
    assert (runs / "r1" / "records.csv").read_text() == "id\ndev:1\n"
    other = tmp_path / "work2" / "experiments"
    with pytest.raises(SystemExit):
        kaggle_run.resume_previous(str(tmp_path / "input"), str(other), "r1")   # manifest tutmuyor


def test_translate_mode_builds_command_without_test_split(tmp_path, monkeypatch):
    inp = tmp_path / "input"; bundle(inp)
    work = tmp_path / "work" / "HumAID"; work.parent.mkdir()
    calls = []
    monkeypatch.setattr(kaggle_run, "sh", lambda args, env=None, cwd=None: calls.append(args) or 0)
    rc = kaggle_run.main(["--mode", "translate", "--name", "mt_full", "--input_root", str(inp), "--work", str(work),
                          "--no_install", "--skip_tests"])
    cmd = calls[-1]
    assert rc == 0 and cmd[1].endswith("translate_dataset.py")
    assert cmd[cmd.index("--splits") + 1] == "train,dev" and "--fp16" in cmd
    assert cmd[cmd.index("--out") + 1].endswith(os.path.join("experiments", "mt_full"))
