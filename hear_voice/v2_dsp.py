"""Deterministic channel and background-noise degradation pipeline for AfriVal 1.0 V2.

Implements the pre-committed `v2_cert_spec.json` DSP grid strictly with `ffmpeg` + `numpy`/`scipy`:
  - Active-speech RMS normalization to -20 dBFS (top-70% frame energy so silences never skew SNR).
  - Pure algorithmic background noise synthesis (`none`, `pink_ambient`, `babble_modulated`) seeded
    deterministically from `20261127 + utt_id` (zero copyrighted third-party audio assets).
  - 4 telephony / mobile-chat channel profiles (`clean_16k`, `whatsapp_opus_12k`, `pstn_ulaw_8k`,
    `gsm_narrow_8k`) producing standardized 16 kHz mono 16-bit PCM WAV output.
  - Also provides TTS prompt text sanitization (stripping corpus tags like `<hesitation>`) and
    measured real-recording speaking-rate statistics (`words_per_sec`, `chars_per_sec`).
"""
from __future__ import annotations

import hashlib
import math
import pathlib
import re
import subprocess
import tempfile
from typing import Any, Sequence

import numpy as np
import soundfile as sf
from scipy import signal

TARGET_SR = 16000
TARGET_RMS_DBFS = -20.0
SEED_BASE = 20261127

_TAG_STRIP_RE = re.compile(
    r"<[^>]{1,40}>|\[[^\]]{1,40}\]|\((?:laughter|noise|music|cough|inaudible|unintelligible|applause|crosstalk)\)",
    re.I,
)

# Pre-committed discrete channel profiles matching v2_cert_spec.json
CHANNEL_PROFILES: dict[str, dict[str, str]] = {
    "clean_16k": {
        "ffmpeg_filter": "anull",
        "codec_roundtrip": "none",
    },
    "whatsapp_opus_12k": {
        "ffmpeg_filter": "highpass=f=120,lowpass=f=7000",
        "codec_roundtrip": "libopus:12k",
    },
    "pstn_ulaw_8k": {
        "ffmpeg_filter": "highpass=f=300,lowpass=f=3400",
        "codec_roundtrip": "8kHz:pcm_mulaw",
    },
    "gsm_narrow_8k": {
        "ffmpeg_filter": "highpass=f=340,lowpass=f=3200,acompressor=threshold=-18dB:ratio=3:attack=10:release=100",
        "codec_roundtrip": "8kHz:pcm_mulaw",
    },
}

# Ordered discrete monotone difficulty ladder strictly inside v2_cert_spec.json grid
# Each tuple is (channel_profile, noise_type, snr_db)
TUNING_GRID_LADDER: list[tuple[str, str, float | None]] = [
    ("clean_16k", "none", None),
    ("whatsapp_opus_12k", "none", None),
    ("pstn_ulaw_8k", "none", None),
    ("whatsapp_opus_12k", "pink_ambient", 20.0),
    ("pstn_ulaw_8k", "pink_ambient", 20.0),
    ("whatsapp_opus_12k", "pink_ambient", 15.0),
    ("pstn_ulaw_8k", "pink_ambient", 15.0),
    ("pstn_ulaw_8k", "babble_modulated", 15.0),
    ("pstn_ulaw_8k", "pink_ambient", 12.0),
    ("pstn_ulaw_8k", "babble_modulated", 12.0),
    ("gsm_narrow_8k", "pink_ambient", 12.0),
    ("pstn_ulaw_8k", "babble_modulated", 9.0),
    ("gsm_narrow_8k", "babble_modulated", 9.0),
    ("pstn_ulaw_8k", "babble_modulated", 6.0),
    ("gsm_narrow_8k", "babble_modulated", 6.0),
    ("gsm_narrow_8k", "babble_modulated", 3.0),
]


