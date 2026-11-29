#!/usr/bin/env python3
"""AfriVal 1.0 Stage II — Voice V2 Runner (Hear + Synthetic-Caller Certification).

Executes the pre-committed V2 pass rule (`v2_pass_rule.md`, `v2_cert_spec.json`, commit d53d502):
  1. Tuning half (strictly speaker-disjoint from judging half):
     - Selects a deterministic 40-clip stratified subset (20 number-bearing + 20 non-number).
     - Synthesizes twins on Google (`google/gemini-3.8-flash-tts`) and ElevenLabs (`elevenlabs/eleven-v4-turbo`),
       rotating 4 stock voices each (ZERO real-speaker cloning).
     - Tunes `(channel_profile, noise_type, snr_db)` strictly on local Mac open-weight STTs (US$0:
       `facebook/mms-1b-all` + `mlx-community/whisper-large-v3-turbo` where supported) and FREEZES the
       chosen DSP setting in `v2_channel_freeze.json` BEFORE any paid judging call.
     - Runs a 1-clip language probe + 30-clip real tuning evaluation across paid OpenRouter STTs to
       declare the lowest-WER cloud recognizer per language (`VOICE_PLAN.md` §3).
  2. Judging half (100% of all staged judging clips):
     - Synthesizes twins on Google and ElevenLabs, applies the frozen DSP setting identically to both.
     - Runs all accepted paid OpenRouter STTs + both local open-weight STTs on real and synthetic clips,
       strictly enforcing V6 extended own-maker exclusion (no recognizer scored on own-maker voices).
     - Runs all 4 working audio-capable roster models (`neon4`, `carbon4`, `hydro4`, `flash38`) on real
       judging clips for `Hear`.
     - Evaluates Clauses 1, 2, and 3 via `voice_metrics.evaluate_v2_certification` and records measured
       real speaking rates (`words_per_sec`, `chars_per_sec`).

Strictly guarded by `Stage2CostGuard(lane="voice", step="V2", forecast_usd=40.0, step_cap_usd=52.0,
stop_multiplier=2.0, reserve_usd=3.0)`. Every API call is disk-cached under `_scratch/voice/v2_cache/`
for zero-waste resumability.
"""
from __future__ import annotations

import argparse
import base64
import collections
import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "benchmark"))
sys.path.insert(0, str(REPO / "workstreams/_general/explorations/2026-11-27-stage2"))

from v1 import orclient  # noqa: E402
from ledger import Stage2CostGuard, summarize_ledger  # noqa: E402
import voice_metrics as vm  # noqa: E402
import v2_dsp  # noqa: E402
import v2_local_asr  # noqa: E402

CACHE_ROOT = REPO / "_scratch/voice/v2_cache"
MANIFEST_PATH = HERE / "anchor_manifest.json"
SPEC_PATH = HERE / "v2_cert_spec.json"
FREEZE_PATH = HERE / "v2_channel_freeze.json"
RESULTS_PATH = HERE / "v2_results.json"

BASE = "https://openrouter.ai/api/v1"
SEED = 20261127
TUNE_SUBSET_N = 40
TUNE_STT_DECL_N = 30

LANG_META: dict[str, dict[str, str]] = {
    "am": {"name": "Amharic", "tts_instr": "Speak clearly and naturally in Ethiopian Amharic at a normal conversational pace."},
    "ha": {"name": "Hausa", "tts_instr": "Speak clearly and naturally in Nigerian Hausa at a normal conversational pace."},
    "ig": {"name": "Igbo", "tts_instr": "Speak clearly and naturally in Nigerian Igbo at a normal conversational pace."},
    "rw": {"name": "Kinyarwanda", "tts_instr": "Speak clearly and naturally in Rwandan Kinyarwanda at a normal conversational pace."},
    "sw": {"name": "Swahili", "tts_instr": "Speak clearly and naturally in Kenyan Swahili at a normal conversational pace."},
    "yo": {"name": "Yoruba", "tts_instr": "Speak clearly and naturally in Nigerian Yoruba at a normal conversational pace."},
    "zu": {"name": "isiZulu", "tts_instr": "Speak clearly and naturally in South African isiZulu at a normal conversational pace."},
    "en": {"name": "English", "tts_instr": "Speak clearly and naturally in Nigerian African English at a normal conversational pace."},
    "fr": {"name": "French", "tts_instr": "Speak clearly and naturally in West African French at a normal conversational pace."},
    "ar": {"name": "Egyptian Arabic", "tts_instr": "Speak clearly and naturally in colloquial Egyptian Arabic at a normal conversational pace."},
}

TTS_ENGINES: dict[str, dict[str, Any]] = {
    "google": {
        "model": "google/gemini-3.8-flash-tts",
        "voices": ["Kore", "Puck", "Aoede", "Charon"],
        "format": "wav",
        "est_cost_per_1k_chars": 0.020,
    },
    "elevenlabs": {
        "model": "elevenlabs/eleven-v4-turbo",
        "voices": ["sarah", "george", "alice", "daniel"],
        "format": "mp3",
        "est_cost_per_1k_chars": 0.040,
    },
}

# Pre-committed paid STT recognizers from v2_cert_spec.json
PAID_STT_SPECS: list[dict[str, Any]] = [
    {"id": "elevenlabs/scribe-v2", "maker": "elevenlabs", "langs": None, "auto_fallback": True},
    {"id": "openai/gpt-transcribe", "maker": "openai", "langs": None, "auto_fallback": True},
    {"id": "openai/whisper-large-v3", "maker": "openai", "langs": {"am", "ha", "sw", "yo", "en", "fr", "ar"}, "auto_fallback": False},
    {"id": "google/chirp-3", "maker": "google", "langs": None, "auto_fallback": True},
    {"id": "google/gemini-3.5-transcribe", "maker": "google", "langs": None, "auto_fallback": True},
    {"id": "meta/muse-voice-transcribe-1.0", "maker": "meta", "langs": None, "auto_fallback": True},
    {"id": "microsoft/mai-transcribe-2", "maker": "microsoft", "langs": None, "auto_fallback": True},
    {"id": "deepgram/nova-3", "maker": "deepgram", "langs": {"sw", "en", "fr", "ar"}, "auto_fallback": False},
    {"id": "mistralai/voxtral-small-transcribe-3-0", "maker": "mistral", "langs": {"en", "fr", "ar"}, "auto_fallback": False},
    {"id": "assemblyai/universal-3-6-pro", "maker": "assemblyai", "langs": {"en", "fr", "ar"}, "auto_fallback": False},
]

# Pre-committed 4 live-working audio-capable roster models (V1 verified)
ROSTER_AUDIO_SPECS: list[dict[str, Any]] = [
    {"roster_id": "neon4", "canonical_slug": "google/gemini-4-neon-20261118", "maker": "google", "provider": "google-ai-studio"},
    {"roster_id": "carbon4", "canonical_slug": "google/gemini-4-carbon-20261110", "maker": "google", "provider": "google-vertex/global"},
    {"roster_id": "hydro4", "canonical_slug": "google/gemini-4-hydrogen-20261112", "maker": "google", "provider": "google-ai-studio"},
    {"roster_id": "flash38", "canonical_slug": "google/gemini-3.8-flash-20260902", "maker": "google", "provider": "google-ai-studio"},
]

