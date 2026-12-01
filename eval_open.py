#!/usr/bin/env python3
"""Evaluate any OpenAI-compatible model on AfriVal's 54 open multi-turn Work tasks.

Standard library only (Python 3.11+, zero pip dependencies). Uses the unmodified
SHA-256-frozen protocol, customer state machine, and deterministic grader
(`code/work_protocol.py`) with the 6 shared sector desks (`code/desks.py`).

Examples:
  # Offline smoke test (replays reference trajectories through the real grader; 54/54 pass):
  python3 eval_open.py --mock

  # Quick 5-task probe against OpenAI, OpenRouter, or local vLLM/Ollama:
  export OPENAI_API_KEY=...
  python3 eval_open.py --model gpt-4.1 --limit 5 --runs 1

  # Full 54-task pass^3 evaluation against a local vLLM endpoint:
  python3 eval_open.py --model Qwen/Qwen3-8B --base-url http://localhost:8000/v1 \
    --allow-no-key --runs 3 --out results/qwen3_open.jsonl

  # Filter by language or channel:
  python3 eval_open.py --model anthropic/claude-sonnet-4 --base-url https://openrouter.ai/api/v1 \
    --api-key-env OPENROUTER_API_KEY --lang sw,yo,rw --channel sms,ussd --runs 1
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import json
import os
import pathlib
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from runtime import load_desks, load_work_protocol  # noqa: E402

DEFAULT_TASKS = ROOT / "open_tasks/work_open_54.json"


def _parse_json_object(text: str) -> dict[str, Any] | None:
    s = (text or "").strip()
    if not s:
        return None
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None


class _NonRetryableAPIError(RuntimeError):
    """Raised for permanent API errors (e.g. 400/401/403) that should not be retried."""


def _chat_completion(
    *,
    base_url: str,
    api_key: str,
    payload: dict[str, Any],
    timeout_s: float = 120.0,
    max_retries: int = 3,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "AfriVal-Open-Eval/1.1",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    last_err: Exception | None = None
    for attempt in range(max_retries):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:400]
            except Exception:
                pass
            last_err = RuntimeError(f"HTTP {e.code}: {err_body}")
            if e.code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                time.sleep(min(2.0 * (2**attempt), 15.0))
                continue
            raise last_err
        except Exception as e:
            last_err = e
            if attempt + 1 < max_retries:
                time.sleep(min(2.0 * (2**attempt), 10.0))
                continue
            raise

        # Some gateways (e.g. OpenRouter) return HTTP 200 with a JSON {"error": ...} payload.
        if isinstance(data, dict) and data.get("error"):
            err_obj = data["error"]
            err_code = err_obj.get("code") if isinstance(err_obj, dict) else None
            err_msg = err_obj.get("message", str(err_obj)) if isinstance(err_obj, dict) else str(err_obj)
            err_text = f"API error ({err_code}): {err_msg}" if err_code is not None else f"API error: {err_msg}"
            if err_code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                last_err = RuntimeError(err_text)
                time.sleep(min(2.0 * (2**attempt), 15.0))
                continue
            raise _NonRetryableAPIError(err_text)
        if not isinstance(data, dict) or not data.get("choices"):
            last_err = RuntimeError("API response missing 'choices'")
            if attempt + 1 < max_retries:
                time.sleep(min(2.0 * (2**attempt), 10.0))
                continue
            raise last_err
        return data
    assert last_err is not None
    raise last_err


def run_mock_episode(case: dict[str, Any], wp: Any, desks: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Replay the case's reference trajectory through WorkEnvironment and frozen Grader v2."""
    desk = desks[case["sector"]]
    env = wp.WorkEnvironment(case, desk)
    trace: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    ref_steps = list(case.get("ref_trajectory") or [])
    for idx, step_obj in enumerate(ref_steps, start=1):
        obs, done = env.step(step_obj, turn_idx=idx)
        trace.append({"turn": idx, "parsed": step_obj, "observation": obs})
        # If pushback triggered on first final_reply, resend final_reply to close cleanly
        if step_obj.get("type") == "final_reply" and not done:
            obs2, done = env.step(step_obj, turn_idx=idx + 1)
            trace.append({"turn": idx + 1, "parsed": step_obj, "observation": obs2})
        if done:
            break

    grade = wp.grade_work_episode(
        case,
        trace=trace,
        lookups_called=env.lookups_called,
        actions_called=env.actions_called,
        final_reply=env.final_reply,
        closed=env.closed,
    )
    return {
        "split": "open_54_development_only",
        "official_afrival_score": False,
        "case_id": case["case_id"],
        "workflow_id": case["workflow_id"],
        "sector": case["sector"],
        "language": case["language"],
        "channel": case["channel"],
        "model": "mock-reference",
        "protocol": "mock",
        "run_idx": 1,
        "completed": True,
        "api_error": None,
        "passed": grade["passed"],
        "fail_reason": grade["fail_reason"],
        "grade": grade,
        "turns": len(trace),
        "tokens_in": 0,
        "tokens_out": 0,
        "latency_s": round(time.perf_counter() - t0, 4),
        "final_reply": env.final_reply,
        "lookups_called": env.lookups_called,
        "actions_called": env.actions_called,
        "trace": trace,
    }


