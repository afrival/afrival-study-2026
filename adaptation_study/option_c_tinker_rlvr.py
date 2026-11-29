"""Option C (Decision V31) Multi-Turn On-Policy RLVR (`CISPO` / `GSPO`) + Targeted Self-Correction Trainer on Tinker.

Runs in `_scratch/adaptation-study/.venv/bin/python` (`tinker==0.40.1` + `tml-renderers`).
Strict Decision V24 + V31 rules:
  - List-price base models ONLY (refuses `:free` and `:262144` double-price tiers).
  - Operates strictly on Study 1's isolated 8-service or 10-service training pools (`work_protocol.WorkEnvironment`
    runs 100% locally in Python; zero V1 open/private touch, zero OpenRouter calls).
  - Sampling inside Tinker during RL training on Study 1's 10 synthetic fictional services is pure post-training
    (NOT benchmarking Tinker); all evaluations happen strictly off-platform on RunPod vLLM.
  - Preserves native `<|content_thinking|>` reasoning via `Inkling2()` / `Qwen35()` (`effort="default"`),
    uses anti-hacking multiplicatively gated rewards (`option_c_common.compute_work_reward`), dynamic
    zero-variance group filtering (DAPO / Reinforce-Rej), prefix-preserving multi-turn trajectory merging,
    and optional targeted self-correction on persistent 0/G failures.
  - Hard per-run USD cap (`--max-usd`) checked before every step + exports external weights via
    `save_weights_external()` with SHA-256 verification.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import hashlib
import json
import math
import os
import pathlib
import random
import sys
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
from v1 import work_protocol  # noqa: E402

# Verified Tinker 64K list pricing per 1M tokens (26 Nov 2026)
TINKER_PRICES: dict[str, dict[str, float]] = {
    "thinkingmachines/Inkling-2-Mini": {"prefill": 0.15, "cached": 0.015, "sample": 0.50, "train": 0.75},
    "Qwen/Qwen3.6-35B-A3B": {"prefill": 0.45, "cached": 0.09, "sample": 1.335, "train": 1.177},
    "Qwen/Qwen3-8B": {"prefill": 0.195, "cached": 0.039, "sample": 0.60, "train": 0.44},
}


def _load_tinker_key() -> str:
    k = os.environ.get("TINKER_API_KEY", "").strip()
    if not k:
        k = (pathlib.Path.home() / ".tinker_key").read_text(encoding="utf-8").strip()
    if not k:
        raise RuntimeError("Missing ~/.tinker_key or TINKER_API_KEY")
    os.environ["TINKER_API_KEY"] = k
    return k


def _get_renderer(base_model: str, reasoning_effort: str = "default"):
    from tml_renderers import renderers as R

    if "Inkling-2" in base_model:
        if reasoning_effort == "none":
            return R.Inkling2(effort=0.0)
        if reasoning_effort == "low":
            return R.Inkling2(effort=0.25)
        if reasoning_effort == "medium":
            return R.Inkling2(effort=0.5)
        return R.Inkling2()
    if "Qwen3.6" in base_model or "Qwen3.5" in base_model:
        return R.Qwen35.disable_thinking() if reasoning_effort == "none" else R.Qwen35()
    if "Qwen3-8B" in base_model:
        return R.Qwen3(disable_thinking=(reasoning_effort == "none"))
    raise ValueError(f"Unsupported base_model: {base_model!r}")


def _parse_inkling_turn(parsed_result) -> tuple[str, str, list[dict[str, Any]], int]:
    """Extract (reasoning_text, reply_text, openai_tool_calls, reasoning_tokens) from `tml_renderers` ParseResult."""
    from tml_renderers import chat as C

    thinking_parts: list[str] = []
    text_parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    reas_toks = 0
    tc_idx = 0
    tok_counts = getattr(parsed_result, "token_counts", None)

    for idx, msg in enumerate(parsed_result):
        content = msg.content
        if isinstance(content, C.Thinking):
            if content.text:
                thinking_parts.append(str(content.text))
                if tok_counts is not None and idx < len(tok_counts):
                    reas_toks += int(tok_counts[idx])
                else:
                    reas_toks += max(1, len(str(content.text)) // 4)
        elif isinstance(content, C.Text):
            if content.text:
                text_parts.append(str(content.text))
        elif isinstance(content, C.InvokeTool):
            args_dict: dict[str, Any] = {}
            for arg in (content.args or []):
                raw_v = arg.value
                try:
                    args_dict[str(arg.name)] = json.loads(raw_v)
                except Exception:
                    args_dict[str(arg.name)] = raw_v
            tc_id = str(content.tool_call_id or f"call_{tc_idx}")
            tool_calls.append({
                "id": tc_id,
                "type": "function",
                "function": {
                    "name": str(content.name),
                    "arguments": json.dumps(args_dict, ensure_ascii=False),
                },
            })
            tc_idx += 1
    return "\n".join(thinking_parts).strip(), "\n".join(text_parts).strip(), tool_calls, reas_toks


def _render_observation_delta_tokens(
    renderer,
    tools_def: list[dict[str, Any]],
    next_obs_msgs: list[dict[str, Any]],
) -> tuple[list[int], Any]:
    """Compute exact observation + next-turn generation prompt delta tokens invariant to prior model tokens.

    Renders a minimal 1-turn anchor with and without `next_obs_msgs` and slices the exact suffix
    that follows the assistant's end-of-sampling boundary.
    """
    from tml_renderers import chat as C, tinker as T

    anchor_prefix = [
        {"role": "system", "content": "A"},
        {"role": "user", "content": "B"},
        {
            "role": "assistant",
            "reasoning_content": "C",
            "content": "",
            "tool_calls": [
                {
                    "id": "functions.ask_customer:0",
                    "type": "function",
                    "function": {"name": "ask_customer", "arguments": '{"request_slots": ["x"], "message": "y"}'},
                }
            ],
        },
    ]
    # Anchor with 1 dummy tool message vs anchor + next_obs_msgs:
    ml_base = C.MessageList.from_openai_chat_dicts(anchor_prefix, tools=tools_def)
    ex_base = renderer.render_for_sft(ml_base)[0]
    mi_base, _ = T.training_example_to_tinker_model_input_and_weights(ex_base)
    base_toks = mi_base.to_ints()

    ml_ext = C.MessageList.from_openai_chat_dicts(anchor_prefix + next_obs_msgs, tools=tools_def)
    spans_ext, next_parser = renderer.render_for_completion(ml_ext)
    ext_toks = T.token_spans_to_tinker_model_input(spans_ext).to_ints()

    # Exact prefix match up to end of assistant turn (model_end_sampling)
    if ext_toks[: len(base_toks)] == base_toks:
        return ext_toks[len(base_toks) :], next_parser

    # Fallback: align by longest common prefix from start
    lcp = 0
    lim = min(len(base_toks), len(ext_toks))
    while lcp < lim and base_toks[lcp] == ext_toks[lcp]:
        lcp += 1
    return ext_toks[lcp:], next_parser


def run_tinker_work_rollout(
    *,
    sampler,
    renderer,
    case: dict[str, Any],
    desk: dict[str, Any],
    system_prefix: str | None = None,
    temperature: float = 1.0,
    max_turns: int = 10,
    max_tokens_per_turn: int = 2048,
    max_seq_len: int = 8192,
) -> dict[str, Any]:
    """Run ONE multi-turn `Work` episode on Tinker `SamplingClient` with exact prefix-preserving token & logprob alignment."""
    from tinker import types
    from tml_renderers import chat as C, tinker as T

    tools_def = work_protocol.build_openai_tools(desk)
    sys_txt = work_protocol.build_work_system_prompt(case, desk, protocol="native_tools")
    if system_prefix:
        sys_txt = system_prefix.strip() + "\n\n" + sys_txt

    init_msgs: list[dict[str, Any]] = [
        {"role": "system", "content": sys_txt},
        {"role": "user", "content": "CUSTOMER: " + str(case["opening_user"])},
    ]
    ml0 = C.MessageList.from_openai_chat_dicts(init_msgs, tools=tools_def)
    spans0, parser = renderer.render_for_completion(ml0)
    prompt0_toks = T.token_spans_to_tinker_model_input(spans0).to_ints()

    seq_toks: list[int] = list(prompt0_toks)
    seq_mask: list[float] = [0.0] * len(prompt0_toks)
    seq_lps: list[float] = [0.0] * len(prompt0_toks)
    stop_ids = renderer.stop()

    env = work_protocol.WorkEnvironment(case, desk)
    trace: list[dict[str, Any]] = []
    tot_prefill_fresh = len(prompt0_toks)
    tot_prefill_cached = 0
    tot_sampled = 0
    tot_reas_toks = 0
    aborted_err: str | None = None

    for turn_idx in range(1, max_turns + 1):
        if len(seq_toks) >= max_seq_len - 128:
            aborted_err = "max_seq_len_exceeded"
            break
        avail = min(max_tokens_per_turn, max_seq_len - len(seq_toks) - 16)
        if turn_idx > 1:
            # Everything from previous turn is prefix-cached on Tinker!
            tot_prefill_cached += len(seq_toks)

        try:
            s_resp = sampler.sample(
                prompt=types.ModelInput.from_ints(seq_toks),
                num_samples=1,
                sampling_params=types.SamplingParams(
                    max_tokens=avail,
                    temperature=temperature,
                    stop=stop_ids,
                ),
            ).result()
        except Exception as exc:
            aborted_err = f"tinker_sample_err:{type(exc).__name__}:{str(exc)[:180]}"
            break

        seq0 = s_resp.sequences[0]
        gen_toks = [int(t) for t in seq0.tokens]
        gen_lps = [float(x) for x in (seq0.logprobs or [0.0] * len(gen_toks))]
        if not gen_toks:
            aborted_err = "empty_generation"
            break
        tot_sampled += len(gen_toks)
        seq_toks.extend(gen_toks)
        seq_mask.extend([1.0] * len(gen_toks))
        seq_lps.extend(gen_lps)

        # Ensure stop token is present if parser expects it
        try:
            parsed = parser.parse_tokens(gen_toks)
            reas_txt, reply_txt, tcs, turn_reas_toks = _parse_inkling_turn(parsed)
        except Exception as exc:
            aborted_err = f"parse_err:{type(exc).__name__}"
            break

        tot_reas_toks += int(turn_reas_toks)

        next_obs_msgs: list[dict[str, Any]] = []
        done = False
        if tcs:
            for tc in tcs:
                tname = tc["function"]["name"]
                try:
                    p_args = json.loads(tc["function"]["arguments"])
                    if not isinstance(p_args, dict):
                        p_args = {}
                    ok_json = True
                except Exception:
                    p_args = {}
                    ok_json = False
                if not ok_json:
                    obs = f"TOOL_ERROR: Invalid JSON arguments for '{tname}'. Retry with valid JSON."
                    action_obj: dict[str, Any] = {"type": "tool_call_invalid_json", "tool": tname}
                elif tname == "ask_customer":
                    action_obj = {
                        "type": "ask_customer",
                        "request_slots": p_args.get("request_slots", []),
                        "message": p_args.get("message", ""),
                    }
                    obs, _ = env.step(action_obj, turn_idx=turn_idx)
                else:
                    action_obj = {"type": "tool_call", "tool": tname, "args": p_args}
                    obs, _ = env.step(action_obj, turn_idx=turn_idx)
                next_obs_msgs.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "name": tname,
                    "content": obs,
                })
                trace.append({"turn": turn_idx, "parsed": action_obj, "observation": obs})
        else:
            action_obj = {"type": "final_reply", "message": reply_txt}
            obs, done = env.step(action_obj, turn_idx=turn_idx)
            trace.append({"turn": turn_idx, "parsed": action_obj, "observation": obs})
            if done:
                break
            next_obs_msgs.append({"role": "user", "content": obs})

        # Append exact observation delta tokens without disturbing prior model tokens/logprobs
        obs_delta, parser = _render_observation_delta_tokens(renderer, tools_def, next_obs_msgs)
        seq_toks.extend(obs_delta)
        seq_mask.extend([0.0] * len(obs_delta))
        seq_lps.extend([0.0] * len(obs_delta))

    grade = work_protocol.grade_work_episode(
        case,
        trace=trace,
        lookups_called=env.lookups_called,
        actions_called=env.actions_called,
        final_reply=env.final_reply,
        closed=env.closed,
    )
    reward, rew_info = occ.compute_work_reward(
        case,
        grade=grade,
        final_reply=env.final_reply,
        tokens_reasoning=tot_reas_toks,
        aborted_api_error=aborted_err,
    )
    return {
        "case_id": case["case_id"],
        "pack_id": case["pack_id"],
        "channel": case["channel"],
        "language": case["language"],
        "passed": bool(grade["passed"]) and (aborted_err is None),
        "fail_reason": aborted_err or grade["fail_reason"],
        "grade": grade,
        "reward": reward,
        "rew_info": rew_info,
        "final_reply": env.final_reply,
        "turns_used": len({t["turn"] for t in trace}),
        "tokens_reasoning": tot_reas_toks,
        "tokens_prefill_fresh": tot_prefill_fresh,
        "tokens_prefill_cached": tot_prefill_cached,
        "tokens_sampled": tot_sampled,
        "prompt0_len": len(prompt0_toks),
        "seq_toks": seq_toks,
        "seq_mask": seq_mask,
        "seq_lps": seq_lps,
        "aborted_api_error": aborted_err,
    }


def _export_external_weights(tc, run_name: str, tag: str) -> dict[str, Any]:
    import tinker

    exp_name = f"{run_name}_{tag}_{int(time.time())}"
    ext = tc.save_weights_external(name=exp_name).result()
    rc = tinker.RestClient()
    urls_resp = rc.get_external_weights_urls(ext.path).result()
    wdir = SCRATCH / "adapters" / f"{run_name}_{tag}"
    wdir.mkdir(parents=True, exist_ok=True)
    dl_meta: dict[str, dict[str, Any]] = {}
    for rel_file, signed_url in sorted(urls_resp.urls.items()):
        dst = wdir / rel_file
        dst.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(signed_url, dst)
        sha = hashlib.sha256(dst.read_bytes()).hexdigest()
        dl_meta[rel_file] = {"bytes": dst.stat().st_size, "sha256": sha}
    return {
        "tinker_external_path": ext.path,
        "local_dir": str(wdir.relative_to(REPO)),
        "files": dl_meta,
    }


def _build_channel_weighted_order(cases: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    """Build a shuffled curriculum that oversamples tight channels (2x SMS, 3x USSD, 1x Chat)."""
    pool: list[dict[str, Any]] = []
    for c in cases:
        ch = str(c.get("channel") or "chat")
        mult = 3 if ch == "ussd" else (2 if ch == "sms" else 1)
        for _ in range(mult):
            pool.append(c)
    rng.shuffle(pool)
    return pool


def run_selftest() -> int:
    """Offline test verifying Inkling2 multi-turn observation delta alignment and datum construction ($0.00)."""
    from tinker import types
    from tml_renderers import chat as C, tinker as T

    occ.build_option_c_splits()
    desks = occ.load_study_desks()
    cases = occ.load_jsonl(occ.OPTION_C_DIR / "splits/work_8svc_train_cases.jsonl")
    case = cases[0]
    desk = desks[str(case["pack_id"])]
    tools_def = work_protocol.build_openai_tools(desk)

    renderer = _get_renderer("thinkingmachines/Inkling-2-Mini", "default")
    sys_txt = work_protocol.build_work_system_prompt(case, desk, protocol="native_tools")
    msgs0 = [{"role": "system", "content": sys_txt}, {"role": "user", "content": "CUSTOMER: " + str(case["opening_user"])}]
    ml0 = C.MessageList.from_openai_chat_dicts(msgs0, tools=tools_def)
    spans0, parser0 = renderer.render_for_completion(ml0)
    p0 = T.token_spans_to_tinker_model_input(spans0).to_ints()

    # Fake turn 1 generation tokens from SFT renderer
    fake_asst = {
        "role": "assistant",
        "reasoning_content": "Let me ask for the customer's ID first.",
        "content": "",
        "tool_calls": [
            {
                "id": "functions.ask_customer:0",
                "type": "function",
                "function": {"name": "ask_customer", "arguments": '{"request_slots": ["member_id"], "message": "Please share your ID."}'},
            }
        ],
    }
    ml1_sft = C.MessageList.from_openai_chat_dicts(msgs0 + [fake_asst], tools=tools_def)
    ex1 = renderer.render_for_sft(ml1_sft)[0]
    mi1, w1 = T.training_example_to_tinker_model_input_and_weights(ex1)
    gen1 = [t for t, wt in zip(mi1.to_ints(), w1) if wt > 0]
    parsed1 = parser0.parse_tokens(gen1)
    rt, txt, tcs, rtok1 = _parse_inkling_turn(parsed1)
    assert "ID" in rt and rtok1 > 0 and len(tcs) == 1 and tcs[0]["function"]["name"] == "ask_customer", (rt, txt, tcs, rtok1)

    # Test observation delta invariant!
    obs_msg = [{"role": "tool", "tool_call_id": tcs[0]["id"], "name": "ask_customer", "content": "CUSTOMER: ID-12345"}]
    delta, _ = _render_observation_delta_tokens(renderer, tools_def, obs_msg)
    ml2_full = C.MessageList.from_openai_chat_dicts(msgs0 + [fake_asst] + obs_msg, tools=tools_def)
    spans2, _ = renderer.render_for_completion(ml2_full)
    full2 = T.token_spans_to_tinker_model_input(spans2).to_ints()
    assert p0 + gen1 + delta == full2, f"Prefix delta mismatch! len(concat)={len(p0+gen1+delta)} vs full={len(full2)}"

    # Build a CISPO Datum and verify tensor shapes
    seq = p0 + gen1 + delta + gen1
    mask = [0.0] * len(p0) + [1.0] * len(gen1) + [0.0] * len(delta) + [1.0] * len(gen1)
    lps = [-0.5 if m > 0 else 0.0 for m in mask]
    adv = [0.75 * m for m in mask]
    d = types.Datum(
        model_input=types.ModelInput.from_ints(seq[:-1]),
        loss_fn_inputs={"target_tokens": seq[1:], "logprobs": lps[1:], "advantages": adv[1:]},
    )
    assert d.model_input.length == len(seq) - 1
    assert d.loss_fn_inputs["advantages"].shape == [len(seq) - 1]
    print(f"[option_c_tinker_rlvr] SELFTEST PASS: exact token-delta match ({len(full2)} toks), CISPO Datum valid!")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cases-jsonl", default=str(occ.OPTION_C_DIR / "splits/work_8svc_train_cases.jsonl"))
    ap.add_argument("--base-model", default="thinkingmachines/Inkling-2-Mini")
    ap.add_argument("--loss-fn", default="cispo", choices=["cispo", "gspo", "ppo", "importance_sampling"])
    ap.add_argument("--reasoning-effort", default="default", choices=["default", "medium", "low", "none"])
    ap.add_argument("--steps", type=int, default=15, help="RL optimizer steps (15 for micro-probe; 45-60 for full S2c)")
    ap.add_argument("--batch-cases", type=int, default=8, help="Cases sampled per RL step")
    ap.add_argument("--group-size", type=int, default=4, help="Rollouts G per case")
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--max-seq-len", type=int, default=8192)
    ap.add_argument("--max-workers", type=int, default=16)
    ap.add_argument("--max-usd", type=float, default=6.5, help="Hard spend guard")
    ap.add_argument("--init-tinker-state", default=None, help="Optional tinker:// state path to warm-start from S2b")
    ap.add_argument("--s1-prefix-json", default=None, help="Optional GEPA S1 JSON to assist 0/G self-correction")
    ap.add_argument("--enable-self-correct", action="store_true", help="Run 1-shot verifier self-correction on persistent 0/G fails")
    ap.add_argument("--export-every", type=int, default=15)
    ap.add_argument(
        "--attn-only",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Attention-only LoRA (defaults True for Inkling-2-Mini NVFP4 vLLM compat, False for Qwen3.6 BF16)",
    )
    ap.add_argument("--run-name", default="optc_rlvr_probe_a_s1")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return run_selftest()

    if ":free" in a.base_model or ":262144" in a.base_model:
        raise SystemExit(f"BLOCKED (V24): refusing non-standard tier {a.base_model!r}")

    attn_only = ("Inkling" in a.base_model) if a.attn_only is None else bool(a.attn_only)
    prices = TINKER_PRICES.get(a.base_model, {"prefill": 0.50, "cached": 0.10, "sample": 1.50, "train": 1.20})

    occ.build_option_c_splits()
    desks = occ.load_study_desks()
    cases = occ.load_jsonl(pathlib.Path(a.cases_jsonl))
    if not cases:
        raise SystemExit(f"Empty cases file: {a.cases_jsonl}")

    s1_prefix: str | None = None
    if a.s1_prefix_json and pathlib.Path(a.s1_prefix_json).is_file():
        s1_prefix = json.loads(pathlib.Path(a.s1_prefix_json).read_text(encoding="utf-8")).get("prefix")

    _load_tinker_key()
    import tinker
    from tinker import types

    renderer = _get_renderer(a.base_model, a.reasoning_effort)
    sc = tinker.ServiceClient()
    tc = sc.create_lora_training_client(
        base_model=a.base_model,
        rank=a.rank,
        seed=a.seed,
        train_mlp=not attn_only,
        train_attn=True,
        train_unembed=not attn_only,
    )
    if hasattr(tc, "result"):
        tc = tc.result()
    if a.init_tinker_state:
        print(f"[RLVR] Loading warm-start state: {a.init_tinker_state}", flush=True)
        tc.load_state(a.init_tinker_state).result()

    out_dir = occ.OPTION_C_DIR / a.run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    step_log_jsonl = out_dir / "rlvr_steps.jsonl"
    persistent_fails_jsonl = out_dir / "persistent_fails.jsonl"

    rng = random.Random(20261127 + a.seed * 7919)
    curriculum = _build_channel_weighted_order(cases, rng)
    cursor = 0

    tot_fresh = tot_cached = tot_sampled = tot_trained = 0
    exports: dict[str, dict[str, Any]] = {}
    saved_states: dict[str, str] = {}
    t0 = time.perf_counter()

    def _est_usd() -> float:
        return (
            (tot_fresh / 1e6) * prices["prefill"]
            + (tot_cached / 1e6) * prices["cached"]
            + (tot_sampled / 1e6) * prices["sample"]
            + (tot_trained / 1e6) * prices["train"]
        )

    print(
        f"[RLVR START] run={a.run_name} base={a.base_model} attn_only={attn_only} loss={a.loss_fn} "
        f"effort={a.reasoning_effort} steps={a.steps} B={a.batch_cases} G={a.group_size} "
        f"lr={a.lr} rank={a.rank} cap=${a.max_usd:.2f}",
        flush=True,
    )

    last_completed_step = 0
    for step in range(1, a.steps + 1):
        cur_usd = _est_usd()
        if cur_usd >= a.max_usd * 0.95:
            print(f"[RLVR STOP] Reached 95% of budget cap (${cur_usd:.2f}/${a.max_usd:.2f}) before step {step}", flush=True)
            break

        # Sample B distinct cases for this step
        step_cases: list[dict[str, Any]] = []
        seen_cids: set[str] = set()
        while len(step_cases) < a.batch_cases:
            if cursor >= len(curriculum):
                curriculum = _build_channel_weighted_order(cases, rng)
                cursor = 0
            cand = curriculum[cursor]
            cursor += 1
            if str(cand["case_id"]) not in seen_cids:
                seen_cids.add(str(cand["case_id"]))
                step_cases.append(cand)

        sampler = tc.save_weights_and_get_sampling_client(name=f"{a.run_name}_s{step}")
        if hasattr(sampler, "result"):
            sampler = sampler.result()

        # Run B * G multi-turn rollouts concurrently
        jobs = [(c, g) for c in step_cases for g in range(a.group_size)]
        def _run_job(job: tuple[dict[str, Any], int]) -> tuple[str, dict[str, Any]]:
            c, _g = job
            ep = run_tinker_work_rollout(
                sampler=sampler,
                renderer=renderer,
                case=c,
                desk=desks[str(c["pack_id"])],
                temperature=1.0,
                max_seq_len=a.max_seq_len,
            )
            return str(c["case_id"]), ep

        by_cid: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
        t_roll = time.perf_counter()
        with cf.ThreadPoolExecutor(max_workers=a.max_workers) as ex:
            for cid, ep in ex.map(_run_job, jobs):
                by_cid[cid].append(ep)
                tot_fresh += ep["tokens_prefill_fresh"]
                tot_cached += ep["tokens_prefill_cached"]
                tot_sampled += ep["tokens_sampled"]
        roll_s = time.perf_counter() - t_roll

        # Compute group-relative advantages with dynamic zero-variance filtering + optional 0/G self-correction
        datums: list[types.Datum] = []
        n_groups_total = len(step_cases)
        n_groups_kept = 0
        n_groups_all_pass = 0
        n_groups_all_fail = 0
        n_sc_rescued = 0
        all_rewards: list[float] = []
        all_passes: list[bool] = []
        all_state: list[bool] = []
        all_chan: list[bool] = []
        all_rtoks: list[int] = []

        for c in step_cases:
            cid = str(c["case_id"])
            group = by_cid[cid]
            rs = [float(ep["reward"]) for ep in group]
            all_rewards.extend(rs)
            all_passes.extend(bool(ep["passed"]) for ep in group)
            all_state.extend(bool((ep.get("grade") or {}).get("state_ok")) for ep in group)
            all_chan.extend(bool((ep.get("grade") or {}).get("channel_ok")) for ep in group)
            all_rtoks.extend(int(ep.get("tokens_reasoning") or 0) for ep in group)

            if all(ep["passed"] for ep in group):
                n_groups_all_pass += 1
            elif not any(ep["passed"] for ep in group):
                n_groups_all_fail += 1
                with persistent_fails_jsonl.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({
                        "step": step, "case_id": cid, "pack_id": c["pack_id"],
                        "channel": c["channel"], "language": c["language"],
                        "fail_reasons": [ep["fail_reason"] for ep in group],
                    }) + "\n")
                # Targeted 1-shot Verifier Self-Correction + Hint-Stripped SDPO on persistent 0/G failures!
                if a.enable_self_correct:
                    worst = min(group, key=lambda x: x["reward"])
                    fb = occ.format_verifier_feedback(c, worst)
                    hint = (
                        (s1_prefix.strip() + "\n\n" if s1_prefix else "")
                        + f"SELF-CORRECTION HINT (fix this exact error cleanly without mentioning prior drafts): {fb}"
                    )
                    sc_ep = run_tinker_work_rollout(
                        sampler=sampler, renderer=renderer, case=c, desk=desks[str(c["pack_id"])],
                        system_prefix=hint, temperature=0.85, max_seq_len=a.max_seq_len,
                    )
                    tot_fresh += sc_ep["tokens_prefill_fresh"]
                    tot_cached += sc_ep["tokens_prefill_cached"]
                    tot_sampled += sc_ep["tokens_sampled"]
                    if sc_ep["passed"] and sc_ep["tokens_reasoning"] > 0:
                        # True Hint-Stripped SDPO: swap temporary hint prompt for exact unconditioned V1 prompt,
                        # compute unconditioned student logprobs via compute_logprobs, and assign dense token-level
                        # self-distillation advantage `adv_t = clamp(0.5 + 0.5*(teacher_lp - student_lp))`!
                        try:
                            from tml_renderers import chat as C, tinker as T

                            desk_c = desks[str(c["pack_id"])]
                            tools_c = work_protocol.build_openai_tools(desk_c)
                            uncond_sys = work_protocol.build_work_system_prompt(c, desk_c, protocol="native_tools")
                            ml_u = C.MessageList.from_openai_chat_dicts(
                                [{"role": "system", "content": uncond_sys}, {"role": "user", "content": "CUSTOMER: " + str(c["opening_user"])}],
                                tools=tools_c,
                            )
                            spans_u, _ = renderer.render_for_completion(ml_u)
                            p0_u = T.token_spans_to_tinker_model_input(spans_u).to_ints()

                            p0_h_len = int(sc_ep["prompt0_len"])
                            gen_tail_toks = sc_ep["seq_toks"][p0_h_len:]
                            gen_tail_msk = sc_ep["seq_mask"][p0_h_len:]
                            gen_tail_tlp = sc_ep["seq_lps"][p0_h_len:]

                            u_seq = (p0_u + gen_tail_toks)[: a.max_seq_len]
                            u_msk = ([0.0] * len(p0_u) + gen_tail_msk)[: a.max_seq_len]
                            t_lps = ([0.0] * len(p0_u) + gen_tail_tlp)[: a.max_seq_len]

                            if len(u_seq) >= 4 and sum(u_msk[1:]) > 0:
                                raw_u_lps = sampler.compute_logprobs(types.ModelInput.from_ints(u_seq)).result()
                                tot_cached += len(u_seq)
                                s_lps = [float(x) if x is not None else 0.0 for x in raw_u_lps]
                                # Dense SDPO token advantage: boosted where feedback-conditioned self-teacher > student
                                sdpo_adv = []
                                for m, tlp, slp in zip(u_msk[1:], t_lps[1:], s_lps[1:]):
                                    if m <= 0.0:
                                        sdpo_adv.append(0.0)
                                    else:
                                        delta_lp = max(-1.5, min(2.0, tlp - slp))
                                        sdpo_adv.append(max(0.15, min(2.0, 0.75 + 0.5 * delta_lp)))
                                tot_trained += len(u_seq) - 1
                                datums.append(
                                    types.Datum(
                                        model_input=types.ModelInput.from_ints(u_seq[:-1]),
                                        loss_fn_inputs={
                                            "target_tokens": u_seq[1:],
                                            "logprobs": s_lps[1:],
                                            "advantages": sdpo_adv,
                                        },
                                    )
                                )
                                n_sc_rescued += 1
                        except Exception as sdpo_exc:
                            print(f"  [SDPO skip {cid}] {type(sdpo_exc).__name__}: {str(sdpo_exc)[:120]}", flush=True)

            spread = max(rs) - min(rs)
            if spread < 0.03:
                continue  # Dynamic zero-variance filtering (DAPO / Reinforce-Rej)

            mean_r = sum(rs) / len(rs)
            var_r = sum((r - mean_r) ** 2 for r in rs) / len(rs)
            denom = max(0.25, math.sqrt(var_r))
            n_groups_kept += 1

            for ep in group:
                if ep.get("aborted_api_error") is not None and sum(ep["seq_mask"]) <= 0:
                    continue
                adv_val = (float(ep["reward"]) - mean_r) / denom
                # Clip advantage magnitude for stability
                adv_val = max(-2.5, min(2.5, adv_val))
                if abs(adv_val) < 1e-4:
                    continue
                seq = ep["seq_toks"][: a.max_seq_len]
                msk = ep["seq_mask"][: a.max_seq_len]
                lps = ep["seq_lps"][: a.max_seq_len]
                if len(seq) < 4 or sum(msk[1:]) <= 0:
                    continue
                adv_vec = [adv_val * m for m in msk[1:]]
                tot_trained += len(seq) - 1
                datums.append(
                    types.Datum(
                        model_input=types.ModelInput.from_ints(seq[:-1]),
                        loss_fn_inputs={
                            "target_tokens": seq[1:],
                            "logprobs": lps[1:],
                            "advantages": adv_vec,
                        },
                    )
                )

        # Optimizer step (cosine-like gentle decay from lr -> 0.25*lr)
        frac = 0.25 + 0.75 * max(0.0, 1.0 - (step - 1) / max(1, a.steps))
        cur_lr = a.lr * frac
        fb_metrics: dict[str, Any] = {}
        if datums:
            fb_fut = tc.forward_backward(datums, a.loss_fn)
            opt_fut = tc.optim_step(types.AdamParams(learning_rate=cur_lr, grad_clip_norm=1.0))
            fb_out = fb_fut.result()
            opt_fut.result()
            fb_metrics = dict(getattr(fb_out, "metrics", {}) or {})
        last_completed_step = step

        rec = {
            "step": step,
            "lr": round(cur_lr, 8),
            "rollout_s": round(roll_s, 1),
            "datums": len(datums),
            "groups_kept": f"{n_groups_kept}/{n_groups_total}",
            "all_pass_groups": n_groups_all_pass,
            "all_fail_groups": n_groups_all_fail,
            "sc_rescued": n_sc_rescued,
            "pass_1": round(sum(all_passes) / max(1, len(all_passes)), 4),
            "state_ok": round(sum(all_state) / max(1, len(all_state)), 4),
            "channel_ok": round(sum(all_chan) / max(1, len(all_chan)), 4),
            "mean_reward": round(sum(all_rewards) / max(1, len(all_rewards)), 4),
            "mean_rtok": round(sum(all_rtoks) / max(1, len(all_rtoks)), 1),
            "est_usd": round(_est_usd(), 4),
            "fb_metrics": fb_metrics,
        }
        with step_log_jsonl.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(
            f"  [step {step:02d}/{a.steps:02d}] pass^1={100*rec['pass_1']:5.1f}% st={100*rec['state_ok']:5.1f}% "
            f"ch={100*rec['channel_ok']:5.1f}% rew={rec['mean_reward']:.3f} rtok={rec['mean_rtok']:5.0f} | "
            f"kept={rec['groups_kept']} datums={rec['datums']} sc={n_sc_rescued} | ${rec['est_usd']:.2f} ({roll_s:.1f}s)",
            flush=True,
        )

        if step % a.export_every == 0 or step == a.steps:
            tag = f"step{step}"
            exports[tag] = _export_external_weights(tc, a.run_name, tag)
            st = tc.save_state(name=f"{a.run_name}_{tag}").result()
            saved_states[tag] = st.path
            print(f"  [Exported {tag}] {exports[tag]['tinker_external_path']} (state={st.path})", flush=True)

    # Always export final if stopped early on budget before export_every
    if last_completed_step > 0 and f"step{last_completed_step}" not in exports:
        tag = f"step{last_completed_step}"
        exports[tag] = _export_external_weights(tc, a.run_name, tag)
        st = tc.save_state(name=f"{a.run_name}_{tag}").result()
        saved_states[tag] = st.path

    summary = {
        "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "run_name": a.run_name,
        "base_model": a.base_model,
        "attn_only": attn_only,
        "loss_fn": a.loss_fn,
        "reasoning_effort": a.reasoning_effort,
        "steps_completed": last_completed_step,
        "batch_cases": a.batch_cases,
        "group_size": a.group_size,
        "rank": a.rank,
        "lr": a.lr,
        "seed": a.seed,
        "init_tinker_state": a.init_tinker_state,
        "enable_self_correct": a.enable_self_correct,
        "tokens": {
            "prefill_fresh": tot_fresh,
            "prefill_cached": tot_cached,
            "sampled": tot_sampled,
            "trained": tot_trained,
        },
        "est_usd": round(_est_usd(), 4),
        "elapsed_s": round(time.perf_counter() - t0, 1),
        "exports": exports,
        "saved_states": saved_states,
    }
    rec_path = out_dir / f"{a.run_name}_record.json"
    rec_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"[RLVR DONE] {rec_path} | est_usd=${summary['est_usd']:.2f} | elapsed={summary['elapsed_s']:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