_file_lock = threading.Lock()


def _det_hash_int(s: str) -> int:
    return int.from_bytes(hashlib.sha256(f"{SEED}:{s}".encode("utf-8")).digest()[:4], "big")


def _or_post(path: str, payload: dict[str, Any], timeout: float = 95.0) -> tuple[int, dict[str, str], bytes]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method="POST",
        headers={
            "Authorization": "Bearer " + orclient.api_key(),
            "Content-Type": "application/json",
            "X-Title": "AfriVal v1 V2",
            "X-OpenRouter-Metadata": "enabled",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as e:
        hdrs = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
        return e.code, hdrs, e.read()


def _convert_bytes_to_16k_wav(raw_audio: bytes, dst_wav: pathlib.Path) -> float:
    import soundfile as sf
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(dst_wav)],
        input=raw_audio,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg tts decode failed: {proc.stderr.decode('utf-8', errors='replace')[:200]}")
    return float(sf.info(str(dst_wav)).duration)


def _select_stratified_subset(clips: list[dict[str, Any]], n_target: int, lang: str) -> list[dict[str, Any]]:
    """Deterministic speaker-diverse subset balanced 50/50 between number-bearing and non-number clips."""
    if len(clips) <= n_target:
        return list(clips)
    nums = sorted([c for c in clips if c["has_numbers"]], key=lambda x: _det_hash_int(f"sub:{lang}:{x['utt_id']}"))
    non = sorted([c for c in clips if not c["has_numbers"]], key=lambda x: _det_hash_int(f"sub:{lang}:{x['utt_id']}"))

    def _round_robin(pool: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
        by_spk: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
        for item in pool:
            by_spk[item["speaker_id"]].append(item)
        spks = sorted(by_spk.keys(), key=lambda s: _det_hash_int(f"subspk:{lang}:{s}"))
        out = []
        while len(out) < k and spks:
            nxt = []
            for s in spks:
                if len(out) >= k:
                    break
                if by_spk[s]:
                    out.append(by_spk[s].pop(0))
                if by_spk[s]:
                    nxt.append(s)
            spks = nxt
        return out

    half_n = min(n_target // 2, len(nums))
    p_num = _round_robin(nums, half_n)
    p_non = _round_robin(non, n_target - half_n)
    # Interleave number-bearing and non-number clips so any prefix (e.g. coarse [:20]) stays 50/50 stratified!
    picked: list[dict[str, Any]] = []
    for i in range(max(len(p_num), len(p_non))):
        if i < len(p_num):
            picked.append(p_num[i])
        if i < len(p_non):
            picked.append(p_non[i])
    return picked[:n_target]


# ---------------------------------------------------------------------------
# Paid TTS synthesis (with caching, stock voice rotation, and CostGuard)
# ---------------------------------------------------------------------------

def synthesize_clip(
    guard: Stage2CostGuard,
    maker: str,
    lang: str,
    clip: dict[str, Any],
) -> pathlib.Path:
    utt_id = clip["utt_id"]
    out_dir = CACHE_ROOT / "tts" / maker / lang
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"{utt_id}.wav"
    meta_path = out_dir / f"{utt_id}.meta.json"
    if wav_path.exists() and wav_path.stat().st_size > 1000 and meta_path.exists():
        return wav_path

    eng = TTS_ENGINES[maker]
    model = eng["model"]
    voices = eng["voices"]
    voice = voices[_det_hash_int(f"{maker}:{utt_id}") % len(voices)]
    text = v2_dsp.sanitize_for_tts(clip["text"])
    if not text:
        raise ValueError(f"Empty TTS text for {utt_id}")

    payload: dict[str, Any] = {
        "model": model,
        "input": text,
        "voice": voice,
        "response_format": eng["format"],
        "output_delivery": "url",
    }
    if maker == "google":
        payload["instructions"] = LANG_META[lang]["tts_instr"]

    last_err = None
    lim = orclient._limiters.get(model)
    for att in range(10):
        guard.check_key_reserve()
        if lim is not None:
            lim.acquire()
        t0 = time.perf_counter()
        try:
            st, hdrs, rb = _or_post("/audio/speech", payload, timeout=95.0)
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)[:200]}"
            time.sleep(2.0 * min(att + 1, 5))
            continue
        dt = round(time.perf_counter() - t0, 3)
        gen_id = hdrs.get("x-generation-id") or hdrs.get("x-openrouter-generation-id")

        if st == 402 or orclient.is_credit_error(rb.decode("utf-8", errors="replace")[:300]):
            guard.record(model=model, endpoint="/api/v1/audio/speech", cost_usd=0.0, error=f"HTTP {st}: credit error")
            raise orclient.InsufficientCreditError(f"TTS credit error HTTP {st}")

        if st == 200:
            ct = hdrs.get("content-type", "")
            cost_usd = None
            raw_aud = b""
            try:
                if "json" in ct or rb[:1] == b"{":
                    rj = json.loads(rb.decode("utf-8", errors="replace"))
                    gen_id = gen_id or rj.get("id") or rj.get("generation_id")
                    u = rj.get("usage") or {}
                    if isinstance(u, dict) and u.get("cost") is not None:
                        cost_usd = float(u["cost"])
                    url = rj.get("url") or (rj.get("data") or {}).get("url")
                    if url:
                        with urllib.request.urlopen(url, timeout=45) as ar:
                            raw_aud = ar.read()
                elif len(rb) > 200:
                    raw_aud = rb
                if len(raw_aud) < 200:
                    last_err = f"HTTP 200 tiny audio ({len(raw_aud)}B)"
                    time.sleep(2.0 * min(att + 1, 5))
                    continue

                dur = _convert_bytes_to_16k_wav(raw_aud, wav_path)
                if cost_usd is None and gen_id:
                    grec = orclient.fetch_generation(gen_id, retries=3, initial_delay_s=0.5)
                    if isinstance(grec, dict) and grec.get("total_cost") is not None:
                        cost_usd = float(grec["total_cost"])
                cost_exact = cost_usd is not None
                if cost_usd is None:
                    cost_usd = round((len(text) / 1000.0) * eng["est_cost_per_1k_chars"], 6)

                guard.record(
                    model=model,
                    endpoint="/api/v1/audio/speech",
                    cost_usd=cost_usd,
                    meta={"utt_id": utt_id, "lang": lang, "maker": maker, "voice": voice, "chars": len(text), "duration_s": round(dur, 3), "generation_id": gen_id, "cost_exact": cost_exact},
                )
                meta_path.write_text(json.dumps({
                    "utt_id": utt_id, "lang": lang, "maker": maker, "model": model, "voice": voice,
                    "chars": len(text), "duration_s": round(dur, 3), "cost_usd": cost_usd, "cost_exact": cost_exact,
                    "latency_s": dt, "generation_id": gen_id,
                }, ensure_ascii=False), encoding="utf-8")
                return wav_path
            except Exception as e:
                wav_path.unlink(missing_ok=True)
                last_err = f"decode/fetch error: {type(e).__name__}: {str(e)[:200]}"
                time.sleep(2.0 * min(att + 1, 5))
                continue
        elif st in (429, 500, 502, 503, 504, 520, 522, 524):
            last_err = f"HTTP {st}: {rb.decode('utf-8', errors='replace')[:200]}"
            wait_s = (8.0 + (att * 3.0)) if st == 429 else min(20.0, 2.5 * (2 ** min(att, 3)))
            time.sleep(wait_s)
            continue
        else:
            last_err = f"HTTP {st}: {rb.decode('utf-8', errors='replace')[:250]}"
            guard.record(model=model, endpoint="/api/v1/audio/speech", cost_usd=0.0, meta={"utt_id": utt_id, "lang": lang, "maker": maker}, error=last_err)
            raise RuntimeError(f"TTS fatal {maker}/{lang}/{utt_id}: {last_err}")

    guard.record(model=model, endpoint="/api/v1/audio/speech", cost_usd=0.0, meta={"utt_id": utt_id, "lang": lang, "maker": maker}, error=last_err)
    raise RuntimeError(f"TTS failed after retries {maker}/{lang}/{utt_id}: {last_err}")