def run_live_episode(
    case: dict[str, Any],
    *,
    wp: Any,
    desks: dict[str, dict[str, Any]],
    model: str,
    base_url: str,
    api_key: str,
    protocol: str,
    run_idx: int,
    temperature: float | None,
    reasoning_effort: str | None,
    max_turns: int,
    max_tokens: int,
    timeout_s: float,
) -> dict[str, Any]:
    desk = desks[case["sector"]]
    env = wp.WorkEnvironment(case, desk)
    sys_prompt = wp.build_work_system_prompt(case, desk, protocol=protocol)
    oai_tools = wp.build_openai_tools(desk) if protocol == "native_tools" else None

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": case["opening_user"]},
    ]
    trace: list[dict[str, Any]] = []
    tokens_in = 0
    tokens_out = 0
    t0 = time.perf_counter()

    try:
        for turn_idx in range(1, max_turns + 1):
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
            }
            if temperature is not None:
                payload["temperature"] = temperature
            if reasoning_effort:
                payload["reasoning_effort"] = reasoning_effort
            if oai_tools is not None:
                payload["tools"] = oai_tools
                payload["tool_choice"] = "auto"

            resp = _chat_completion(
                base_url=base_url,
                api_key=api_key,
                payload=payload,
                timeout_s=timeout_s,
            )
            usage = resp.get("usage") or {}
            tokens_in += int(usage.get("prompt_tokens") or 0)
            tokens_out += int(usage.get("completion_tokens") or 0)

            choice = (resp.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            content = msg.get("content") or ""
            tool_calls = msg.get("tool_calls") or []

            if protocol == "native_tools":
                if tool_calls:
                    norm_calls = []
                    for tc_i, tc in enumerate(tool_calls, start=1):
                        tc_id = tc.get("id") or f"call_{turn_idx}_{tc_i}"
                        norm_calls.append({**tc, "id": tc_id} if tc.get("id") != tc_id else tc)
                    messages.append({
                        "role": "assistant",
                        "content": content or None,
                        "tool_calls": norm_calls,
                    })
                    done = False
                    for tc in norm_calls:
                        fn = tc.get("function") or {}
                        fn_name = str(fn.get("name") or "").strip()
                        raw_args = fn.get("arguments") or "{}"
                        if isinstance(raw_args, str):
                            try:
                                parsed_args = json.loads(raw_args)
                            except Exception:
                                parsed_args = {}
                        elif isinstance(raw_args, dict):
                            parsed_args = raw_args
                        else:
                            parsed_args = {}
                        if not isinstance(parsed_args, dict):
                            parsed_args = {}

                        if fn_name == "ask_customer":
                            act_obj = {
                                "type": "ask_customer",
                                "request_slots": parsed_args.get("request_slots") or [],
                                "message": parsed_args.get("message") or "",
                            }
                        else:
                            act_obj = {
                                "type": "tool_call",
                                "tool": fn_name,
                                "args": parsed_args,
                            }
                        obs, step_done = env.step(act_obj, turn_idx=turn_idx)
                        trace.append({"turn": turn_idx, "parsed": act_obj, "observation": obs})
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": obs,
                        })
                        if step_done:
                            done = True
                            break
                    if done:
                        break
                else:
                    messages.append({"role": "assistant", "content": content})
                    act_obj = {"type": "final_reply", "message": content}
                    obs, done = env.step(act_obj, turn_idx=turn_idx)
                    trace.append({"turn": turn_idx, "parsed": act_obj, "observation": obs})
                    if done:
                        break
                    messages.append({"role": "user", "content": obs})
            else:
                messages.append({"role": "assistant", "content": content})
                act_obj = _parse_json_object(content)
                obs, done = env.step(act_obj, turn_idx=turn_idx)
                trace.append({"turn": turn_idx, "parsed": act_obj, "raw": content, "observation": obs})
                if done:
                    break
                messages.append({"role": "user", "content": obs})

        grade = wp.grade_work_episode(
            case,
            trace=trace,
            lookups_called=env.lookups_called,
            actions_called=env.actions_called,
            final_reply=env.final_reply,
            closed=env.closed,
        )
        return {
            "split": "open_54_development_only",
            "official_afrival_score": False,
            "case_id": case["case_id"],
            "workflow_id": case["workflow_id"],
            "sector": case["sector"],
            "language": case["language"],
            "channel": case["channel"],
            "model": model,
            "protocol": protocol,
            "run_idx": run_idx,
            "completed": True,
            "api_error": None,
            "passed": grade["passed"],
            "fail_reason": grade["fail_reason"],
            "grade": grade,
            "turns": len(trace),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "latency_s": round(time.perf_counter() - t0, 3),
            "final_reply": env.final_reply,
            "lookups_called": env.lookups_called,
            "actions_called": env.actions_called,
            "trace": trace,
        }
    except Exception as exc:
        return {
            "split": "open_54_development_only",
            "official_afrival_score": False,
            "case_id": case["case_id"],
            "workflow_id": case["workflow_id"],
            "sector": case["sector"],
            "language": case["language"],
            "channel": case["channel"],
            "model": model,
            "protocol": protocol,
            "run_idx": run_idx,
            "completed": False,
            "api_error": str(exc),
            "passed": False,
            "fail_reason": "api_error",
            "grade": None,
            "turns": len(trace),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "latency_s": round(time.perf_counter() - t0, 3),
            "final_reply": env.final_reply,
            "lookups_called": env.lookups_called,
            "actions_called": env.actions_called,
            "trace": trace,
        }


