"""Option C (Decision V31) System B (`google/gemma-4-E4B-it`) Frontier On-Policy RFT + Multi-Turn GSPO RLVR Runner.

Runs end-to-end on ONE on-demand RunPod 80 GB H100/H200/B200 pod (`vllm/vllm-openai:nightly`, CUDA >=13.0)
with ZERO OpenRouter calls, ZERO edits to `benchmark/`, and full BF16 language-model all-linear LoRA
(`model.language_model.layers.*.self_attn.{q,k,v,o}_proj` + `mlp.{gate,up,down}_proj`, excluding vision/audio):
  Phase 1: Launch `vllm serve google/gemma-4-E4B-it --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4`.
           Score `B_S0` (default & none) & `B_S1` (default, winning `S1_gepa_work` playbook) on `work_ood_2svc_val`
           (100 OOD cases, k=2) + `B_S0` on `own_services_test` (500 single-turn `Answer` baseline).
           Collect early-exit On-Policy Context-Distilled RFT + 1-shot Verifier Self-Correction rollouts on
           `train_cases` (preserving Gemma 4's native `<|channel>thought...<channel|>` reasoning & tool calls,
           stripping `S1`).
  Phase 2: Train `B_S2b` On-Policy Context-Distilled RFT BF16 all-linear LoRA directly via `AutoModelForImageTextToText`
           + `peft` with exact assistant-only token masking (excluding system, user, and `<|tool_response>` spans),
           save unmerged Apache 2.0 PEFT adapter + SHA-256 tarball, and `merge_and_unload()` for bit-exact vLLM serving.
  Phase 3: Run 3 online rounds of Multi-Turn On-Policy RLVR (`GSPO` sequence-level clipped policy gradient with
           Schulman reverse-KL anchor + dynamic zero-variance group filtering) on the H100:
           vLLM fast multi-turn rollouts -> local `work_protocol` deterministic grading & gated reward ->
           PyTorch BF16 all-linear LoRA `GSPO` update -> save PEFT adapter & merge -> reload vLLM.
  Phase 4: Score `B_S2b` and `B_S2c_gspo` on `work_ood_2svc_val` (100 OOD cases, k=2, default & none) and
           `own_services_test` (500 single-turn `Answer` forgetting check). Download SHA-verified Apache 2.0
           PEFT adapters back to `_scratch/adaptation-study/adapters/optc_b_gemma4_*`.

ALWAYS terminates the RunPod pod in `finally:`.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import hashlib
import json
import math
import pathlib
import random
import re
import secrets
import sys
import tarfile
import time
import urllib.request
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[3]
BM = REPO / "benchmark"
STUDY_DIR = REPO / "workstreams/adaptation-study"
RUNS_DIR = STUDY_DIR / "runs"
SCRATCH = REPO / "_scratch/adaptation-study"

for p in (BM, RUNS_DIR, STUDY_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import option_c_common as occ  # noqa: E402
import option_c_gepa_and_rft as ocgr  # noqa: E402
import runpod_gpu  # noqa: E402
import step5_gepa_and_eval as s5  # noqa: E402
import step5_option_sb_work_eval as s5w  # noqa: E402
import study_harness  # noqa: E402


def compute_gemma4_assistant_char_spans(rendered: str) -> list[tuple[int, int]]:
    """Return exact [start, end) character spans of assistant-generated text in a rendered Gemma 4 prompt.

    In Google's canonical Gemma 4 `chat_template.jinja`:
      - Every assistant turn starts with `<|turn>model\\n` and closes with `<turn|>\\n` (or `<turn|>`).
      - Inside a multi-turn tool loop, `<|tool_response>...<tool_response|>` blocks are embedded inside
        the model turn and are ENVIRONMENT observations (must have mask=0).
      - Everything else inside `<|turn>model\\n` ... `<turn|>` (thinking channel, tool calls, visible text,
        and the closing `<turn|>`) is assistant-generated (mask=1).
    """
    spans: list[tuple[int, int]] = []
    pos = 0
    n = len(rendered)
    model_hdr = "<|turn>model\n"
    turn_end = "<turn|>"
    tr_start = "<|tool_response>"
    tr_end = "<tool_response|>"

    while pos < n:
        ms = rendered.find(model_hdr, pos)
        if ms < 0:
            break
        cur = ms + len(model_hdr)
        me = rendered.find(turn_end, cur)
        block_end = (me + len(turn_end)) if me >= 0 else n
        # Walk inside [cur, block_end) and subtract any <|tool_response>...<tool_response|> blocks
        inner = cur
        while inner < block_end:
            ts = rendered.find(tr_start, inner, block_end)
            if ts < 0:
                if block_end > inner:
                    spans.append((inner, block_end))
                break
            if ts > inner:
                spans.append((inner, ts))
            te = rendered.find(tr_end, ts + len(tr_start), block_end)
            if te < 0:
                break
            inner = te + len(tr_end)
        pos = block_end
    return spans


def normalize_messages_for_gemma4(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deserialize JSON-string `tool_calls[].function.arguments` into dicts required by Gemma 4 jinja."""
    out: list[dict[str, Any]] = []
    for m in messages:
        nm = dict(m)
        if nm.get("tool_calls"):
            new_tcs = []
            for tc in nm["tool_calls"]:
                ntc = dict(tc)
                fn = dict(ntc.get("function") or {})
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        parsed = json.loads(args)
                        fn["arguments"] = parsed if isinstance(parsed, dict) else {"raw": args}
                    except Exception:
                        fn["arguments"] = {}
                elif args is None:
                    fn["arguments"] = {}
                ntc["function"] = fn
                new_tcs.append(ntc)
            nm["tool_calls"] = new_tcs
        out.append(nm)
    return out