def synthesize_batch(
    guard: Stage2CostGuard,
    maker: str,
    lang: str,
    clips: list[dict[str, Any]],
    max_workers: int = 16,
) -> dict[str, pathlib.Path]:
    # Respect Google TTS 20 RPM rate limit cleanly with 4 workers (queued smoothly through RateLimiter)
    eff_w = 4 if maker == "google" else max_workers
    out: dict[str, pathlib.Path] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=eff_w) as ex:
        futs = {ex.submit(synthesize_clip, guard, maker, lang, c): c["utt_id"] for c in clips}
        for f in concurrent.futures.as_completed(futs):
            uid = futs[f]
            out[uid] = f.result()
    return out


# ---------------------------------------------------------------------------
# Paid STT transcription (with caching, 1-clip lang probe, and CostGuard)
# ---------------------------------------------------------------------------

def transcribe_paid_one(
    guard: Stage2CostGuard,
    rec_id: str,
    lang: str,
    condition: str,
    utt_id: str,
    wav_path: pathlib.Path,
    *,
    send_language: bool = True,
) -> dict[str, Any]:
    safe_rec = rec_id.replace("/", "__")
    cdir = CACHE_ROOT / "stt" / safe_rec / lang / condition
    cdir.mkdir(parents=True, exist_ok=True)
    cfile = cdir / f"{utt_id}.json"
    if cfile.exists():
        rec = json.loads(cfile.read_text(encoding="utf-8"))
        if rec.get("error") is None:
            return rec

    b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    payload: dict[str, Any] = {
        "model": rec_id,
        "input_audio": {"data": b64, "format": "wav"},
    }
    if send_language:
        payload["language"] = lang

    last_err = None
    # Honor per-model rate limiter if configured (e.g. google/gemini-3.5-transcribe new-account-rpm)
    lim = orclient._limiters.get(rec_id)
    for att in range(6):
        guard.check_key_reserve()
        if lim is not None:
            lim.acquire()
        t0 = time.perf_counter()
        try:
            st, hdrs, rb = _or_post("/audio/transcriptions", payload, timeout=80.0)
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)[:200]}"
            time.sleep(2.0 * (att + 1))
            continue
        dt = round(time.perf_counter() - t0, 4)
        gen_id = hdrs.get("x-generation-id") or hdrs.get("x-openrouter-generation-id")

        if st == 402 or orclient.is_credit_error(rb.decode("utf-8", errors="replace")[:300]):
            guard.record(model=rec_id, endpoint="/api/v1/audio/transcriptions", cost_usd=0.0, error=f"HTTP {st}: credit error")
            raise orclient.InsufficientCreditError(f"STT credit error HTTP {st}")

        if st == 200:
            body = json.loads(rb.decode("utf-8", errors="replace"))
            txt = str(body.get("text") or "").strip()
            usage = body.get("usage") or {}
            gen_id = gen_id or body.get("id")
            cost_usd = None
            if isinstance(usage, dict) and usage.get("cost") is not None:
                cost_usd = float(usage["cost"])
            elif gen_id:
                grec = orclient.fetch_generation(gen_id, retries=3, initial_delay_s=0.5)
                if isinstance(grec, dict) and grec.get("total_cost") is not None:
                    cost_usd = float(grec["total_cost"])
            guard.record(
                model=rec_id,
                endpoint="/api/v1/audio/transcriptions",
                cost_usd=cost_usd or 0.0,
                meta={"utt_id": utt_id, "lang": lang, "condition": condition, "send_language": send_language, "usage": usage, "generation_id": gen_id},
            )
            rec = {
                "utt_id": utt_id, "model": rec_id, "lang": lang, "condition": condition,
                "send_language": send_language, "text": txt, "latency_s": dt,
                "cost_usd": cost_usd or 0.0, "usage": usage, "http_status": 200, "error": None,
            }
            cfile.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
            return rec
        elif st in (400, 404, 422):
            last_err = f"HTTP {st}: {rb.decode('utf-8', errors='replace')[:300]}"
            guard.record(model=rec_id, endpoint="/api/v1/audio/transcriptions", cost_usd=0.0, meta={"utt_id": utt_id, "lang": lang, "condition": condition}, error=last_err)
            return {
                "utt_id": utt_id, "model": rec_id, "lang": lang, "condition": condition,
                "text": "", "latency_s": dt, "cost_usd": 0.0, "http_status": st, "error": last_err,
            }
        elif st in (429, 500, 502, 503, 504, 520, 522, 524):
            last_err = f"HTTP {st}: {rb.decode('utf-8', errors='replace')[:200]}"
            time.sleep(min(25.0, 2.5 * (2 ** min(att, 3))))
            continue
        else:
            last_err = f"HTTP {st}: {rb.decode('utf-8', errors='replace')[:250]}"
            break

    guard.record(model=rec_id, endpoint="/api/v1/audio/transcriptions", cost_usd=0.0, meta={"utt_id": utt_id, "lang": lang, "condition": condition}, error=last_err)
    return {
        "utt_id": utt_id, "model": rec_id, "lang": lang, "condition": condition,
        "text": "", "latency_s": None, "cost_usd": 0.0, "http_status": None, "error": last_err,
    }


def probe_and_transcribe_paid_batch(
    guard: Stage2CostGuard,
    spec: dict[str, Any],
    lang: str,
    condition: str,
    items: list[tuple[str, pathlib.Path]],
    *,
    lang_mode_cache: dict[tuple[str, str], str | None],
    max_workers: int = 16,
) -> tuple[str | None, dict[str, dict[str, Any]]]:
    """Probe clip #0 to verify language support (`explicit`, `auto`, or `None`/unsupported), then fan out."""
    rec_id = spec["id"]
    if spec["langs"] is not None and lang not in spec["langs"]:
        return None, {}

    key = (rec_id, lang)
    with _file_lock:
        has_key = key in lang_mode_cache
        mode = lang_mode_cache.get(key)
    if has_key:
        if mode is None:
            return None, {}
    else:
        u0, p0 = items[0]
        r0 = transcribe_paid_one(guard, rec_id, lang, condition, u0, p0, send_language=True)
        if r0.get("error") is None:
            mode = "explicit"
        elif r0.get("http_status") == 400 and spec.get("auto_fallback"):
            r0_auto = transcribe_paid_one(guard, rec_id, lang, condition, u0, p0, send_language=False)
            if r0_auto.get("error") is None:
                mode = "auto"
            else:
                mode = None
        else:
            mode = None
        with _file_lock:
            lang_mode_cache[key] = mode
        if mode is None:
            return None, {}

    send_lang = (mode == "explicit")
    # Cap concurrency gently on rate-limited endpoints
    eff_workers = 2 if rec_id == "google/gemini-3.5-transcribe" else max_workers
    out: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=eff_workers) as ex:
        futs = {
            ex.submit(transcribe_paid_one, guard, rec_id, lang, condition, uid, wp, send_language=send_lang): uid
            for uid, wp in items
        }
        for f in concurrent.futures.as_completed(futs):
            uid = futs[f]
            out[uid] = f.result()
    return mode, out