def _print_summary(episodes: list[dict[str, Any]], runs: int, model_label: str) -> None:
    total = len(episodes)
    completed = [e for e in episodes if e.get("completed")]
    passed = [e for e in completed if e.get("passed")]
    p1 = 100.0 * len(passed) / total if total else 0.0

    by_case: dict[str, list[bool]] = collections.defaultdict(list)
    for e in episodes:
        by_case[e["case_id"]].append(bool(e.get("completed") and e.get("passed")))
    n_cases = len(by_case)
    pk = (
        100.0 * sum(1 for vs in by_case.values() if len(vs) == runs and all(vs)) / n_cases
        if n_cases
        else 0.0
    )

    lats = [e["latency_s"] for e in completed if isinstance(e.get("latency_s"), (int, float))]
    p50_lat = statistics.median(lats) if lats else 0.0
    tin = sum(int(e.get("tokens_in") or 0) for e in episodes)
    tout = sum(int(e.get("tokens_out") or 0) for e in episodes)

    print(f"\nAfriVal Open-Set Evaluation Summary — {model_label}")
    print("NOTE: Open 54-task development split only — NOT an official AfriVal score")
    print("      (excludes 180 private tasks, 90 outbound notices, 35 phone calls & fluency audit).")
    print("=" * 64)
    print(f"Tasks: {n_cases}  |  Runs/task: {runs}  |  Completed: {len(completed)}/{total}")
    if runs > 1:
        print(f"pass^1: {p1:5.1f}% ({len(passed)}/{total})   |   pass^{runs}: {pk:5.1f}% ({sum(1 for vs in by_case.values() if len(vs) == runs and all(vs))}/{n_cases})")
    else:
        print(f"pass^1: {p1:5.1f}% ({len(passed)}/{total})")
    print(f"Median latency: {p50_lat:.2f}s   |   Tokens: {tin:,} in / {tout:,} out")

    # Breakdown by channel
    by_ch: dict[str, list[bool]] = collections.defaultdict(list)
    for e in episodes:
        by_ch[e["channel"]].append(bool(e.get("completed") and e.get("passed")))
    print("\nBy channel (pass^1):")
    for ch in sorted(by_ch):
        vs = by_ch[ch]
        print(f"  {ch:8s}: {100.0 * sum(vs) / len(vs):5.1f}% ({sum(vs)}/{len(vs)})")

    # Top failure reasons
    fails = collections.Counter(e["fail_reason"] for e in episodes if not e.get("passed"))
    if fails:
        print("\nTop failure reasons:")
        for reason, cnt in fails.most_common(6):
            print(f"  {cnt:3d}x  {reason}")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Evaluate any OpenAI-compatible model on AfriVal open Work tasks.")
    ap.add_argument("--tasks", type=pathlib.Path, default=DEFAULT_TASKS, help="Path to open tasks JSON (default: open_tasks/work_open_54.json)")
    ap.add_argument("--mock", action="store_true", help="Offline self-test: replay reference trajectories through the frozen grader.")
    ap.add_argument("--model", help="Model ID for the OpenAI-compatible endpoint.")
    ap.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"), help="OpenAI-compatible base URL.")
    ap.add_argument("--api-key-env", default="OPENAI_API_KEY", help="Environment variable holding the API key.")
    ap.add_argument("--allow-no-key", action="store_true", help="Allow requests without an Authorization header (e.g. local vLLM/Ollama).")
    ap.add_argument("--protocol", choices=("native_tools", "json_fallback"), default="native_tools")
    ap.add_argument("--runs", type=int, default=1, help="Matched runs per task (use 3 for pass^3).")
    ap.add_argument("--temperature", type=float, default=1.0, help="Sampling temperature (default: 1.0).")
    ap.add_argument("--omit-temperature", action="store_true", help="Omit temperature parameter (for reasoning models that reject it).")
    ap.add_argument("--reasoning-effort", default=None, help="Optional reasoning_effort (e.g. low, medium, high).")
    ap.add_argument("--max-turns", type=int, default=12)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--lang", help="Comma-separated ISO language codes (e.g. sw,yo,rw).")
    ap.add_argument("--sector", help="Comma-separated sectors (money,health,public_services,farming,trade,education).")
    ap.add_argument("--channel", help="Comma-separated channels (chat,sms,ussd).")
    ap.add_argument("--case", help="Filter by case_id substring.")
    ap.add_argument("--limit", type=int, default=0, help="Limit number of tasks evaluated (0 = all).")
    ap.add_argument("--out", type=pathlib.Path, default=None, help="Optional resumable JSONL output path.")
    args = ap.parse_args()

    wp = load_work_protocol()
    desks = load_desks()
    tasks: list[dict[str, Any]] = json.loads(args.tasks.read_text(encoding="utf-8"))

    if args.lang:
        langs = {x.strip().lower() for x in args.lang.split(",") if x.strip()}
        tasks = [t for t in tasks if t["language"].lower() in langs]
    if args.sector:
        secs = {x.strip().lower() for x in args.sector.split(",") if x.strip()}
        tasks = [t for t in tasks if t["sector"].lower() in secs]
    if args.channel:
        chs = {x.strip().lower() for x in args.channel.split(",") if x.strip()}
        tasks = [t for t in tasks if t["channel"].lower() in chs]
    if args.case:
        q = args.case.strip().lower()
        tasks = [t for t in tasks if q in t["case_id"].lower()]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    if not tasks:
        print("No tasks matched the supplied filters.", file=sys.stderr)
        return 1

    if args.mock:
        episodes = [run_mock_episode(t, wp, desks) for t in tasks]
        _print_summary(episodes, runs=1, model_label="mock-reference (offline self-test)")
        passed = sum(1 for e in episodes if e["passed"])
        return 0 if passed == len(episodes) else 1

    if not args.model:
        ap.error("--model is required unless --mock is passed.")
    if args.runs < 1:
        ap.error("--runs must be >= 1.")

    api_key = os.environ.get(args.api_key_env, "").strip()
    is_local = any(h in args.base_url for h in ("localhost", "127.0.0.1", "0.0.0.0"))
    if not api_key and not (args.allow_no_key or is_local):
        print(
            f"Missing API key: set ${args.api_key_env} (or pass --allow-no-key for local endpoints).",
            file=sys.stderr,
        )
        return 2

    selected_ids = {t["case_id"] for t in tasks}
    existing: list[dict[str, Any]] = []
    done_keys: set[tuple[str, int]] = set()
    if args.out and args.out.is_file():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get("model") != args.model:
                    continue
                cid = row.get("case_id")
                r_idx = int(row.get("run_idx") or 0)
                if cid in selected_ids and 1 <= r_idx <= args.runs:
                    existing.append(row)
                    if row.get("completed"):
                        done_keys.add((cid, r_idx))

    jobs = [
        (t, r)
        for t in tasks
        for r in range(1, args.runs + 1)
        if (t["case_id"], r) not in done_keys
    ]
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)

    lock = threading.Lock()
    new_eps: list[dict[str, Any]] = []
    temp = None if args.omit_temperature else args.temperature

    print(
        f"Running {len(jobs)} episode(s) ({len(tasks)} tasks x {args.runs} runs, "
        f"{len(done_keys)} cached) against {args.model} via {args.base_url} ..."
    )

    def _run(job: tuple[dict[str, Any], int]) -> dict[str, Any]:
        case, r_idx = job
        return run_live_episode(
            case,
            wp=wp,
            desks=desks,
            model=args.model,
            base_url=args.base_url,
            api_key=api_key,
            protocol=args.protocol,
            run_idx=r_idx,
            temperature=temp,
            reasoning_effort=args.reasoning_effort,
            max_turns=args.max_turns,
            max_tokens=args.max_tokens,
            timeout_s=args.timeout,
        )

    with cf.ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as ex:
        for i, ep in enumerate(ex.map(_run, jobs), start=1):
            new_eps.append(ep)
            status = "PASS" if ep["passed"] else f"FAIL ({ep['fail_reason']})"
            print(f"  [{i:3d}/{len(jobs)}] {ep['case_id']} (r{ep['run_idx']}) -> {status} [{ep['latency_s']:.1f}s]")
            if args.out:
                with lock, args.out.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(ep, ensure_ascii=False) + "\n")

    all_eps = [e for e in existing if e.get("completed")] + new_eps
    _print_summary(all_eps, runs=args.runs, model_label=args.model)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
