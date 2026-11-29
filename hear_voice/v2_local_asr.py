"""Local Mac open-weight STT engine wrapper (US$0) for AfriVal 1.0 V2 tuning and Hear evaluation.

Supports:
  1. `facebook/mms-1b-all` (Meta, CC BY-NC 4.0) — ALL 10 languages via ISO-639-3 adapters.
  2. `mlx-community/whisper-large-v3-turbo` (OpenAI weights, MIT) — 7 Whisper-native languages
     (`am, ha, sw, yo, en, fr, ar`) accelerated on Apple Silicon MLX Metal GPU.

Caches every utterance transcript cleanly under `_scratch/voice/v2_cache/stt/`.
"""
from __future__ import annotations

import json
import pathlib
import time
from typing import Any

import numpy as np
import soundfile as sf

LANG_TO_MMS_ISO3: dict[str, str] = {
    "am": "amh",
    "ha": "hau",
    "ig": "ibo",
    "rw": "kin",
    "sw": "swh",
    "yo": "yor",
    "zu": "zul",
    "en": "eng",
    "fr": "fra",
    "ar": "ara",
}

WHISPER_NATIVE_LANGS: frozenset[str] = frozenset({"am", "ha", "sw", "yo", "en", "fr", "ar"})
WHISPER_REPO = "mlx-community/whisper-large-v3-turbo"


class LocalMMSEngine:
    """Persistent in-process `facebook/mms-1b-all` instance switching language adapters cheaply."""

    def __init__(self, device: str | None = None):
        import torch
        from transformers import AutoProcessor, Wav2Vec2ForCTC

        self._torch = torch
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
        self.processor = AutoProcessor.from_pretrained("facebook/mms-1b-all")
        self.model = Wav2Vec2ForCTC.from_pretrained("facebook/mms-1b-all").to(self.device)
        self.model.eval()
        self._current_iso3: str | None = None

    def set_lang(self, lang: str) -> str:
        iso3 = LANG_TO_MMS_ISO3[lang]
        if self._current_iso3 != iso3:
            self.processor.tokenizer.set_target_lang(iso3)
            self.model.load_adapter(iso3)
            self.model.to(self.device)
            self.model.eval()
            self._current_iso3 = iso3
        return iso3

    def transcribe_file(self, wav_path: pathlib.Path, lang: str) -> dict[str, Any]:
        self.set_lang(lang)
        t0 = time.perf_counter()
        wav, sr = sf.read(str(wav_path), dtype="float32")
        if wav.ndim > 1:
            wav = np.mean(wav, axis=1)
        # Normalize peak gently to match adapter expectations
        mx = float(np.max(np.abs(wav))) if wav.size else 0.0
        if mx > 1e-5:
            wav = (wav / mx * 0.90).astype(np.float32)
        inputs = self.processor(wav, sampling_rate=sr, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with self._torch.no_grad():
            logits = self.model(**inputs).logits
        ids = self._torch.argmax(logits, dim=-1)[0]
        text = self.processor.decode(ids)
        dt = round(time.perf_counter() - t0, 4)
        return {"text": text, "latency_s": dt, "cost_usd": 0.0, "error": None}


class LocalMLXWhisperEngine:
    """Apple Silicon Metal-accelerated `mlx-community/whisper-large-v3-turbo` runner (US$0)."""

    def __init__(self, repo: str = WHISPER_REPO):
        import mlx_whisper
        from huggingface_hub import snapshot_download

        self._mlx_whisper = mlx_whisper
        self.repo = repo
        # Resolve local snapshot path ONCE so mlx_whisper never hits HF Hub on every clip (6x speedup!)
        try:
            self.local_path = snapshot_download(repo, local_files_only=True)
        except Exception:
            self.local_path = snapshot_download(repo)

    def transcribe_file(self, wav_path: pathlib.Path, lang: str) -> dict[str, Any]:
        t0 = time.perf_counter()
        res = self._mlx_whisper.transcribe(
            str(wav_path),
            path_or_hf_repo=self.local_path,
            language=lang,
            temperature=0.0,
            condition_on_previous_text=False,
        )
        dt = round(time.perf_counter() - t0, 4)
        text = str((res or {}).get("text") or "").strip()
        return {"text": text, "latency_s": dt, "cost_usd": 0.0, "error": None}


def transcribe_batch_cached(
    engine: LocalMMSEngine | LocalMLXWhisperEngine,
    rec_id: str,
    lang: str,
    condition: str,
    items: list[tuple[str, pathlib.Path]],
    cache_root: pathlib.Path,
) -> dict[str, dict[str, Any]]:
    """Transcribe a list of `(utt_id, wav_path)` pairs using local engine with JSON disk caching."""
    safe_rec = rec_id.replace("/", "__")
    cdir = cache_root / "stt" / safe_rec / lang / condition
    cdir.mkdir(parents=True, exist_ok=True)
    out: dict[str, dict[str, Any]] = {}
    for utt_id, wav_path in items:
        cfile = cdir / f"{utt_id}.json"
        if cfile.exists():
            rec = json.loads(cfile.read_text(encoding="utf-8"))
            if rec.get("error") is None:
                out[utt_id] = rec
                continue
        res = engine.transcribe_file(wav_path, lang)
        res["utt_id"] = utt_id
        res["model"] = rec_id
        res["lang"] = lang
        res["condition"] = condition
        cfile.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        out[utt_id] = res
    return out