POD_CONTROL_SH = r"""set -euo pipefail
mkdir -p /workspace/status /workspace/data /workspace/adapters /workspace/merged /workspace/out
touch /workspace/status/job.log

echo "[pod] Launching background pip install (peft, accelerate, datasets, hf_transfer)..." > /workspace/status/job.log
(pip install --quiet peft accelerate datasets hf_transfer >> /workspace/status/job.log 2>&1 || true; touch /workspace/status/DEPS_READY) &

cat > /workspace/gemma4_common.py <<'PYCOM'
import gc, hashlib, json, os, pathlib, shutil, tarfile, torch
from transformers import AutoModelForCausalLM, AutoModelForImageTextToText, AutoProcessor, AutoTokenizer

LM_LORA_REGEX = r".*language_model\.layers\.\d+\.(self_attn\.(q|k|v|o)_proj|mlp\.(gate|up|down)_proj)$"

def load_gemma4_model_and_proc(base_model: str):
    proc = None
    try:
        proc = AutoProcessor.from_pretrained(base_model)
        tok = getattr(proc, "tokenizer", proc)
    except Exception:
        tok = AutoTokenizer.from_pretrained(base_model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    try:
        model = AutoModelForImageTextToText.from_pretrained(
            base_model, torch_dtype=torch.bfloat16, device_map="auto"
        )
    except Exception as exc:
        print(f"[gemma4] AutoModelForImageTextToText failed ({exc}); falling back to AutoModelForCausalLM...", flush=True)
        model = AutoModelForCausalLM.from_pretrained(
            base_model, torch_dtype=torch.bfloat16, device_map="auto"
        )
    return model, tok, proc

def normalize_messages_for_gemma4(messages):
    out = []
    for m in messages:
        nm = dict(m)
        if nm.get("tool_calls"):
            new_tcs = []
            for tc in nm["tool_calls"]:
                ntc = dict(tc)
                fn = dict(ntc.get("function") or {})
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        parsed = json.loads(args)
                        fn["arguments"] = parsed if isinstance(parsed, dict) else {"raw": args}
                    except Exception:
                        fn["arguments"] = {}
                elif args is None:
                    fn["arguments"] = {}
                ntc["function"] = fn
                new_tcs.append(ntc)
            nm["tool_calls"] = new_tcs
        out.append(nm)
    return out

def compute_assistant_char_spans(rendered: str):
    spans = []
    pos = 0
    n = len(rendered)
    model_hdr = "<|turn>model\n"
    turn_end = "<turn|>"
    tr_start = "<|tool_response>"
    tr_end = "<tool_response|>"
    while pos < n:
        ms = rendered.find(model_hdr, pos)
        if ms < 0:
            break
        cur = ms + len(model_hdr)
        me = rendered.find(turn_end, cur)
        block_end = (me + len(turn_end)) if me >= 0 else n
        inner = cur
        while inner < block_end:
            ts = rendered.find(tr_start, inner, block_end)
            if ts < 0:
                if block_end > inner:
                    spans.append((inner, block_end))
                break
            if ts > inner:
                spans.append((inner, ts))
            te = rendered.find(tr_end, ts + len(tr_start), block_end)
            if te < 0:
                break
            inner = te + len(tr_end)
        pos = block_end
    return spans

def encode_gemma4_with_assistant_mask(tok, messages, tools, max_seq: int):
    norm_msgs = normalize_messages_for_gemma4(messages)
    rendered = tok.apply_chat_template(
        norm_msgs,
        tools=tools,
        tokenize=False,
        add_generation_prompt=False,
        enable_thinking=True,
        preserve_thinking=True,
    )
    spans = compute_assistant_char_spans(rendered)
    enc = tok(rendered, add_special_tokens=False, return_offsets_mapping=True)
    ids = enc["input_ids"]
    offsets = enc["offset_mapping"]
    mask = []
    sp_idx = 0
    n_sp = len(spans)
    for (s, e) in offsets:
        while sp_idx < n_sp and spans[sp_idx][1] <= s:
            sp_idx += 1
        if sp_idx < n_sp and e > s and s >= spans[sp_idx][0] and e <= spans[sp_idx][1]:
            mask.append(1.0)
        elif sp_idx < n_sp and e > s and (min(e, spans[sp_idx][1]) - max(s, spans[sp_idx][0])) > 0:
            # Partial overlap on boundary token: include if midpoint is inside assistant span
            mid = 0.5 * (s + e)
            mask.append(1.0 if (spans[sp_idx][0] <= mid < spans[sp_idx][1]) else 0.0)
        else:
            mask.append(0.0)
    return ids[:max_seq], mask[:max_seq]

def save_adapter_and_merge(model, tok, proc, out_dir: pathlib.Path, merged_dir: pathlib.Path | None, extra_meta: dict):
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(out_dir))
    tok.save_pretrained(str(out_dir))
    meta = dict(extra_meta)
    meta["files"] = {}
    tar_path = out_dir / "adapter.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tf:
        for p in sorted(out_dir.iterdir()):
            if p.is_file() and p.name in ("adapter_config.json", "adapter_model.safetensors"):
                tf.add(p, arcname=p.name)
                meta["files"][p.name] = {
                    "bytes": p.stat().st_size,
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                }
    if merged_dir is not None:
        if merged_dir.exists():
            shutil.rmtree(merged_dir)
        merged_dir.mkdir(parents=True, exist_ok=True)
        print(f"[gemma4] Merging LoRA into {merged_dir} for native vLLM serving...", flush=True)
        merged = model.merge_and_unload()
        merged.save_pretrained(str(merged_dir), safe_serialization=True)
        if proc is not None:
            proc.save_pretrained(str(merged_dir))
        else:
            tok.save_pretrained(str(merged_dir))
        meta["merged_dir"] = str(merged_dir)
        del merged
    (out_dir / "summary.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta
PYCOM

cat > /workspace/train_sft_b.py <<'PYSFT'
# Exact assistant-only BF16 all-linear LoRA SFT on Gemma 4 E4B (`Gemma4ForConditionalGeneration`).
import gc, json, math, os, pathlib, random, time, torch
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model
import gemma4_common as gc4

BASE = os.environ["BASE_MODEL"]
DATA_PATH = pathlib.Path(os.environ["TRAIN_JSONL"])
OUT_DIR = pathlib.Path(os.environ["OUT_DIR"])
MERGED_DIR = pathlib.Path(os.environ["MERGED_DIR"])
EPOCHS = int(os.environ.get("EPOCHS", "2"))
RANK = int(os.environ.get("LORA_RANK", "32"))
LR = float(os.environ.get("LR", "1e-4"))
SEED = int(os.environ.get("SEED", "1"))
MAX_SEQ = int(os.environ.get("MAX_SEQ_LEN", "8192"))
GRAD_ACCUM = int(os.environ.get("GRAD_ACCUM", "16"))

t0 = time.perf_counter()
random.seed(SEED)
torch.manual_seed(SEED)

base_model, tok, proc = gc4.load_gemma4_model_and_proc(BASE)
base_model.gradient_checkpointing_enable()
lcfg = LoraConfig(
    r=RANK, lora_alpha=RANK, lora_dropout=0.0, bias="none", task_type="CAUSAL_LM",
    target_modules=gc4.LM_LORA_REGEX,
)
model = get_peft_model(base_model, lcfg)
n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)
n_all = sum(p.numel() for p in model.parameters())
print(f"[sft_b] Gemma 4 E4B LoRA trainable={n_train:,}/{n_all:,} ({100*n_train/max(1,n_all):.2f}%)", flush=True)

raw_rows = [json.loads(ln) for ln in DATA_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
encoded = []
tot_asst_toks = 0
for r in raw_rows:
    ids, msk = gc4.encode_gemma4_with_assistant_mask(tok, r["messages"], r.get("tools"), MAX_SEQ)
    am = sum(msk[1:])
    if len(ids) >= 8 and am >= 4:
        encoded.append((ids, msk))
        tot_asst_toks += int(am)

print(f"[sft_b] Encoded {len(encoded)}/{len(raw_rows)} rows | asst_toks={tot_asst_toks:,} | epochs={EPOCHS} lr={LR}", flush=True)
if not encoded:
    raise SystemExit("No valid encoded rows for SFT!")

model.train()
params = [p for p in model.parameters() if p.requires_grad]
opt = torch.optim.AdamW(params, lr=LR, weight_decay=0.01)
total_opt_steps = max(1, math.ceil((len(encoded) * EPOCHS) / GRAD_ACCUM))
warmup_steps = max(1, int(0.05 * total_opt_steps))

def lr_mult(step):
    if step < warmup_steps:
        return float(step + 1) / float(warmup_steps)
    prog = float(step - warmup_steps) / float(max(1, total_opt_steps - warmup_steps))
    return 0.05 + 0.95 * 0.5 * (1.0 + math.cos(math.pi * min(1.0, prog)))

sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_mult)
opt.zero_grad()
opt_step = 0
loss_sum = 0.0
loss_cnt = 0
device = next(model.parameters()).device

for ep in range(1, EPOCHS + 1):
    order = list(range(len(encoded)))
    random.shuffle(order)
    ep_loss = 0.0
    for i, idx in enumerate(order, 1):
        ids, msk = encoded[idx]
        t_ids = torch.tensor([ids], dtype=torch.long, device=device)
        t_msk = torch.tensor([msk[1:]], dtype=torch.float32, device=device)
        out = model(input_ids=t_ids, use_cache=False)
        logits = out.logits[:, :-1, :].float()
        targets = t_ids[:, 1:]
        tok_loss = F.cross_entropy(logits.reshape(-1, logits.size(-1)), targets.reshape(-1), reduction="none").view_as(t_msk)
        seq_loss = (tok_loss * t_msk).sum() / t_msk.sum().clamp_min(1.0)
        (seq_loss / GRAD_ACCUM).backward()
        lv = float(seq_loss.item())
        ep_loss += lv
        loss_sum += lv
        loss_cnt += 1
        if i % GRAD_ACCUM == 0 or i == len(order):
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            opt_step += 1
            if opt_step % 10 == 0 or opt_step == total_opt_steps:
                print(f"  [sft_b] ep={ep}/{EPOCHS} opt_step={opt_step}/{total_opt_steps} lr={sched.get_last_lr()[0]:.2e} loss={ep_loss/i:.4f}", flush=True)

meta = gc4.save_adapter_and_merge(
    model, tok, proc, OUT_DIR, MERGED_DIR,
    extra_meta={
        "train_rows": len(encoded),
        "asst_tokens": tot_asst_toks,
        "epochs": EPOCHS,
        "opt_steps": opt_step,
        "train_loss": round(loss_sum / max(1, loss_cnt), 5),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    },
)
print("[sft_b] DONE:", json.dumps(meta), flush=True)
del opt, model, base_model
gc.collect()
torch.cuda.empty_cache()
PYSFT

cat > /workspace/train_rlvr_b.py <<'PYRL'
# Multi-turn On-Policy GSPO (sequence-level geometric-mean importance ratio) + Schulman reverse-KL BF16 LoRA update on Gemma 4 E4B.
import gc, json, math, os, pathlib, time, torch
import torch.nn.functional as F
from peft import LoraConfig, PeftModel, get_peft_model
import gemma4_common as gc4

BASE = os.environ["BASE_MODEL"]
ROLLOUTS_PATH = pathlib.Path(os.environ["ROLLOUTS_JSONL"])
INIT_ADAPTER = os.environ.get("INIT_ADAPTER", "").strip()
OUT_DIR = pathlib.Path(os.environ["OUT_DIR"])
MERGED_DIR = pathlib.Path(os.environ["MERGED_DIR"])
RANK = int(os.environ.get("LORA_RANK", "32"))
LR = float(os.environ.get("LR", "2.5e-5"))
KL_BETA = float(os.environ.get("KL_BETA", "0.02"))
CLIP_EPS = float(os.environ.get("CLIP_EPS", "0.2"))
MAX_SEQ = int(os.environ.get("MAX_SEQ_LEN", "6144"))
GRAD_ACCUM = int(os.environ.get("GRAD_ACCUM", "8"))

t0 = time.perf_counter()
rows = [json.loads(ln) for ln in ROLLOUTS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
print(f"[rlvr_b] Loaded {len(rows)} non-zero-advantage multi-turn rollouts (init={INIT_ADAPTER or 'BASE'})", flush=True)
if not rows:
    raise SystemExit("No rollouts to train on!")

base_model, tok, proc = gc4.load_gemma4_model_and_proc(BASE)
base_model.gradient_checkpointing_enable()

if INIT_ADAPTER and pathlib.Path(INIT_ADAPTER).is_dir():
    model = PeftModel.from_pretrained(base_model, INIT_ADAPTER, is_trainable=True)
else:
    lcfg = LoraConfig(
        r=RANK, lora_alpha=RANK, lora_dropout=0.0, bias="none", task_type="CAUSAL_LM",
        target_modules=gc4.LM_LORA_REGEX,
    )
    model = get_peft_model(base_model, lcfg)

device = next(model.parameters()).device
params = [p for p in model.parameters() if p.requires_grad]
opt = torch.optim.AdamW(params, lr=LR, weight_decay=0.01)

def seq_token_logprobs(mdl, input_ids_t):
    out = mdl(input_ids=input_ids_t, use_cache=False)
    logits = out.logits[:, :-1, :].float()
    targets = input_ids_t[:, 1:]
    lps = F.log_softmax(logits, dim=-1)
    return lps.gather(-1, targets.unsqueeze(-1)).squeeze(-1)

# Precompute old policy & base reference logprobs under no_grad for exact GSPO sequence ratio + KL anchor!
model.eval()
prepared = []
for r in rows:
    ids, msk = gc4.encode_gemma4_with_assistant_mask(tok, r["messages"], r.get("tools"), MAX_SEQ)
    if len(ids) < 8 or sum(msk[1:]) < 4:
        continue
    t_ids = torch.tensor([ids], dtype=torch.long, device=device)
    t_msk = torch.tensor([msk[1:]], dtype=torch.float32, device=device)
    with torch.no_grad():
        old_lp = seq_token_logprobs(model, t_ids).detach().cpu()
        with model.disable_adapter():
            ref_lp = seq_token_logprobs(model, t_ids).detach().cpu()
    prepared.append((t_ids.cpu(), t_msk.cpu(), old_lp, ref_lp, float(r["advantage"])))

print(f"[rlvr_b] Prepared {len(prepared)} valid sequences with exact assistant masks & ref logprobs", flush=True)
if not prepared:
    raise SystemExit("No valid prepared sequences for GSPO RLVR!")

model.train()
opt.zero_grad()
tot_loss = 0.0
tot_kl = 0.0
n_steps = 0

for idx, (c_ids, c_msk, c_old_lp, c_ref_lp, adv) in enumerate(prepared, 1):
    t_ids = c_ids.to(device)
    t_msk = c_msk.to(device)
    old_lp = c_old_lp.to(device)
    ref_lp = c_ref_lp.to(device)
    cur_lp = seq_token_logprobs(model, t_ids)
    denom = t_msk.sum().clamp_min(1.0)
    # GSPO: sequence-level geometric-mean log-ratio + CISPO-style detached clipped weight
    seq_log_ratio = ((cur_lp - old_lp) * t_msk).sum() / denom
    seq_ratio = torch.exp(seq_log_ratio.clamp(-10.0, 10.0))
    clipped_ratio = torch.clamp(seq_ratio, 1.0 - CLIP_EPS, 1.0 + CLIP_EPS).detach()
    pg_loss = -(clipped_ratio * adv * ((cur_lp * t_msk).sum() / denom))
    # Schulman unbiased reverse-KL estimator against base reference
    kl_diff = (ref_lp - cur_lp).clamp(-10.0, 10.0)
    kl_est = ((torch.exp(kl_diff) - kl_diff - 1.0) * t_msk).sum() / denom
    loss = (pg_loss + KL_BETA * kl_est) / GRAD_ACCUM
    loss.backward()
    tot_loss += float(pg_loss.item())
    tot_kl += float(kl_est.item())
    if idx % GRAD_ACCUM == 0 or idx == len(prepared):
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        opt.zero_grad()
        n_steps += 1

meta = gc4.save_adapter_and_merge(
    model, tok, proc, OUT_DIR, MERGED_DIR,
    extra_meta={
        "n_rollouts": len(prepared),
        "opt_steps": n_steps,
        "mean_pg_loss": round(tot_loss / max(1, len(prepared)), 5),
        "mean_kl": round(tot_kl / max(1, len(prepared)), 5),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    },
)
print("[rlvr_b] DONE:", json.dumps(meta), flush=True)
del opt, model, base_model
gc.collect()
torch.cuda.empty_cache()
PYRL

cat > /workspace/controller.py <<'PYCTL'
import http.server, json, os, pathlib, shutil, socketserver, subprocess, threading, time

TOKEN = os.environ["POD_JOB_TOKEN"]
BASE_MODEL = os.environ["BASE_MODEL"]
ROOT = pathlib.Path("/workspace")
STATE = {"vllm_proc": None, "job_proc": None, "job_rc": None, "job_name": None}
LOCK = threading.Lock()

def stop_vllm():
    with LOCK:
        p = STATE["vllm_proc"]
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.kill()
        STATE["vllm_proc"] = None
    time.sleep(2)

def start_vllm(model_path=None):
    stop_vllm()
    target = model_path or BASE_MODEL
    cmd = [
        "vllm", "serve", target,
        "--host", "0.0.0.0", "--port", "8000", "--tensor-parallel-size", "1",
        "--max-model-len", "32768",
        "--enable-auto-tool-choice",
        "--tool-call-parser", "gemma4",
        "--reasoning-parser", "gemma4",
        "--disable-log-requests",
    ]
    log_f = open("/workspace/status/vllm.log", "ab")
    log_f.write(f"\n[controller] Starting vLLM: {' '.join(cmd)}\n".encode())
    log_f.flush()
    with LOCK:
        STATE["vllm_proc"] = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT)

def run_bg_job(name, script_path, env_extra):
    stop_vllm()
    env = os.environ.copy()
    env["PYTHONPATH"] = "/workspace:" + env.get("PYTHONPATH", "")
    env.update(env_extra)
    log_f = open("/workspace/status/job.log", "ab")
    def _runner():
        for _ in range(300):
            if (ROOT / "status/DEPS_READY").is_file():
                break
            time.sleep(1)
        p = subprocess.Popen(["python3", "-u", script_path], env=env, stdout=log_f, stderr=subprocess.STDOUT)
        with LOCK:
            STATE["job_proc"] = p
            STATE["job_rc"] = None
            STATE["job_name"] = name
        rc = p.wait()
        with LOCK:
            STATE["job_rc"] = rc
    threading.Thread(target=_runner, daemon=True).start()

class H(http.server.BaseHTTPRequestHandler):
    def _auth(self):
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            self.send_response(403); self.end_headers(); return False
        return True
    def log_message(self, *a): pass
    def _send_json(self, obj, code=200):
        b = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if not self._auth(): return
        if self.path == "/health":
            self._send_json({"ok": True, "job_name": STATE["job_name"], "job_rc": STATE["job_rc"], "vllm_alive": bool(STATE["vllm_proc"] and STATE["vllm_proc"].poll() is None)})
            return
        if self.path == "/log":
            b = (ROOT / "status/job.log").read_bytes()[-24000:] if (ROOT / "status/job.log").is_file() else b""
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if self.path == "/vllm_log":
            b = (ROOT / "status/vllm.log").read_bytes()[-24000:] if (ROOT / "status/vllm.log").is_file() else b""
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if self.path.startswith("/file/"):
            rel = self.path[len("/file/"):].lstrip("/")
            p = (ROOT / rel).resolve()
            if not str(p).startswith(str(ROOT.resolve())) or not p.is_file():
                self.send_response(404); self.end_headers(); return
            b = p.read_bytes()
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        self.send_response(404); self.end_headers()
    def do_POST(self):
        if not self._auth(): return
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        if self.path.startswith("/upload/"):
            rel = self.path[len("/upload/"):].lstrip("/")
            p = (ROOT / rel).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body)
            self._send_json({"uploaded": rel, "bytes": len(body)}); return
        if self.path == "/vllm/start":
            cfg = json.loads(body.decode("utf-8")) if body else {}
            start_vllm(cfg.get("model_path"))
            self._send_json({"started": True, "model_path": cfg.get("model_path") or BASE_MODEL}); return
        if self.path == "/vllm/stop":
            stop_vllm(); self._send_json({"stopped": True}); return
        if self.path == "/rm_merged":
            cfg = json.loads(body.decode("utf-8")) if body else {}
            rel = str(cfg.get("rel") or "").lstrip("/")
            p = (ROOT / "merged" / rel).resolve()
            if str(p).startswith(str((ROOT / "merged").resolve())) and p.exists():
                shutil.rmtree(p, ignore_errors=True)
            self._send_json({"removed": str(p)}); return
        if self.path == "/job/run":
            cfg = json.loads(body.decode("utf-8"))
            run_bg_job(cfg["name"], cfg["script"], cfg.get("env") or {})
            self._send_json({"launched": cfg["name"]}); return
        self.send_response(404); self.end_headers()

socketserver.TCPServer.allow_reuse_address = True
with socketserver.ThreadingTCPServer(("0.0.0.0", 8001), H) as httpd:
    httpd.serve_forever()
PYCTL

python3 /workspace/controller.py
"""