def sanitize_for_tts(text: str) -> str:
    """Remove corpus annotation markup (e.g. `<hesitation>`, `[noise]`) before calling TTS."""
    s = _TAG_STRIP_RE.sub(" ", str(text or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _seed_for_utt(utt_id: str, noise_type: str) -> int:
    digest = hashlib.sha256(f"{SEED_BASE}:{utt_id}:{noise_type}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def active_speech_rms(wav: np.ndarray, sr: int = TARGET_SR) -> float:
    """Compute RMS over the top-70% highest-energy 20ms frames (speech-active RMS)."""
    if wav.size == 0:
        return 1e-6
    frame_len = max(1, int(0.02 * sr))
    n_frames = max(1, len(wav) // frame_len)
    trimmed = wav[: n_frames * frame_len].reshape(n_frames, frame_len)
    energies = np.mean(trimmed * trimmed, axis=1)
    energies_sorted = np.sort(energies)
    start = int(0.30 * len(energies_sorted))
    active = energies_sorted[start:]
    mean_e = float(np.mean(active)) if active.size > 0 else float(np.mean(energies))
    return max(math.sqrt(max(mean_e, 1e-12)), 1e-6)


def normalize_rms(wav: np.ndarray, target_dbfs: float = TARGET_RMS_DBFS, sr: int = TARGET_SR) -> np.ndarray:
    """Normalize active-speech RMS to `target_dbfs` with soft peak safety limiting."""
    x = np.asarray(wav, dtype=np.float32)
    rms = active_speech_rms(x, sr=sr)
    target_rms = 10.0 ** (target_dbfs / 20.0)
    y = x * (target_rms / rms)
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0.98:
        y = y * (0.98 / peak)
    return y.astype(np.float32)


def _synthesize_noise(n_samples: int, noise_type: str, seed: int, sr: int = TARGET_SR) -> np.ndarray:
    """Generate deterministic algorithmic background noise (`pink_ambient` or `babble_modulated`)."""
    rng = np.random.default_rng(seed)
    white = rng.standard_normal(n_samples).astype(np.float64)

    if noise_type == "pink_ambient":
        # 1/f spectral shaping in frequency domain
        freqs = np.fft.rfftfreq(n_samples, d=1.0 / sr)
        spec = np.fft.rfft(white)
        scale = np.ones_like(freqs)
        scale[1:] = 1.0 / np.sqrt(freqs[1:] / 100.0 + 1.0)
        pink = np.fft.irfft(spec * scale, n=n_samples)
        # Gentle slow room-ambience breathing modulation (0.4-1.2 Hz)
        t = np.arange(n_samples, dtype=np.float64) / sr
        env = 0.85 + 0.15 * np.sin(2.0 * math.pi * (0.55 + 0.3 * rng.random()) * t + rng.random() * 6.28)
        out = pink * env
    elif noise_type == "babble_modulated":
        # Sum 5 independent speech-band (250-3200 Hz) syllable-rate (3-6 Hz) modulated streams
        sos = signal.butter(4, [250.0, 3200.0], btype="bandpass", fs=sr, output="sos")
        t = np.arange(n_samples, dtype=np.float64) / sr
        acc = np.zeros(n_samples, dtype=np.float64)
        for _ in range(5):
            w_i = signal.sosfilt(sos, rng.standard_normal(n_samples))
            f_syl = 2.8 + 3.2 * rng.random()
            f_phr = 0.35 + 0.65 * rng.random()
            ph1, ph2 = rng.random() * 6.28, rng.random() * 6.28
            env = np.maximum(0.15, 0.55 + 0.45 * np.sin(2.0 * math.pi * f_syl * t + ph1))
            env *= np.maximum(0.20, 0.60 + 0.40 * np.sin(2.0 * math.pi * f_phr * t + ph2))
            acc += w_i * env
        # Blend 25% broadband pink street hum
        freqs = np.fft.rfftfreq(n_samples, d=1.0 / sr)
        spec = np.fft.rfft(white)
        scale = np.ones_like(freqs)
        scale[1:] = 1.0 / np.sqrt(freqs[1:] / 120.0 + 1.0)
        pink = np.fft.irfft(spec * scale, n=n_samples)
        acc = acc / (np.std(acc) + 1e-8)
        pink = pink / (np.std(pink) + 1e-8)
        out = 0.78 * acc + 0.22 * pink
    else:
        raise ValueError(f"Unknown noise_type: {noise_type}")

    rms = float(np.sqrt(np.mean(out * out))) + 1e-12
    return (out / rms).astype(np.float32)


def _apply_ffmpeg_channel(in_wav: pathlib.Path, out_wav: pathlib.Path, channel_profile: str) -> None:
    if channel_profile not in CHANNEL_PROFILES:
        raise ValueError(f"Unknown channel_profile: {channel_profile}")
    spec = CHANNEL_PROFILES[channel_profile]
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    codec_rt = spec["codec_roundtrip"]
    flt = spec["ffmpeg_filter"]

    if codec_rt == "none":
        # Direct copy/ensure 16k mono s16le
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(in_wav), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
            check=True,
        )
        return

    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        if codec_rt == "8kHz:pcm_mulaw":
            mid = tdp / "mid.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(in_wav), "-ar", "8000", "-ac", "1",
                    "-af", flt, "-c:a", "pcm_mulaw", str(mid),
                ],
                check=True,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(mid), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav),
                ],
                check=True,
            )
        elif codec_rt == "libopus:12k":
            mid = tdp / "mid.ogg"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(in_wav), "-ar", "16000", "-ac", "1",
                    "-af", flt, "-c:a", "libopus", "-b:a", "12k", "-application", "voip", str(mid),
                ],
                check=True,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(mid), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav),
                ],
                check=True,
            )
        else:
            raise ValueError(f"Unsupported codec_roundtrip: {codec_rt}")


