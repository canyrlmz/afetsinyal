"""HFChatBackend 4bit yükleme yolu — sahte torch/transformers modülleriyle (gerçek model ve GPU yok)."""
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from agent.hf_backend import HFChatBackend  # noqa: E402


def fake_libs(monkeypatch, cuda=True):
    calls = {}
    torch = types.ModuleType("torch")
    torch.float16, torch.float32 = "fp16", "fp32"
    torch.cuda = types.SimpleNamespace(is_available=lambda: cuda)

    class Model:
        config = types.SimpleNamespace(_commit_hash="abc123")
        def to(self, d):
            calls["to"] = d; return self
        def eval(self):
            calls["eval"] = True

    class AutoModel:
        @staticmethod
        def from_pretrained(mid, **kw):
            calls["model"] = (mid, kw); return Model()

    class AutoTok:
        @staticmethod
        def from_pretrained(mid, **kw):
            calls["tok"] = (mid, kw); return object()

    class BnB:
        def __init__(self, **kw):
            self.kw = kw

    tr = types.ModuleType("transformers")
    tr.AutoModelForCausalLM, tr.AutoTokenizer, tr.BitsAndBytesConfig = AutoModel, AutoTok, BnB
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", tr)
    return calls


def test_4bit_uses_bnb_nf4_and_device_map(monkeypatch):
    calls = fake_libs(monkeypatch)
    b = HFChatBackend("Qwen/Qwen2.5-7B-Instruct", dtype="float16", revision="r1", quantization="4bit")
    mid, kw = calls["model"]
    assert mid == "Qwen/Qwen2.5-7B-Instruct" and kw["device_map"] == {"": 0} and kw["revision"] == "r1"
    assert kw["quantization_config"].kw == {"load_in_4bit": True, "bnb_4bit_quant_type": "nf4",
                                            "bnb_4bit_compute_dtype": "fp16"}
    assert "to" not in calls and calls["eval"] and b.commit == "abc123" and b.quantization == "4bit"


def test_no_quant_path_unchanged(monkeypatch):
    calls = fake_libs(monkeypatch)
    HFChatBackend("m", dtype="float32")
    assert calls["model"][1] == {"torch_dtype": "fp32", "revision": None} and calls["to"] == "cuda"


def test_4bit_rejected_on_cpu_and_bad_value(monkeypatch):
    fake_libs(monkeypatch, cuda=False)
    with pytest.raises(ValueError, match="CUDA"):
        HFChatBackend("m", quantization="4bit")
    with pytest.raises(ValueError, match="quantization"):
        HFChatBackend("m", quantization="8bit")