# ---------------------------------------------------------------------------
# Audio-Capable Roster Models (`Hear` on real judging clips)
# ---------------------------------------------------------------------------

def run_roster_hear_one(
    guard: Stage2CostGuard,
    rspec: dict[str, Any],
    lang: str,
    utt_id: str,
    wav_path: pathlib.Path,
) -> dict[str, Any]:
    rid = rspec["roster_id"]
    cdir = CACHE_ROOT / "roster_hear" / rid / lang
    cdir.mkdir(parents=True, exist_ok=True)
    cfile = cdir / f"{utt_id}.json"
    if cfile.exists():
        rec = json.loads(cfile.read_text(encoding="utf-8"))
        if rec.get("error") is None:
            return rec

    guard.check_key_reserve()
    b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    lname = LANG_META[lang]["name"]
    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": (
                        f"Transcribe this spoken {lname} audio clip verbatim in {lname}. "
                        "Output ONLY the exact transcription text with no commentary, translation, timestamps, or markdown."
                    ),
                },
                {
                    "type": "input_audio",
                    "input_audio": {"data": b64, "format": "wav"},
                },
            ],
        }
    ]
    res = orclient.chat_stream(
        rspec["canonical_slug"],
        messages,
        channel="chat",
        max_tokens=1024,
        provider=rspec["provider"],
        reasoning_effort="low",
        supports_temperature=True,
        is_reasoning_model=True,
        timeout=75.0,
        max_wall_s=90.0,
        retries=2,
        raise_on_credit_error=True,
    )
    guard.record(
        model=rspec["canonical_slug"],
        endpoint="/api/v1/chat/completions",
        cost_usd=res.get("cost_usd"),
        tokens_in=res.get("tokens_in"),
        tokens_out=res.get("tokens_out"),
        meta={"roster_id": rid, "lang": lang, "utt_id": utt_id, "provider_served": res.get("provider")},
        error=res.get("error"),
    )
    rec = {
        "utt_id": utt_id,
        "roster_id": rid,
        "canonical_slug": rspec["canonical_slug"],
        "lang": lang,
        "text": str(res.get("reply") or "").strip(),
        "latency_s": res.get("latency_s"),
        "cost_usd": float(res.get("cost_usd") or 0.0),
        "tokens_in": res.get("tokens_in"),
        "tokens_out": res.get("tokens_out"),
        "error": res.get("error"),
    }
    if rec["error"] is None:
        cfile.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return rec


def run_roster_hear_batch(
    guard: Stage2CostGuard,
    rspec: dict[str, Any],
    lang: str,
    items: list[tuple[str, pathlib.Path]],
    max_workers: int = 16,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(run_roster_hear_one, guard, rspec, lang, uid, wp): uid for uid, wp in items}
        for f in concurrent.futures.as_completed(futs):
            uid = futs[f]
            out[uid] = f.result()
    return out


# ---------------------------------------------------------------------------
# Phase 1: Local Mac DSP Tuning (US$0) + Freeze
# ---------------------------------------------------------------------------

def _score_hyp_map(clips: list[dict[str, Any]], hyp_map: dict[str, dict[str, Any]], lang: str) -> list[vm.UtteranceScore]:
    out = []
    for c in clips:
        uid = c["utt_id"]
        hyp = (hyp_map.get(uid) or {}).get("text", "")
        out.append(vm.score_utterance(c["text"], hyp, lang, utt_id=uid, speaker_id=c["speaker_id"]))
    return out