def degrade_wav(
    src_wav: pathlib.Path,
    dst_wav: pathlib.Path,
    *,
    utt_id: str,
    channel_profile: str,
    noise_type: str,
    snr_db: float | None,
) -> pathlib.Path:
    """Apply active-RMS normalization, deterministic additive noise at `snr_db`, and channel codec."""
    if dst_wav.exists() and dst_wav.stat().st_size > 1000:
        return dst_wav
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    wav, sr = sf.read(str(src_wav), dtype="float32")
    if wav.ndim > 1:
        wav = np.mean(wav, axis=1)
    if sr != TARGET_SR:
        # Resample via ffmpeg first
        with tempfile.TemporaryDirectory() as td:
            tmp16 = pathlib.Path(td) / "tmp16.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_wav), "-ar", str(TARGET_SR), "-ac", "1", "-c:a", "pcm_s16le", str(tmp16)],
                check=True,
            )
            wav, sr = sf.read(str(tmp16), dtype="float32")

    wav = normalize_rms(wav, TARGET_RMS_DBFS, sr=TARGET_SR)
    if noise_type != "none" and snr_db is not None:
        s_rms = active_speech_rms(wav, sr=TARGET_SR)
        noise = _synthesize_noise(len(wav), noise_type, _seed_for_utt(utt_id, noise_type), sr=TARGET_SR)
        n_target_rms = s_rms / (10.0 ** (float(snr_db) / 20.0))
        mixed = wav + noise * n_target_rms
        peak = float(np.max(np.abs(mixed))) if mixed.size else 0.0
        if peak > 0.98:
            mixed = mixed * (0.98 / peak)
        wav = mixed.astype(np.float32)

    with tempfile.TemporaryDirectory() as td:
        pre = pathlib.Path(td) / "pre.wav"
        sf.write(str(pre), wav, TARGET_SR, subtype="PCM_16")
        _apply_ffmpeg_channel(pre, dst_wav, channel_profile)
    return dst_wav


def ffmpeg_command_description(channel_profile: str, noise_type: str, snr_db: float | None) -> str:
    spec = CHANNEL_PROFILES[channel_profile]
    return (
        f"normalize_active_rms(-20dBFS) -> add_noise(type={noise_type}, snr_db={snr_db}, seed=20261127) -> "
        f"ffmpeg(af='{spec['ffmpeg_filter']}', codec_roundtrip='{spec['codec_roundtrip']}', out=16kHz_mono_s16le)"
    )


def compute_speaking_rates(clips: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Compute real-speech words/sec and chars/sec percentiles from real judging clips (for V4/V5 60s bound)."""
    wps_list: list[float] = []
    cps_list: list[float] = []
    for c in clips:
        dur = float(c.get("duration_s") or 0.0)
        norm = str(c.get("norm_text") or "").strip()
        if dur <= 0.2 or not norm:
            continue
        words = norm.split()
        wps_list.append(len(words) / dur)
        cps_list.append(len(norm) / dur)

    def _stats(vals: list[float]) -> dict[str, float]:
        if not vals:
            return {"mean": 0.0, "median": 0.0, "p75": 0.0, "p90": 0.0}
        arr = np.array(vals, dtype=np.float64)
        return {
            "mean": round(float(np.mean(arr)), 4),
            "median": round(float(np.median(arr)), 4),
            "p75": round(float(np.percentile(arr, 75)), 4),
            "p90": round(float(np.percentile(arr, 90)), 4),
        }

    wps = _stats(wps_list)
    cps = _stats(cps_list)
    return {
        "n_clips": len(wps_list),
        "words_per_sec": wps,
        "chars_per_sec": cps,
        "implied_60s_words_at_median": round(wps["median"] * 60.0, 1),
        "implied_60s_chars_at_median": round(cps["median"] * 60.0, 1),
    }
