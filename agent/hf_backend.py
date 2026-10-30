"""Hugging Face yerel model arka ucu (ör. Qwen/Qwen2.5-1.5B-Instruct, Colab T4).

- Deterministik üretim: do_sample=False (greedy). Sıcaklık vb. örnekleme parametreleri kullanılmaz.
- Sohbet şablonu modelin tokenizer'ından alınır (apply_chat_template).
- Ağ veya ücretli API kullanmaz; model ağırlıkları Hugging Face'ten bir kez indirilir.
- `transformers` ve `torch` yalnızca model yüklenirken içe aktarılır; testlerde sahte (stub) nesneler verilebilir.

Bu modül bu geliştirme ortamında GERÇEK bir modelle çalıştırılmamıştır (GPU ve Hugging Face erişimi yok);
yalnızca sahte tokenizer/model ile birim testleri yapılmıştır.
"""
from __future__ import annotations

import time
from typing import Optional

from .llm_backends import LLMBackend, LLMResponse

QUANTIZATIONS = (None, "4bit")


class HFChatBackend(LLMBackend):
    is_mock = False

    def __init__(self, model_id: str = "Qwen/Qwen2.5-1.5B-Instruct", max_new_tokens: int = 160,
                 tokenizer=None, model=None, device: Optional[str] = None, dtype: str = "float16",
                 revision: Optional[str] = None, quantization: Optional[str] = None):
        if quantization not in QUANTIZATIONS:
            raise ValueError(f"quantization {QUANTIZATIONS} içinden olmalı: {quantization!r}")
        self.model_id, self.max_new_tokens = model_id, max_new_tokens
        self.name = f"hf:{model_id}"
        self.quantization = quantization
        if tokenizer is None or model is None:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            device = device or ("cuda" if torch.cuda.is_available() else "cpu")
            tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision)
            if quantization == "4bit":
                # bitsandbytes NF4; hesaplama dtype'ı --dtype ile aynı. Yalnızca CUDA'da çalışır.
                from transformers import BitsAndBytesConfig
                if device != "cuda":
                    raise ValueError("4bit nicemleme yalnızca CUDA cihazında desteklenir")
                qcfg = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                          bnb_4bit_compute_dtype=getattr(torch, dtype))
                model = AutoModelForCausalLM.from_pretrained(model_id, quantization_config=qcfg, device_map={"": 0},
                                                             revision=revision)
            else:
                model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=getattr(torch, dtype),
                                                             revision=revision).to(device)
            model.eval()
        self.tok, self.model = tokenizer, model
        # Gerçekte yüklenen ağırlıkların HF commit'i (çalıştırma yapılandırmasına yazılır; devamda karşılaştırılır).
        self.commit = getattr(getattr(model, "config", None), "_commit_hash", None) or revision
        self.device = device or getattr(model, "device", "cpu")

    def generate(self, prompt: str, message_id: str, message_text: str) -> LLMResponse:
        t0 = time.perf_counter()
        try:
            chat = self.tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=False,
                                                add_generation_prompt=True)
            inputs = self.tok(chat, return_tensors="pt")
            if hasattr(inputs, "to"):
                inputs = inputs.to(self.device)
            n_in = int(inputs["input_ids"].shape[1])
            pad = getattr(self.tok, "pad_token_id", None)
            if pad is None:
                pad = getattr(self.tok, "eos_token_id", None)
            out = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False, pad_token_id=pad)
            new_tokens = out[0][n_in:]
            text = self.tok.decode(new_tokens, skip_special_tokens=True)
            return LLMResponse(text=text, latency_s=time.perf_counter() - t0, prompt_tokens=n_in,
                               completion_tokens=int(len(new_tokens)))
        except Exception as e:                       # pipeline bunu güvenli geri dönüşe çevirir
            return LLMResponse(text=None, latency_s=time.perf_counter() - t0, error=f"exception:{type(e).__name__}")