def tune_and_freeze_channel(
    lang: str,
    tune_clips: list[dict[str, Any]],
    syn_tune_wavs: dict[str, dict[str, pathlib.Path]],
    mms_eng: v2_local_asr.LocalMMSEngine,
    whisper_eng: v2_local_asr.LocalMLXWhisperEngine | None,
) -> dict[str, Any]:
    """Tune `(channel_profile, noise_type, snr_db)` strictly on tuning half using local US$0 STTs."""
    print(f"\n  [{lang}] Tuning DSP on {len(tune_clips)} tuning clips using local Mac STTs (US$0)...", flush=True)
    real_items = [(c["utt_id"], REPO / c["wav_relpath"]) for c in tune_clips]

    local_engines: list[tuple[str, Any]] = [("facebook/mms-1b-all", mms_eng)]
    if lang in v2_local_asr.WHISPER_NATIVE_LANGS and whisper_eng is not None:
        local_engines.append((v2_local_asr.WHISPER_REPO, whisper_eng))

    # Real baseline on tuning half
    real_scores_by_eng: dict[str, list[vm.UtteranceScore]] = {}
    for rec_id, eng in local_engines:
        hyps = v2_local_asr.transcribe_batch_cached(eng, rec_id, lang, "real_tune", real_items, CACHE_ROOT)
        real_scores_by_eng[rec_id] = _score_hyp_map(tune_clips, hyps, lang)
        print(
            f"    [tune real] {rec_id}: WER={vm.corpus_rate(real_scores_by_eng[rec_id], 'wer')*100:.1f}% "
            f"NER={vm.corpus_rate(real_scores_by_eng[rec_id], 'ner')*100:.1f}%",
            flush=True,
        )

    # 2-stage coarse-to-fine search over our pre-committed TUNING_GRID_LADDER:
    # Stage A: fast 20-clip coarse bracket across 6 monotone points using local engines,
    # Stage B: exact 40-clip full evaluation on the top 3 neighboring candidates around the crossing!
    ladder = v2_dsp.TUNING_GRID_LADDER
    coarse_clips = tune_clips[:20] if len(tune_clips) >= 20 else tune_clips
    coarse_idxs = [0, 3, 6, 9, 12, 14]
    evaluated_full: dict[int, dict[str, Any]] = {}

    def _eval_idx(idx: int, clips_subset: list[dict[str, Any]], label_prefix: str = "full") -> dict[str, Any]:
        if label_prefix == "full" and idx in evaluated_full:
            return evaluated_full[idx]
        prof, ntype, snr = ladder[idx]
        tag = f"{prof}_{ntype}_{snr if snr is not None else 'clean'}"
        # Apply DSP deterministically to both makers' clips
        dsp_items: dict[str, list[tuple[str, pathlib.Path]]] = {"google": [], "elevenlabs": []}
        for maker in ("google", "elevenlabs"):
            for c in clips_subset:
                uid = c["utt_id"]
                src = syn_tune_wavs[maker][uid]
                dst = CACHE_ROOT / "dsp" / lang / tag / maker / f"{uid}.wav"
                v2_dsp.degrade_wav(src, dst, utt_id=uid, channel_profile=prof, noise_type=ntype, snr_db=snr)
                dsp_items[maker].append((uid, dst))

        keep_ids = {c["utt_id"] for c in clips_subset}
        dw_all, dn_all, dw_g, dw_e = [], [], [], []
        per_eng = {}
        for rec_id, eng in local_engines:
            rs = [s for s in real_scores_by_eng[rec_id] if s.utt_id in keep_ids]
            r_wer = vm.corpus_rate(rs, "wer")
            r_ner = vm.corpus_rate(rs, "ner")
            hg = v2_local_asr.transcribe_batch_cached(eng, rec_id, lang, f"tune_{tag}_google", dsp_items["google"], CACHE_ROOT)
            he = v2_local_asr.transcribe_batch_cached(eng, rec_id, lang, f"tune_{tag}_elevenlabs", dsp_items["elevenlabs"], CACHE_ROOT)
            sg = _score_hyp_map(clips_subset, hg, lang)
            se = _score_hyp_map(clips_subset, he, lang)
            wg, we = vm.corpus_rate(sg, "wer"), vm.corpus_rate(se, "wer")
            ng, ne = vm.corpus_rate(sg, "ner"), vm.corpus_rate(se, "ner")
            dg = wg - r_wer
            de = we - r_wer
            da = 0.5 * (wg + we) - r_wer
            dna = 0.5 * (ng + ne) - r_ner
            dw_all.append(da); dn_all.append(dna); dw_g.append(dg); dw_e.append(de)
            per_eng[rec_id] = {"real_wer": round(r_wer, 4), "google_wer": round(wg, 4), "eleven_wer": round(we, 4), "diff_wer": round(da, 4), "diff_ner": round(dna, 4)}

        mean_dw = sum(dw_all) / len(dw_all)
        mean_dn = sum(dn_all) / len(dn_all)
        mean_dg = sum(dw_g) / len(dw_g)
        mean_de = sum(dw_e) / len(dw_e)
        obj = abs(mean_dw) + 0.5 * abs(mean_dn) + 0.5 * max(abs(mean_dg), abs(mean_de))
        rec = {
            "grid_index": idx,
            "eval_n": len(clips_subset),
            "channel_profile": prof,
            "noise_type": ntype,
            "snr_db": snr,
            "tag": tag,
            "mean_wer_diff": round(mean_dw, 5),
            "mean_ner_diff": round(mean_dn, 5),
            "google_wer_diff": round(mean_dg, 5),
            "eleven_wer_diff": round(mean_de, 5),
            "objective": round(obj, 5),
            "by_local_engine": per_eng,
        }
        if label_prefix == "full":
            evaluated_full[idx] = rec
        print(
            f"    [{label_prefix:6s} {idx:2d} {tag:34s}] dWER={mean_dw*100:+5.1f}pp (G={mean_dg*100:+5.1f}, E={mean_de*100:+5.1f}) dNER={mean_dn*100:+5.1f}pp obj={obj:.4f}",
            flush=True,
        )
        return rec

    coarse_res = []
    for ci in coarse_idxs:
        r = _eval_idx(ci, coarse_clips, "coarse")
        coarse_res.append(r)
        if r["mean_wer_diff"] > 0.14 and ci >= 6:
            break
    if coarse_res and coarse_res[-1]["mean_wer_diff"] < -0.03:
        coarse_res.append(_eval_idx(15, coarse_clips, "coarse"))

    # Find the exact zero-crossing bracket in coarse_res (where mean_wer_diff crosses from <=0 to >=0)
    full_cands: set[int] = set()
    best_coarse = min(coarse_res, key=lambda x: x["objective"])["grid_index"]
    full_cands.add(best_coarse)
    for a, b in zip(coarse_res, coarse_res[1:]):
        if a["mean_wer_diff"] <= 0.0 <= b["mean_wer_diff"]:
            full_cands.add(a["grid_index"])
            full_cands.add(b["grid_index"])
            mid = (a["grid_index"] + b["grid_index"]) // 2
            full_cands.add(mid)
    # Also include babble neighbor if best_coarse is pink or vice versa
    for cand in sorted(full_cands):
        _eval_idx(cand, tune_clips, "full")

    # If the best full-40 candidate is still too easy (< -3.5 pp), step up along babble ladder [9, 11, 12, 13, 14, 15]
    babble_ladder = [7, 9, 11, 12, 13, 14, 15]
    best = min(evaluated_full.values(), key=lambda x: x["objective"])
    if best["mean_wer_diff"] < -0.035:
        for bi in babble_ladder:
            if bi > best["grid_index"] and bi not in evaluated_full:
                r = _eval_idx(bi, tune_clips, "full")
                if r["mean_wer_diff"] > 0.06:
                    break
    elif best["mean_wer_diff"] > 0.045:
        for pi in [0, 1, 2, 3, 4, 5, 6, 7]:
            if pi < best["grid_index"] and pi not in evaluated_full:
                _eval_idx(pi, tune_clips, "full")

    best = min(evaluated_full.values(), key=lambda x: x["objective"])
    evaluated = evaluated_full
    frozen = {
        "lang": lang,
        "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tuning_clip_count": len(tune_clips),
        "tuning_recognizers_usd_zero": [x[0] for x in local_engines],
        "selected": {
            "channel_profile": best["channel_profile"],
            "noise_type": best["noise_type"],
            "snr_db": best["snr_db"],
            "tag": best["tag"],
            "ffmpeg_pipeline": v2_dsp.ffmpeg_command_description(best["channel_profile"], best["noise_type"], best["snr_db"]),
            "tuning_mean_wer_diff": best["mean_wer_diff"],
            "tuning_mean_ner_diff": best["mean_ner_diff"],
            "tuning_google_wer_diff": best["google_wer_diff"],
            "tuning_eleven_wer_diff": best["eleven_wer_diff"],
            "tuning_objective": best["objective"],
        },
        "grid_trace": [evaluated[k] for k in sorted(evaluated.keys())],
    }
    print(f"  [{lang}] FROZEN DSP: {best['tag']} (tune dWER={best['mean_wer_diff']*100:+.1f}pp, dNER={best['mean_ner_diff']*100:+.1f}pp)", flush=True)
    return frozen


# ---------------------------------------------------------------------------
# Full Language Pipeline (Tune -> Freeze -> Judge + Hear -> Certify)
# ---------------------------------------------------------------------------

def _bootstrap_single_rate_95ci(scores: list[vm.UtteranceScore], kind: str) -> dict[str, float]:
    """Speaker-cluster bootstrap 95% CI for a single recognizer's error rate (by pairing against zero)."""
    zeros = [
        vm.UtteranceScore(s.utt_id, s.speaker_id, s.has_num, 0, s.word_ref, 0, s.char_ref, 0, s.num_ref)
        for s in scores
    ]
    return vm.paired_cluster_bootstrap_diff(scores, zeros, kind=kind, n_boot=2000, seed=SEED, alpha=0.05)