def _ctl(pod_id: str, token: str, method: str, path: str, data: bytes | None = None, timeout: float = 180.0) -> bytes:
    url = f"https://{pod_id}-8001.proxy.runpod.net{path}"
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {token}", "User-Agent": "AfriVal-Study1/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _wait_vllm(pod_id: str, token: str, timeout_s: float = 480.0) -> str:
    try:
        return runpod_gpu.wait_for_vllm_ready(pod_id, port=8000, timeout_s=int(timeout_s))
    except Exception as exc:
        try:
            vlog = _ctl(pod_id, token, "GET", "/vllm_log", timeout=15.0).decode("utf-8", errors="replace")
            raise RuntimeError(f"vLLM failed to become ready ({exc}):\n{vlog[-6000:]}") from exc
        except RuntimeError:
            raise
        except Exception:
            raise exc


def _wait_bg_job(pod_id: str, token: str, name: str, timeout_s: float = 2400.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_tail = ""
    while time.monotonic() < deadline:
        st = json.loads(_ctl(pod_id, token, "GET", "/health", timeout=20.0).decode("utf-8"))
        log_txt = _ctl(pod_id, token, "GET", "/log", timeout=20.0).decode("utf-8", errors="replace")
        lines = [ln for ln in log_txt.splitlines() if ln.strip()]
        if lines and lines[-1] != last_tail:
            last_tail = lines[-1]
            print(f"  [pod:{name}] {last_tail[:180]}", flush=True)
        if st.get("job_name") == name and st.get("job_rc") is not None:
            rc = int(st["job_rc"])
            if rc != 0:
                raise RuntimeError(f"Pod job {name} failed (rc={rc}):\n{log_txt[-8000:]}")
            return
        time.sleep(10.0)
    raise TimeoutError(f"Pod job {name} timed out after {timeout_s}s")


def _download_adapter(pod_id: str, token: str, pod_rel_dir: str, local_dir: pathlib.Path) -> dict[str, Any]:
    local_dir.mkdir(parents=True, exist_ok=True)
    summ = json.loads(_ctl(pod_id, token, "GET", f"/file/{pod_rel_dir}/summary.json").decode("utf-8"))
    tb = _ctl(pod_id, token, "GET", f"/file/{pod_rel_dir}/adapter.tar.gz", timeout=300.0)
    tp = local_dir / "adapter.tar.gz"
    tp.write_bytes(tb)
    with tarfile.open(tp, "r:gz") as tf:
        tf.extractall(local_dir)
    for fn, meta in summ["files"].items():
        got = hashlib.sha256((local_dir / fn).read_bytes()).hexdigest()
        if got != meta["sha256"]:
            raise RuntimeError(f"SHA mismatch on {fn}: {got} != {meta['sha256']}")
    return summ


def run_selftest() -> int:
    # Test exact Gemma 4 assistant span extraction (thinking + tool calls + final reply, excluding <|tool_response>)
    sample = (
        "<|turn>system\n<|think|>\nYou are helpful.<turn|>\n"
        "<|turn>user\nCheck balance<turn|>\n"
        "<|turn>model\n<|channel>thought\nLet me look up.<channel|><|tool_call>call:lookup{id:1}<tool_call|>"
        "<|tool_response>response:lookup{bal:500}<tool_response|>"
        "<|channel>thought\nGot 500.<channel|>Your balance is 500.<turn|>\n"
    )
    spans = compute_gemma4_assistant_char_spans(sample)
    kept = [sample[a:b] for a, b in spans]
    assert len(kept) == 2, kept
    assert kept[0] == "<|channel>thought\nLet me look up.<channel|><|tool_call>call:lookup{id:1}<tool_call|>", kept[0]
    assert kept[1] == "<|channel>thought\nGot 500.<channel|>Your balance is 500.<turn|>", kept[1]
    assert "response:lookup" not in "".join(kept)
    assert "Check balance" not in "".join(kept)

    # Test JSON-string argument deserialization
    msgs = [{"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "lookup", "arguments": '{"id": 1}'}}]}]
    nm = normalize_messages_for_gemma4(msgs)
    assert nm[0]["tool_calls"][0]["function"]["arguments"] == {"id": 1}

    # Test LM-only regex excludes vision/audio towers
    rx = re.compile(r".*language_model\.layers\.\d+\.(self_attn\.(q|k|v|o)_proj|mlp\.(gate|up|down)_proj)$")
    assert rx.match("model.language_model.layers.0.self_attn.q_proj")
    assert rx.match("model.language_model.layers.31.mlp.down_proj")
    assert not rx.match("model.vision_tower.encoder.layers.0.self_attn.q_proj")
    assert not rx.match("model.audio_tower.layers.0.self_attn.q_proj")
    print("[option_c_system_b_rlvr] SELFTEST PASS: Gemma4 spans, arg deserialization, and LM-only LoRA regex verified!")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-model", default="google/gemma-4-E4B-it")
    ap.add_argument("--cases-jsonl", default=str(occ.OPTION_C_DIR / "splits/work_8svc_train_cases.jsonl"))
    ap.add_argument("--s1-prefix-json", default=str(occ.OPTION_C_DIR / "gepa_and_rft/s1_gepa_work_winner.json"))
    ap.add_argument("--out-dir", default=str(occ.OPTION_C_DIR / "system_b_gemma4"))
    ap.add_argument("--max-rft-cases", type=int, default=600)
    ap.add_argument("--rl-rounds", type=int, default=3)
    ap.add_argument("--rl-cases-per-round", type=int, default=96)
    ap.add_argument("--group-size", type=int, default=4)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--max-workers", type=int, default=16)
    ap.add_argument("--max-gpu-usd", type=float, default=14.0)
    ap.add_argument("--also-v1-open-set", action="store_true", help="Also evaluate B_S0, B_S1, B_S2b, B_S2c (+S1) on V1 frozen work_open_54 (k=3) + localize_open_45 + open Answer")
    ap.add_argument("--adapter-prefix", default="optc_b_gemma4", help="Local adapter subdir prefix under _scratch/adaptation-study/adapters/")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return run_selftest()

    occ.build_option_c_splits()
    splits_dir = occ.OPTION_C_DIR / "splits"
    desks = occ.load_study_desks()
    train_cases = occ.load_jsonl(pathlib.Path(a.cases_jsonl))
    ood_cases = occ.load_jsonl(splits_dir / "work_ood_2svc_val_cases.jsonl")
    own_ans_items = occ.load_jsonl(RUNS_DIR / "step4_verified/splits/own_services_test.jsonl")
    v1_open_work: list[dict[str, Any]] = []
    v1_open_desks: dict[str, dict[str, Any]] = {}
    v1_open_loc: list[dict[str, Any]] = []
    v1_open_ans: list[dict[str, Any]] = []
    if a.also_v1_open_set:
        import check_gates as cg_mod
        import option_c_wave2_open_eval as w2e
        g = cg_mod.inspect_gates()
        if not g["gates"]["G1_V1_GATE_B_AND_FREEZE"]["pass"]:
            raise SystemExit("BLOCKED: --also-v1-open-set requires G1_V1_GATE_B_AND_FREEZE == PASS")
        v1_open_work, v1_open_desks = w2e.load_v1_open_work_and_desks()
        v1_open_loc = w2e.load_v1_open_localize()
        v1_open_ans = occ.load_jsonl(w2e.ANSWER_OPEN_PATH)

    s1_prefix: str = ocgr.SEED_PLAYBOOKS["r0_workflow_and_channel"]
    if a.s1_prefix_json and pathlib.Path(a.s1_prefix_json).is_file():
        s1_prefix = str(json.loads(pathlib.Path(a.s1_prefix_json).read_text(encoding="utf-8")).get("prefix") or s1_prefix)

    if a.dry_run:
        print(json.dumps({
            "base_model": a.base_model,
            "train_cases": len(train_cases),
            "ood_cases": len(ood_cases),
            "rl_rounds": a.rl_rounds,
            "rl_cases_per_round": a.rl_cases_per_round,
            "max_gpu_usd": a.max_gpu_usd,
        }, indent=2))
        return 0

    out_dir = pathlib.Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    pod_id: str | None = None
    t0 = time.perf_counter()

    try:
        pod, gpu_used = runpod_gpu.create_pod_with_fallback(
            name="afrival-optc-sysb-gemma4",
            image="vllm/vllm-openai:nightly",
            cloud_type="SECURE",
            container_disk_gb=80,
            volume_gb=100,
            min_cuda_version="13.0",
            ports=["8000/http", "8001/http"],
            env={"HF_HOME": "/workspace/hf_cache", "HF_HUB_ENABLE_HF_TRANSFER": "1", "POD_JOB_TOKEN": token, "BASE_MODEL": a.base_model},
            entrypoint=["/bin/bash", "-c"],
            cmd=[POD_CONTROL_SH],
        )
        pod_id = str(pod.get("id") or "")
        cost_hr = float(pod.get("cost") or 0.0)
        print(f"[System B Gemma4] Pod {pod_id} on {gpu_used} (${cost_hr}/hr)", flush=True)
        runpod_gpu.wait_for_pod_running(pod_id, timeout_s=360)

        # Wait for controller
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            try:
                if json.loads(_ctl(pod_id, token, "GET", "/health", timeout=10.0).decode()).get("ok"):
                    break
            except Exception:
                time.sleep(4.0)
        else:
            raise TimeoutError("Controller did not become healthy")

        def _budget_ok(tag: str) -> None:
            est = ((time.perf_counter() - t0) / 3600.0) * cost_hr
            print(f"[System B Budget @ {tag}] est_gpu=${est:.2f} / cap=${a.max_gpu_usd:.2f}", flush=True)
            if est > a.max_gpu_usd:
                raise RuntimeError(f"Budget cap reached (${est:.2f} > ${a.max_gpu_usd:.2f})")

        # Phase 1: Base vLLM -> B_S0, B_S1 on OOD + B_S0 on 500 Answer + S2b on-policy RFT rollouts
        print("\n=== Phase 1: Starting vLLM for Gemma 4 E4B base + S2b On-Policy Rollouts ===", flush=True)
        _ctl(pod_id, token, "POST", "/vllm/start", data=json.dumps({}).encode())
        vllm_url = _wait_vllm(pod_id, token)

        ood_scores: dict[str, Any] = {}
        ans_scores: dict[str, Any] = {}
        v1_open_work_scores: dict[str, Any] = {}
        v1_open_loc_scores: dict[str, Any] = {}
        v1_open_ans_scores: dict[str, Any] = {}
        for lbl, pref, eff in [("B_S0", None, "default"), ("B_S0", None, "none"), ("B_S1", s1_prefix, "default")]:
            summ = s5w.run_work_eval_config(
                base_url=vllm_url, served_model=a.base_model, rung_label=lbl, vendor="Google",
                cases=ood_cases, desks_by_pack=desks, out_jsonl=out_dir / "ood_val_episodes.jsonl",
                reasoning_effort=eff, system_prefix=pref, k_runs=2, temperature=1.0, max_workers=a.max_workers,
            )
            ood_scores[f"{lbl}|{eff}"] = s5w._strip_internal(summ)
            print(f"  [B OOD {lbl}|{eff}] p^1={100*summ['pass_1']:.1f}% p^2={100*summ['pass_2']:.1f}% st={100*summ['layer_rates']['state_ok']:.1f}% ch={100*summ['layer_rates']['channel_ok']:.1f}% rtok={summ['mean_tokens_reasoning']:.0f}", flush=True)

        if a.also_v1_open_set:
            import option_c_wave2_open_eval as w2e
            for lbl, pref, eff in [("B_S0", None, "default"), ("B_S1", s1_prefix, "default")]:
                ws = s5w.run_work_eval_config(
                    base_url=vllm_url, served_model=a.base_model, rung_label=lbl, vendor="Google",
                    cases=v1_open_work, desks_by_pack=v1_open_desks, out_jsonl=out_dir / "v1_work_open_54_episodes.jsonl",
                    reasoning_effort=eff, system_prefix=pref, k_runs=3, temperature=1.0, max_workers=a.max_workers,
                )
                v1_open_work_scores[f"{lbl}|{eff}"] = s5w._strip_internal(ws)
                print(f"  [B V1_OPEN_54 {lbl}|{eff}] p^1={100*ws['pass_1']:.1f}% p^3={100*ws['pass_3']:.1f}% st={100*ws['layer_rates']['state_ok']:.1f}% ch={100*ws['layer_rates']['channel_ok']:.1f}%", flush=True)
            v1_open_loc_scores["B_S0|default"] = w2e.run_vllm_localize_config(
                base_url=vllm_url, served_model=a.base_model, rung_label="B_S0", vendor="Google",
                notices=v1_open_loc, out_jsonl=out_dir / "v1_localize_open_45_replies.jsonl",
                reasoning_effort="default", max_workers=a.max_workers,
            )

        ans_scores["B_S0"] = s5.score_items_on_vllm(
            base_url=vllm_url, served_model=a.base_model, rung_label="B_S0", vendor="Google",
            items=own_ans_items, out_jsonl=out_dir / "answer_own_test_replies.jsonl",
            max_workers=a.max_workers, reasoning_effort="default",
        )
        print(f"  [B ANS B_S0|default] L1={100*ans_scores['B_S0']['l1_rate']:.1f}% L2={100*ans_scores['B_S0']['l2_rate']:.1f}% L1+L2={100*ans_scores['B_S0']['l12_code_rate']:.1f}%", flush=True)
        _budget_ok("Phase1_BaseOOD")

        rft_jsonl = out_dir / "b_s2b_onpolicy_rft.jsonl"
        rft_stats = ocgr.collect_onpolicy_rft_rollouts(
            base_url=vllm_url, served_model=a.base_model, train_cases=train_cases, desks=desks,
            s1_prefix=s1_prefix, out_trajs_jsonl=rft_jsonl, out_stats_json=out_dir / "b_s2b_rft_stats.json",
            g_max=4, target_passes_per_case=2, self_correct_fails=True,
            max_workers=a.max_workers, max_cases=a.max_rft_cases,
        )
        print(f"  [Phase 1 RFT Rollouts] kept={rft_stats['total_kept_rows']} mean_rtok={rft_stats['mean_tokens_reasoning']}", flush=True)
        _budget_ok("Phase1_RFTRollouts")

        # Phase 2: Train B_S2b BF16 all-linear LoRA + merge for native vLLM serving
        print("\n=== Phase 2: Training B_S2b On-Policy Context-Distilled RFT LoRA (BF16 All-Linear) ===", flush=True)
        _ctl(pod_id, token, "POST", "/upload/data/b_s2b_train.jsonl", data=rft_jsonl.read_bytes(), timeout=180.0)
        _ctl(pod_id, token, "POST", "/job/run", data=json.dumps({
            "name": "sft_b_s2b",
            "script": "/workspace/train_sft_b.py",
            "env": {
                "TRAIN_JSONL": "/workspace/data/b_s2b_train.jsonl",
                "OUT_DIR": "/workspace/adapters/b_s2b",
                "MERGED_DIR": "/workspace/merged/b_s2b",
                "EPOCHS": "2",
                "LORA_RANK": str(a.rank),
                "LR": "1e-4",
                "SEED": "1",
            },
        }).encode())
        _wait_bg_job(pod_id, token, "sft_b_s2b")
        s2b_meta = _download_adapter(pod_id, token, "adapters/b_s2b", SCRATCH / f"adapters/{a.adapter_prefix}_s2b")
        print(f"  [Phase 2 DONE] B_S2b loss={s2b_meta['train_loss']:.4f} ({s2b_meta['elapsed_s']}s)", flush=True)
        _budget_ok("Phase2_S2bTrain")

        # Score B_S2b immediately before Phase 3 overwrites/frees old merged models!
        print("\n=== Phase 2b: Scoring B_S2b on OOD Val + 500 Answer (+ V1 Open Set if enabled) ===", flush=True)
        _ctl(pod_id, token, "POST", "/vllm/start", data=json.dumps({"model_path": "/workspace/merged/b_s2b"}).encode())
        vllm_url = _wait_vllm(pod_id, token)
        for eff in ("default", "none"):
            summ = s5w.run_work_eval_config(
                base_url=vllm_url, served_model="/workspace/merged/b_s2b", rung_label="B_S2b_rft", vendor="Google",
                cases=ood_cases, desks_by_pack=desks, out_jsonl=out_dir / "ood_val_episodes.jsonl",
                reasoning_effort=eff, k_runs=2, temperature=1.0, max_workers=a.max_workers,
            )
            ood_scores[f"B_S2b_rft|{eff}"] = s5w._strip_internal(summ)
            print(f"  [B OOD B_S2b_rft|{eff}] p^1={100*summ['pass_1']:.1f}% p^2={100*summ['pass_2']:.1f}% st={100*summ['layer_rates']['state_ok']:.1f}% ch={100*summ['layer_rates']['channel_ok']:.1f}% rtok={summ['mean_tokens_reasoning']:.0f}", flush=True)
        ans_scores["B_S2b_rft"] = s5.score_items_on_vllm(
            base_url=vllm_url, served_model="/workspace/merged/b_s2b", rung_label="B_S2b_rft", vendor="Google",
            items=own_ans_items, out_jsonl=out_dir / "answer_own_test_replies.jsonl",
            max_workers=a.max_workers, reasoning_effort="default",
        )
        print(f"  [B ANS B_S2b_rft|default] L1={100*ans_scores['B_S2b_rft']['l1_rate']:.1f}% L2={100*ans_scores['B_S2b_rft']['l2_rate']:.1f}% L1+L2={100*ans_scores['B_S2b_rft']['l12_code_rate']:.1f}%", flush=True)
        if a.also_v1_open_set:
            import option_c_wave2_open_eval as w2e
            for lbl, pref in [("B_S2b_rft", None), ("B_S2b_rft+S1", s1_prefix)]:
                ws = s5w.run_work_eval_config(
                    base_url=vllm_url, served_model="/workspace/merged/b_s2b", rung_label=lbl, vendor="Google",
                    cases=v1_open_work, desks_by_pack=v1_open_desks, out_jsonl=out_dir / "v1_work_open_54_episodes.jsonl",
                    reasoning_effort="default", system_prefix=pref, k_runs=3, temperature=1.0, max_workers=a.max_workers,
                )
                v1_open_work_scores[f"{lbl}|default"] = s5w._strip_internal(ws)
                print(f"  [B V1_OPEN_54 {lbl}|default] p^1={100*ws['pass_1']:.1f}% p^3={100*ws['pass_3']:.1f}% st={100*ws['layer_rates']['state_ok']:.1f}% ch={100*ws['layer_rates']['channel_ok']:.1f}%", flush=True)
            v1_open_loc_scores["B_S2b_rft|default"] = w2e.run_vllm_localize_config(
                base_url=vllm_url, served_model="/workspace/merged/b_s2b", rung_label="B_S2b_rft", vendor="Google",
                notices=v1_open_loc, out_jsonl=out_dir / "v1_localize_open_45_replies.jsonl",
                reasoning_effort="default", max_workers=a.max_workers,
            )
        _budget_ok("Phase2b_S2bEval")

        # Phase 3: 3 Online Rounds of Multi-Turn GSPO RLVR starting from B_S2b
        rng = random.Random(20261127)
        weighted_pool: list[dict[str, Any]] = []
        for c in train_cases:
            mult = 3 if c["channel"] == "ussd" else (2 if c["channel"] == "sms" else 1)
            weighted_pool.extend([c] * mult)
        rng.shuffle(weighted_pool)
        cur_adapter_pod = "/workspace/adapters/b_s2b"
        cur_merged_pod = "/workspace/merged/b_s2b"
        rl_round_logs: list[dict[str, Any]] = []
        cursor = 0

        for rnd in range(1, a.rl_rounds + 1):
            print(f"\n=== Phase 3 Round {rnd}/{a.rl_rounds}: Multi-Turn On-Policy GSPO RLVR on Gemma 4 E4B ===", flush=True)
            if rnd > 1:
                _ctl(pod_id, token, "POST", "/vllm/start", data=json.dumps({"model_path": cur_merged_pod}).encode())
                vllm_url = _wait_vllm(pod_id, token)

            rnd_cases: list[dict[str, Any]] = []
            seen: set[str] = set()
            while len(rnd_cases) < a.rl_cases_per_round:
                if cursor >= len(weighted_pool):
                    rng.shuffle(weighted_pool); cursor = 0
                c = weighted_pool[cursor]; cursor += 1
                if str(c["case_id"]) not in seen:
                    seen.add(str(c["case_id"])); rnd_cases.append(c)

            jobs = [(c, g) for c in rnd_cases for g in range(1, a.group_size + 1)]
            by_cid: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
            def _roll(job):
                c, g = job
                ep = study_harness.run_vllm_work_episode(
                    base_url=vllm_url, served_model=cur_merged_pod, rung_label=f"B_RL_r{rnd}", vendor="Google",
                    case=c, desk=desks[str(c["pack_id"])], reasoning_effort="default",
                    temperature=1.0, run_idx=g, return_messages=True,
                )
                rew, _ = occ.compute_work_reward(
                    c, grade=ep.get("grade") or {}, final_reply=ep.get("final_reply"),
                    tokens_reasoning=int(ep.get("tokens_reasoning") or 0),
                    aborted_api_error=ep.get("aborted_api_error"),
                )
                ep["reward"] = rew
                return str(c["case_id"]), ep

            with cf.ThreadPoolExecutor(max_workers=a.max_workers) as ex:
                for cid, ep in ex.map(_roll, jobs):
                    by_cid[cid].append(ep)

            train_rollouts: list[dict[str, Any]] = []
            passes = []; rews = []; kept_g = 0
            for c in rnd_cases:
                grp = by_cid[str(c["case_id"])]
                rs = [float(x["reward"]) for x in grp]
                passes.extend(bool(x["passed"]) for x in grp)
                rews.extend(rs)
                if max(rs) - min(rs) < 0.03:
                    continue
                kept_g += 1
                mr = sum(rs) / len(rs)
                sr = max(0.25, math.sqrt(sum((r - mr) ** 2 for r in rs) / len(rs)))
                for ep in grp:
                    adv = max(-2.5, min(2.5, (float(ep["reward"]) - mr) / sr))
                    if abs(adv) >= 1e-4 and ep.get("messages"):
                        train_rollouts.append({
                            "case_id": ep["case_id"],
                            "advantage": round(adv, 5),
                            "reward": ep["reward"],
                            "tools": ep["tools"],
                            "messages": ep["messages"],
                        })
            print(f"  [B RL Round {rnd}] rollouts pass^1={100*sum(passes)/max(1,len(passes)):.1f}% rew={sum(rews)/max(1,len(rews)):.3f} kept_groups={kept_g}/{len(rnd_cases)} train_seqs={len(train_rollouts)}", flush=True)
            if not train_rollouts:
                break

            rl_in_bytes = ("\n".join(json.dumps(x, ensure_ascii=False) for x in train_rollouts) + "\n").encode("utf-8")
            _ctl(pod_id, token, "POST", f"/upload/data/b_rl_r{rnd}.jsonl", data=rl_in_bytes, timeout=180.0)
            next_adapter_pod = f"/workspace/adapters/b_s2c_r{rnd}"
            next_merged_pod = f"/workspace/merged/b_s2c_r{rnd}"
            prev_merged_rel = pathlib.PurePosixPath(cur_merged_pod).name
            _ctl(pod_id, token, "POST", "/job/run", data=json.dumps({
                "name": f"rlvr_b_r{rnd}",
                "script": "/workspace/train_rlvr_b.py",
                "env": {
                    "ROLLOUTS_JSONL": f"/workspace/data/b_rl_r{rnd}.jsonl",
                    "INIT_ADAPTER": cur_adapter_pod,
                    "OUT_DIR": next_adapter_pod,
                    "MERGED_DIR": next_merged_pod,
                    "LORA_RANK": str(a.rank),
                    "LR": "2.5e-5",
                    "KL_BETA": "0.02",
                },
            }).encode())
            _wait_bg_job(pod_id, token, f"rlvr_b_r{rnd}")
            # Free previous merged dir to keep volume usage minimal
            _ctl(pod_id, token, "POST", "/rm_merged", data=json.dumps({"rel": prev_merged_rel}).encode())
            cur_adapter_pod = next_adapter_pod
            cur_merged_pod = next_merged_pod
            r_meta = _download_adapter(pod_id, token, f"adapters/b_s2c_r{rnd}", SCRATCH / f"adapters/{a.adapter_prefix}_s2c_r{rnd}")
            rl_round_logs.append({"round": rnd, "rollout_pass_1": round(sum(passes)/max(1,len(passes)), 4), "kept_groups": kept_g, **r_meta})
            _budget_ok(f"Phase3_RL_r{rnd}")

        # Phase 4: Score final B_S2c_gspo on OOD val (default & none) + 500 Answer (+ V1 Open Set if enabled)
        if rl_round_logs:
            print("\n=== Phase 4: Final Off-Platform Scoring of B_S2c_gspo ===", flush=True)
            _ctl(pod_id, token, "POST", "/vllm/start", data=json.dumps({"model_path": cur_merged_pod}).encode())
            vllm_url = _wait_vllm(pod_id, token)
            for eff in ("default", "none"):
                summ = s5w.run_work_eval_config(
                    base_url=vllm_url, served_model=cur_merged_pod, rung_label="B_S2c_gspo", vendor="Google",
                    cases=ood_cases, desks_by_pack=desks, out_jsonl=out_dir / "ood_val_episodes.jsonl",
                    reasoning_effort=eff, k_runs=2, temperature=1.0, max_workers=a.max_workers,
                )
                ood_scores[f"B_S2c_gspo|{eff}"] = s5w._strip_internal(summ)
                print(f"  [B OOD B_S2c_gspo|{eff}] p^1={100*summ['pass_1']:.1f}% p^2={100*summ['pass_2']:.1f}% st={100*summ['layer_rates']['state_ok']:.1f}% ch={100*summ['layer_rates']['channel_ok']:.1f}% rtok={summ['mean_tokens_reasoning']:.0f}", flush=True)

            ans_scores["B_S2c_gspo"] = s5.score_items_on_vllm(
                base_url=vllm_url, served_model=cur_merged_pod, rung_label="B_S2c_gspo", vendor="Google",
                items=own_ans_items, out_jsonl=out_dir / "answer_own_test_replies.jsonl",
                max_workers=a.max_workers, reasoning_effort="default",
            )
            print(f"  [B ANS B_S2c_gspo|default] L1={100*ans_scores['B_S2c_gspo']['l1_rate']:.1f}% L2={100*ans_scores['B_S2c_gspo']['l2_rate']:.1f}% L1+L2={100*ans_scores['B_S2c_gspo']['l12_code_rate']:.1f}%", flush=True)
            if a.also_v1_open_set:
                import option_c_wave2_open_eval as w2e
                for lbl, pref in [("B_S2c_gspo", None), ("B_S2c_gspo+S1", s1_prefix)]:
                    ws = s5w.run_work_eval_config(
                        base_url=vllm_url, served_model=cur_merged_pod, rung_label=lbl, vendor="Google",
                        cases=v1_open_work, desks_by_pack=v1_open_desks, out_jsonl=out_dir / "v1_work_open_54_episodes.jsonl",
                        reasoning_effort="default", system_prefix=pref, k_runs=3, temperature=1.0, max_workers=a.max_workers,
                    )
                    v1_open_work_scores[f"{lbl}|default"] = s5w._strip_internal(ws)
                    print(f"  [B V1_OPEN_54 {lbl}|default] p^1={100*ws['pass_1']:.1f}% p^3={100*ws['pass_3']:.1f}% st={100*ws['layer_rates']['state_ok']:.1f}% ch={100*ws['layer_rates']['channel_ok']:.1f}%", flush=True)
                v1_open_loc_scores["B_S2c_gspo|default"] = w2e.run_vllm_localize_config(
                    base_url=vllm_url, served_model=cur_merged_pod, rung_label="B_S2c_gspo", vendor="Google",
                    notices=v1_open_loc, out_jsonl=out_dir / "v1_localize_open_45_replies.jsonl",
                    reasoning_effort="default", max_workers=a.max_workers,
                )

        elapsed_s = time.perf_counter() - t0
        report = {
            "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "base_model": a.base_model,
            "adapter_prefix": a.adapter_prefix,
            "gpu": gpu_used,
            "pod_cost_per_hr": cost_hr,
            "pod_elapsed_s": round(elapsed_s, 1),
            "est_pod_usd": round((elapsed_s / 3600.0) * cost_hr, 4),
            "rft_stats": rft_stats,
            "s2b_train": s2b_meta,
            "rl_rounds": rl_round_logs,
            "ood_2svc_val": ood_scores,
            "own_answer_500": ans_scores,
            "v1_open_work_54": v1_open_work_scores,
            "v1_open_localize_45": v1_open_loc_scores,
            "v1_open_answer_880": v1_open_ans_scores,
        }
        rpath = out_dir / "system_b_option_c_report.json"
        rpath.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"\n[System B COMPLETE] {rpath} | est_gpu=${report['est_pod_usd']:.2f}", flush=True)
        return 0
    finally:
        if pod_id:
            print(f"[System B] Terminating pod {pod_id}...", flush=True)
            try:
                runpod_gpu.terminate_pod(pod_id)
                print(f"[System B] Pod {pod_id} terminated cleanly.", flush=True)
            except Exception as exc:
                print(f"WARNING: failed to terminate pod {pod_id}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