def run_language(
    lang: str,
    manifest: dict[str, Any],
    guard: Stage2CostGuard,
    mms_eng: v2_local_asr.LocalMMSEngine,
    whisper_eng: v2_local_asr.LocalMLXWhisperEngine | None,
    freeze_book: dict[str, Any],
    results_book: dict[str, Any],
    lang_mode_cache: dict[tuple[str, str], str | None],
) -> dict[str, Any]:
    t_lang0 = time.perf_counter()
    ldata = manifest["languages"][lang]
    all_clips = ldata["clips"]
    tune_all = [c for c in all_clips if c["split"] == "tuning"]
    judge_clips = [c for c in all_clips if c["split"] == "judging"]

    tune_sub = _select_stratified_subset(tune_all, TUNE_SUBSET_N, lang)
    tune_decl = _select_stratified_subset(tune_all, TUNE_STT_DECL_N, lang)

    print(
        f"\n================ V2 LANGUAGE: {lang} ({LANG_META[lang]['name']}) "
        f"| tune_sub={len(tune_sub)} judge={len(judge_clips)} | V2_spend_so_far=${guard.step_usd():.3f} ================",
        flush=True,
    )

    # 1. Tuning TTS (40 clips x 2 makers in parallel) -> immediately overlap raw judging TTS in background
    # while running US$0 local Mac DSP tuning + tuning-half paid STT ranking (strictly NO judging STT before freeze!).
    bg_jtts_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
    bg_jtts_g = None
    bg_jtts_e = None
    try:
        if lang in freeze_book.get("languages", {}):
            frozen = freeze_book["languages"][lang]
            print(f"  [{lang}] Using existing frozen DSP: {frozen['selected']['tag']}", flush=True)
            bg_jtts_g = bg_jtts_pool.submit(synthesize_batch, guard, "google", lang, judge_clips, 16)
            bg_jtts_e = bg_jtts_pool.submit(synthesize_batch, guard, "elevenlabs", lang, judge_clips, 16)
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex_tts:
                fg = ex_tts.submit(synthesize_batch, guard, "google", lang, tune_sub, 16)
                fe = ex_tts.submit(synthesize_batch, guard, "elevenlabs", lang, tune_sub, 16)
                syn_tune_wavs = {"google": fg.result(), "elevenlabs": fe.result()}
            print(f"  [{lang}] Tuning TTS done (40 x 2 makers, V2_spend=${guard.step_usd():.3f}). Starting raw judging TTS in background during local DSP tuning...", flush=True)
            bg_jtts_g = bg_jtts_pool.submit(synthesize_batch, guard, "google", lang, judge_clips, 16)
            bg_jtts_e = bg_jtts_pool.submit(synthesize_batch, guard, "elevenlabs", lang, judge_clips, 16)
            frozen = tune_and_freeze_channel(lang, tune_sub, syn_tune_wavs, mms_eng, whisper_eng)
            freeze_book.setdefault("languages", {})[lang] = frozen
            freeze_book["updated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            FREEZE_PATH.write_text(json.dumps(freeze_book, indent=2, ensure_ascii=False), encoding="utf-8")

        sel = frozen["selected"]
        prof, ntype, snr, dtag = sel["channel_profile"], sel["noise_type"], sel["snr_db"], sel["tag"]

        # 2. Tuning-half real recognizer ranking (30 real clips, ALL cloud STT providers in parallel!)
        tune_decl_items = [(c["utt_id"], REPO / c["wav_relpath"]) for c in tune_decl]
        tune_cloud_wer: dict[str, dict[str, Any]] = {}

        def _run_tune_stt(spec: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
            mode, hyps = probe_and_transcribe_paid_batch(
                guard, spec, lang, "real_tune_decl", tune_decl_items, lang_mode_cache=lang_mode_cache, max_workers=16
            )
            if mode is None or not hyps:
                return spec["id"], None
            ok_n = sum(1 for v in hyps.values() if v.get("error") is None)
            if ok_n < max(5, int(0.8 * len(tune_decl_items))):
                print(f"  [{lang}] Skipping {spec['id']} after tuning errors ({ok_n}/{len(tune_decl_items)})", flush=True)
                with _file_lock:
                    lang_mode_cache[(spec["id"], lang)] = None
                return spec["id"], None
            sc = _score_hyp_map(tune_decl, hyps, lang)
            return spec["id"], {
                "mode": mode,
                "wer": round(vm.corpus_rate(sc, "wer"), 5),
                "cer": round(vm.corpus_rate(sc, "cer"), 5),
                "ner": round(vm.corpus_rate(sc, "ner"), 5),
                "ok": ok_n,
            }

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(PAID_STT_SPECS)) as ex_t:
            for rec_id, info in ex_t.map(_run_tune_stt, PAID_STT_SPECS):
                if info is not None:
                    tune_cloud_wer[rec_id] = info
        print(f"  [{lang}] Tuning-half cloud WERs: " + ", ".join(f"{k}={v['wer']*100:.1f}%" for k, v in sorted(tune_cloud_wer.items(), key=lambda kv: kv[1]["wer"])), flush=True)

        # Local open-weight tuning WERs
        tune_local_wer: dict[str, dict[str, Any]] = {}
        for rec_id, eng in [("facebook/mms-1b-all", mms_eng)] + ([(v2_local_asr.WHISPER_REPO, whisper_eng)] if (lang in v2_local_asr.WHISPER_NATIVE_LANGS and whisper_eng) else []):
            hyps = v2_local_asr.transcribe_batch_cached(eng, rec_id, lang, "real_tune_decl", tune_decl_items, CACHE_ROOT)
            sc = _score_hyp_map(tune_decl, hyps, lang)
            tune_local_wer[rec_id] = {
                "wer": round(vm.corpus_rate(sc, "wer"), 5),
                "cer": round(vm.corpus_rate(sc, "cer"), 5),
                "ner": round(vm.corpus_rate(sc, "ner"), 5),
            }

        # Declare best cloud & best open-weight recognizer strictly on tuning half (VOICE_PLAN.md §3)
        def _rank_key(item: tuple[str, dict[str, Any]]) -> tuple[float, float, float]:
            d = item[1]
            return (d["wer"], d["cer"] if lang in vm.CER_LANGUAGES else d["ner"], d["ner"])

        declared_cloud = min(tune_cloud_wer.items(), key=_rank_key)[0] if tune_cloud_wer else None
        declared_open = min(tune_local_wer.items(), key=_rank_key)[0] if tune_local_wer else None

        # 3. Await background judging TTS & apply FROZEN DSP identically to both makers
        print(f"  [{lang}] Awaiting background judging TTS ({len(judge_clips)} x 2 makers) & applying frozen DSP ({dtag})...", flush=True)
        syn_judge_raw = {"google": bg_jtts_g.result(), "elevenlabs": bg_jtts_e.result()}
    finally:
        bg_jtts_pool.shutdown(wait=False)

    syn_judge_dsp_items: dict[str, list[tuple[str, pathlib.Path]]] = {"google": [], "elevenlabs": []}
    for maker in ("google", "elevenlabs"):
        for c in judge_clips:
            uid = c["utt_id"]
            src = syn_judge_raw[maker][uid]
            dst = CACHE_ROOT / "dsp" / lang / f"frozen_{dtag}" / maker / f"{uid}.wav"
            v2_dsp.degrade_wav(src, dst, utt_id=uid, channel_profile=prof, noise_type=ntype, snr_db=snr)
            syn_judge_dsp_items[maker].append((uid, dst))
    print(f"  [{lang}] Judging TTS + DSP done (V2_spend=${guard.step_usd():.3f}). Launching parallel STT + Roster Hear + Local STT...", flush=True)

    real_judge_items = [(c["utt_id"], REPO / c["wav_relpath"]) for c in judge_clips]

    # 4 & 5. Run ALL accepted paid STTs, ALL 4 audio LLMs, AND local Mac STTs concurrently!
    real_scores_by_rec: dict[str, list[vm.UtteranceScore]] = {}
    syn_scores_by_rec: dict[str, dict[str, list[vm.UtteranceScore]]] = collections.defaultdict(dict)
    rec_makers: dict[str, str] = {}
    hear_table: dict[str, Any] = {}
    roster_hear_table: dict[str, Any] = {}
    judge_dur_min = sum(float(c["duration_s"]) for c in judge_clips) / 60.0

    def _record_hear_row(rec_id: str, maker: str, route: str, hyps: dict[str, dict[str, Any]], scores: list[vm.UtteranceScore]) -> None:
        lats = [v["latency_s"] for v in hyps.values() if v.get("latency_s") is not None]
        tot_cost = sum(float(v.get("cost_usd") or 0.0) for v in hyps.values())
        errs = sum(1 for v in hyps.values() if v.get("error") is not None)
        wer_ci = _bootstrap_single_rate_95ci(scores, "wer")
        ner_ci = _bootstrap_single_rate_95ci(scores, "ner")
        nwer_ci = _bootstrap_single_rate_95ci(scores, "wer_numbers")
        row: dict[str, Any] = {
            "id": rec_id,
            "maker": maker,
            "route": route,
            "n_utts": len(scores),
            "n_errors": errs,
            "wer": round(vm.corpus_rate(scores, "wer"), 5),
            "wer_95ci": [round(wer_ci["lo"], 5), round(wer_ci["hi"], 5)],
            "ner": round(vm.corpus_rate(scores, "ner"), 5),
            "ner_95ci": [round(ner_ci["lo"], 5), round(ner_ci["hi"], 5)],
            "wer_numbers": round(vm.corpus_rate(scores, "wer_numbers"), 5),
            "wer_numbers_95ci": [round(nwer_ci["lo"], 5), round(nwer_ci["hi"], 5)],
            "cost_usd_total": round(tot_cost, 6),
            "cost_usd_per_min": round(tot_cost / judge_dur_min, 6) if judge_dur_min > 0 else 0.0,
            "mean_latency_s": round(sum(lats) / len(lats), 3) if lats else None,
        }
        if lang in vm.CER_LANGUAGES:
            cer_ci = _bootstrap_single_rate_95ci(scores, "cer")
            row["cer"] = round(vm.corpus_rate(scores, "cer"), 5)
            row["cer_95ci"] = [round(cer_ci["lo"], 5), round(cer_ci["hi"], 5)]
        with _file_lock:
            hear_table[rec_id] = row

    def _job_paid_stt(spec: dict[str, Any]) -> None:
        rec_id = spec["id"]
        maker = spec["maker"]
        _, hyps_real = probe_and_transcribe_paid_batch(
            guard, spec, lang, "real_judge", real_judge_items, lang_mode_cache=lang_mode_cache, max_workers=16
        )
        sc_real = _score_hyp_map(judge_clips, hyps_real, lang)
        syn_map: dict[str, list[vm.UtteranceScore]] = {}
        # STRICT V6: never call recognizer on own-maker voices!
        for vmaker in ("google", "elevenlabs"):
            if vmaker == maker:
                continue
            _, hyps_syn = probe_and_transcribe_paid_batch(
                guard, spec, lang, f"syn_{vmaker}_judge_{dtag}", syn_judge_dsp_items[vmaker], lang_mode_cache=lang_mode_cache, max_workers=16
            )
            syn_map[vmaker] = _score_hyp_map(judge_clips, hyps_syn, lang)
        with _file_lock:
            real_scores_by_rec[rec_id] = sc_real
            rec_makers[rec_id] = maker
            syn_scores_by_rec[rec_id].update(syn_map)
        _record_hear_row(rec_id, maker, "openrouter_stt", hyps_real, sc_real)
        print(f"    [{lang}] paid STT done: {rec_id:38s} real_WER={vm.corpus_rate(sc_real, 'wer')*100:.1f}%", flush=True)

    def _job_roster_hear(rspec: dict[str, Any]) -> None:
        rid = rspec["roster_id"]
        hyps_r = run_roster_hear_batch(guard, rspec, lang, real_judge_items, max_workers=16)
        sc_r = _score_hyp_map(judge_clips, hyps_r, lang)
        lats = [v["latency_s"] for v in hyps_r.values() if v.get("latency_s") is not None]
        tot_cost = sum(float(v.get("cost_usd") or 0.0) for v in hyps_r.values())
        errs = sum(1 for v in hyps_r.values() if v.get("error") is not None)
        wer_ci = _bootstrap_single_rate_95ci(sc_r, "wer")
        ner_ci = _bootstrap_single_rate_95ci(sc_r, "ner")
        nwer_ci = _bootstrap_single_rate_95ci(sc_r, "wer_numbers")
        rrow: dict[str, Any] = {
            "roster_id": rid,
            "canonical_slug": rspec["canonical_slug"],
            "maker": rspec["maker"],
            "provider": rspec["provider"],
            "n_utts": len(sc_r),
            "n_errors": errs,
            "wer": round(vm.corpus_rate(sc_r, "wer"), 5),
            "wer_95ci": [round(wer_ci["lo"], 5), round(wer_ci["hi"], 5)],
            "ner": round(vm.corpus_rate(sc_r, "ner"), 5),
            "ner_95ci": [round(ner_ci["lo"], 5), round(ner_ci["hi"], 5)],
            "wer_numbers": round(vm.corpus_rate(sc_r, "wer_numbers"), 5),
            "wer_numbers_95ci": [round(nwer_ci["lo"], 5), round(nwer_ci["hi"], 5)],
            "cost_usd_total": round(tot_cost, 6),
            "cost_usd_per_min": round(tot_cost / judge_dur_min, 6) if judge_dur_min > 0 else 0.0,
            "mean_latency_s": round(sum(lats) / len(lats), 3) if lats else None,
        }
        if lang in vm.CER_LANGUAGES:
            cer_ci = _bootstrap_single_rate_95ci(sc_r, "cer")
            rrow["cer"] = round(vm.corpus_rate(sc_r, "cer"), 5)
            rrow["cer_95ci"] = [round(cer_ci["lo"], 5), round(cer_ci["hi"], 5)]
        with _file_lock:
            roster_hear_table[rid] = rrow
        print(f"    [{lang}] roster Hear done: {rid:10s} real_WER={rrow['wer']*100:.1f}% errs={errs} cost=${tot_cost:.3f}", flush=True)

    def _job_local_stts() -> None:
        # Local Mac GPU/MPS engines run serialized inside this single worker thread while HTTP calls run in parallel!
        local_specs = [("facebook/mms-1b-all", "meta", mms_eng)]
        if lang in v2_local_asr.WHISPER_NATIVE_LANGS and whisper_eng is not None:
            local_specs.append((v2_local_asr.WHISPER_REPO, "openai", whisper_eng))
        for rec_id, maker, eng in local_specs:
            hyps_real = v2_local_asr.transcribe_batch_cached(eng, rec_id, lang, "real_judge", real_judge_items, CACHE_ROOT)
            sc_real = _score_hyp_map(judge_clips, hyps_real, lang)
            syn_map = {}
            for vmaker in ("google", "elevenlabs"):
                hyps_syn = v2_local_asr.transcribe_batch_cached(eng, rec_id, lang, f"syn_{vmaker}_judge_{dtag}", syn_judge_dsp_items[vmaker], CACHE_ROOT)
                syn_map[vmaker] = _score_hyp_map(judge_clips, hyps_syn, lang)
            with _file_lock:
                real_scores_by_rec[rec_id] = sc_real
                rec_makers[rec_id] = maker
                syn_scores_by_rec[rec_id].update(syn_map)
            _record_hear_row(rec_id, maker, "local_mac_open_weight", hyps_real, sc_real)
            print(f"    [{lang}] local STT done: {rec_id:38s} real_WER={vm.corpus_rate(sc_real, 'wer')*100:.1f}%", flush=True)

    active_paid = [s for s in PAID_STT_SPECS if s["id"] in tune_cloud_wer]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(active_paid) + len(ROSTER_AUDIO_SPECS) + 1) as ex_all:
        futs = [ex_all.submit(_job_local_stts)]
        for sp in active_paid:
            futs.append(ex_all.submit(_job_paid_stt, sp))
        for rs in ROSTER_AUDIO_SPECS:
            futs.append(ex_all.submit(_job_roster_hear, rs))
        for f in concurrent.futures.as_completed(futs):
            f.result()

    # 6. Evaluate V2 3-Clause Certification via pre-committed voice_metrics.evaluate_v2_certification
    cert = vm.evaluate_v2_certification(
        lang=lang,
        real_by_rec=real_scores_by_rec,
        syn_by_rec_and_maker=dict(syn_scores_by_rec),
        rec_makers=rec_makers,
        voice_makers=["google", "elevenlabs"],
    )

    speaking_rates = v2_dsp.compute_speaking_rates(judge_clips)

    lang_res = {
        "lang": lang,
        "name": LANG_META[lang]["name"],
        "dataset_id": ldata["dataset_id"],
        "config": ldata["config"],
        "license": ldata["license"],
        "speech_kind": ldata["speech_kind"],
        "speaker_disjoint_basis": ldata["speaker_disjoint_basis"],
        "judge_clip_count": len(judge_clips),
        "judge_number_clip_count": sum(1 for c in judge_clips if c["has_numbers"]),
        "judge_audio_minutes": round(judge_dur_min, 3),
        "frozen_channel": sel,
        "tuning_declared_recognizers": {
            "declared_cloud_recognizer": declared_cloud,
            "declared_open_weight_recognizer": declared_open,
            "tuning_cloud_table": tune_cloud_wer,
            "tuning_local_table": tune_local_wer,
        },
        "speaking_rates_real_judging": speaking_rates,
        "hear_recognizers": hear_table,
        "hear_roster_audio_models": roster_hear_table,
        "certification": cert,
        "verdict": "CERTIFIED" if cert["certified"] else "NOT_CERTIFIED",
        "elapsed_s": round(time.perf_counter() - t_lang0, 1),
    }

    results_book.setdefault("languages", {})[lang] = lang_res
    results_book["updated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    results_book["v2_ledger_summary"] = summarize_ledger()["by_step"].get("V2")
    RESULTS_PATH.write_text(json.dumps(results_book, indent=2, ensure_ascii=False), encoding="utf-8")

    # Print crisp executive summary for this language
    f = cert["full"]
    c1 = f["clause1_checks"]
    c2 = f["clause2_checks"]
    print(
        f"  >>> [{lang}] VERDICT={lang_res['verdict']} | "
        f"C1={f['clause1_pass']} (WER={c1['pooled_wer_90ci']['point']*100:+.1f}pp [{c1['pooled_wer_90ci']['lo']*100:+.1f},{c1['pooled_wer_90ci']['hi']*100:+.1f}], "
        f"NER={c1['pooled_ner_90ci']['point']*100:+.1f}pp [{c1['pooled_ner_90ci']['lo']*100:+.1f},{c1['pooled_ner_90ci']['hi']*100:+.1f}]) | "
        f"C2={f['clause2_pass']} (inv={c2['inversions_on_syn']}/{c2['separable_pairs_on_real']}) | "
        f"C3_LOMO={cert['clause3_lomo_pass']} | "
        f"decl_cloud={declared_cloud} | V2_spend=${guard.step_usd():.3f}",
        flush=True,
    )
    return lang_res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", nargs="+", default=["sw"])
    args = ap.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    freeze_book = json.loads(FREEZE_PATH.read_text(encoding="utf-8")) if FREEZE_PATH.exists() else {
        "schema_version": "afrival-v1-v2-channel-freeze-1.0",
        "commit_of_pass_rule": "d53d502",
        "languages": {},
    }
    results_book = json.loads(RESULTS_PATH.read_text(encoding="utf-8")) if RESULTS_PATH.exists() else {
        "schema_version": "afrival-v1-v2-results-1.0",
        "commit_of_pass_rule": "d53d502",
        "languages": {},
    }

    guard = Stage2CostGuard(
        lane="voice",
        step="V2",
        forecast_usd=40.0,
        step_cap_usd=52.0,
        stop_multiplier=2.0,
        reserve_usd=3.0,
        check_key_every=15,
    )
    info = guard.check_key_reserve(force=True)
    print(f"V2 Runner starting for langs={args.langs} | V2_prior_spend=${guard.step_usd():.4f} | key_remaining=${(info or {}).get('effective_remaining')}", flush=True)

    # Smooth 19-RPM rate-limit on Google new-account-rpm models so zero HTTP 429 drops occur
    orclient.limit_model("google/gemini-3.8-flash-tts", per_minute=19)
    orclient.limit_model("google/gemini-3.5-transcribe", per_minute=19)

    mms_eng = v2_local_asr.LocalMMSEngine()
    need_whisper = any(lg in v2_local_asr.WHISPER_NATIVE_LANGS for lg in args.langs)
    whisper_eng = v2_local_asr.LocalMLXWhisperEngine() if need_whisper else None
    lang_mode_cache: dict[tuple[str, str], str | None] = {}

    for lg in args.langs:
        run_language(lg, manifest, guard, mms_eng, whisper_eng, freeze_book, results_book, lang_mode_cache)

    print(f"\nALL REQUESTED LANGS COMPLETE ({args.langs}). Total V2 spend logged: US${guard.step_usd():.4f}", flush=True)


if __name__ == "__main__":
    main()
