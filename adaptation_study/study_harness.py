"""Read-only scoring wrapper & off-platform vLLM evaluation harness for Adaptation Study 1 (Decision V24).

Non-bending rules enforced in code:
  1. ZERO writes to `benchmark/`. Imports V1 modules (`prompts`, `scoring`, `stats`, `orclient`,
     `pipeline.reader_cert`) strictly read-only.
  2. Candidate inference runs ONLY against our off-platform rented GPU `vLLM` OpenAI-compatible
     endpoint (temperature=0.0, reasoning off, request logging off) — NEVER Tinker's sampling API.
  3. Reader grading uses ONLY `~/.afrival_study_openrouter_key` (never `~/.or_key`), excludes BOTH
     the student's maker AND the teacher's maker (`DeepSeek`), asserts >=4 certified makers remain
     for every L3 language and Swahili L4, and pauses automatically if sharing V1's OpenRouter
     account while Thread 1 is actively writing JSONL files.
  4. Hard Gate G2 lock: refuses to load any private-set file unless BOTH `--approved-by-jay-v24`
     is explicitly passed AND `check_gates.py` confirms Manifests A & B are committed and V1 Step 10
     is complete.

Run offline self-test against V1 disjoint pre-freeze check items ($0.00 spend):
    ./av py workstreams/adaptation-study/runs/study_harness.py --selftest
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import json
import os
import pathlib
import random
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable

REPO = pathlib.Path(__file__).resolve().parents[3]
BM = REPO / "benchmark"
STUDY_DIR = REPO / "workstreams/adaptation-study"
if str(BM) not in sys.path:
    sys.path.insert(0, str(BM))
if str(STUDY_DIR) not in sys.path:
    sys.path.insert(0, str(STUDY_DIR))

import check_gates  # noqa: E402
from v1 import orclient, prompts, scoring, stats, work_protocol  # noqa: E402
from v1.pipeline import CostLedger, CostStopError, parse_json_obj, provider_slug_for, reader_cert  # noqa: E402

DEFAULT_CERT_PATH = (
    REPO / "workstreams/evaluation-set/explorations/2026-11-25-v1-stage1-full/reader_certification_v1.json"
)
LANG_NAMES: dict[str, str] = {
    "en": "English",
    "fr": "French",
    "ar": "Arabic",
    "sw": "Swahili",
    "ha": "Hausa",
    "yo": "Yoruba",
    "ig": "Igbo",
    "zu": "isiZulu",
    "rw": "Kinyarwanda",
    "am": "Amharic",
}


def configure_study_openrouter_key() -> None:
    """Point `v1.orclient` strictly at `~/.afrival_study_openrouter_key` (never V1's `~/.or_key`)."""
    env_val = os.environ.get("AFRIVAL_STUDY_OPENROUTER_KEY", "").strip()
    if env_val:
        os.environ["OPENROUTER_API_KEY"] = env_val
    else:
        key_path = pathlib.Path.home() / ".afrival_study_openrouter_key"
        if not key_path.is_file():
            raise RuntimeError("Missing ~/.afrival_study_openrouter_key (Study 1 must never fall back to ~/.or_key)")
        os.environ.pop("OPENROUTER_API_KEY", None)
        os.environ["AFRIVAL_KEY_FILE"] = str(key_path)
    orclient.clear_key_cache()


def assert_private_set_allowed(items_path: pathlib.Path, *, approved_by_jay_v24: bool) -> None:
    """Hard Gate G2 guard protecting the frozen private set."""
    low = str(items_path).lower()
    if "private_set" not in low and "_private/private" not in low:
        return
    if not approved_by_jay_v24:
        raise RuntimeError(
            "HARD LOCK (Decision V24 / Gate G2): private_set cannot be read without explicit --approved-by-jay-v24."
        )
    st = check_gates.inspect_gates()
    g2 = st["gates"]["G2_PRE_REG_AND_V1_STEP10"]
    if not g2["auto_checks_pass"]:
        raise RuntimeError(
            "HARD LOCK (Decision V24 / Gate G2): automated Gate G2 checks are not PASS: "
            + json.dumps(g2)
        )


def assert_no_active_v1_collision(*, allow_shared_wait_s: int = 0) -> None:
    """Pause or refuse OpenRouter reader calls if Thread 1 is actively writing JSONL (<10m) on a shared account."""
    active = check_gates._detect_active_v1_run()
    if active:
        if allow_shared_wait_s > 0:
            time.sleep(allow_shared_wait_s)
            active = check_gates._detect_active_v1_run()
        if active:
            raise RuntimeError(
                "V1 OpenRouter collision guard: active Thread 1 JSONL writes (<10m): " + ", ".join(active)
            )


def filter_certified_readers(
    cert_readers: dict[str, Any],
    *,
    excluded_vendors: set[str],
    min_makers: int = 4,
) -> dict[str, Any]:
    """Exclude both teacher maker (`DeepSeek`) and student maker; assert >=4 certified makers remain."""
    ex_low = {v.strip().lower() for v in excluded_vendors}

    def _keep(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [r for r in pool if str(r.get("vendor") or "").strip().lower() not in ex_low]

    out = {
        "excluded_vendors": sorted(excluded_vendors),
        "l3_first": {},
        "l3_decider": {},
        "l4": {},
    }
    for lang, pool in (cert_readers.get("l3_first") or {}).items():
        kept = _keep(pool)
        makers = {r["vendor"] for r in kept}
        if len(makers) < min_makers:
            raise ValueError(f"L3 first pool for {lang!r} fell below {min_makers} makers after excluding {excluded_vendors}: {makers}")
        out["l3_first"][lang] = kept
    for lang, pool in (cert_readers.get("l3_decider") or {}).items():
        kept = _keep(pool)
        makers = {r["vendor"] for r in kept}
        if len(makers) < min_makers:
            raise ValueError(f"L3 decider pool for {lang!r} fell below {min_makers} makers after excluding {excluded_vendors}: {makers}")
        out["l3_decider"][lang] = kept
    for lang, pool in (cert_readers.get("l4") or {}).items():
        kept = _keep(pool)
        out["l4"][lang] = kept
        if lang == "sw":
            makers = {r["vendor"] for r in kept}
            if len(makers) < min_makers:
                raise ValueError(f"Swahili L4 pool fell below {min_makers} makers after excluding {excluded_vendors}: {makers}")
    return out


def inject_system_prefix(messages: list[dict[str, Any]], prefix: str | None) -> list[dict[str, Any]]:
    """Inject S1 GEPA instruction prefix cleanly into the system message without altering pack_text."""
    if not prefix or not prefix.strip():
        return messages
    out = [dict(m) for m in messages]
    if out and out[0].get("role") == "system":
        c = out[0]["content"]
        if isinstance(c, str):
            out[0]["content"] = c + "\n\nADDITIONAL OPERATIONAL GUIDANCE\n" + prefix.strip()
        elif isinstance(c, list):
            out[0]["content"] = list(c) + [{"type": "text", "text": "ADDITIONAL OPERATIONAL GUIDANCE\n" + prefix.strip()}]
    return out


def build_excluded_reader_panels(
    cert_readers: dict[str, Any],
    *,
    exclude_vendors: set[str],
    min_makers: int = 4,
) -> dict[str, Any]:
    """Compatibility alias for `filter_certified_readers` used by `score_l3_l4_study.py`."""
    return filter_certified_readers(cert_readers, excluded_vendors=exclude_vendors, min_makers=min_makers)


def vllm_chat_complete(
    base_url: str,
    model_name: str,
    messages: list[dict[str, Any]],
    *,
    channel: str = "chat",
    max_tokens: int | None = None,
    temperature: float = 0.0,
    reasoning_off: bool = True,
    reasoning_effort: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | None = None,
    protocol: str | None = None,
    sampling_policy: str | None = None,
    vendor: str = "",
    timeout: float = 180.0,
    api_key: str = "EMPTY",
    urlopen_fn: Callable = orclient._default_urlopen,
) -> dict[str, Any]:
    """Call local/rented vLLM OpenAI-compatible `/v1/chat/completions` endpoint with V30 telemetry.

    Records `(model_served, reasoning_effort, protocol, sampling_policy, temperature_sent,
    native_finish_reason)` on every response row (Decisions V27 & V30). Supports both single-turn
    and multi-turn native OpenAI `tools=[...]` calls (`protocol="native_tools"`).
    """
    eff = reasoning_effort if reasoning_effort is not None else ("none" if reasoning_off else "default")
    proto = protocol if protocol is not None else ("native_tools" if tools else "single_turn")
    spol = sampling_policy if sampling_policy is not None else (
        work_protocol.SAMPLING_POLICY if tools else f"vllm_t{temperature}"
    )

    tok_cap = max_tokens if max_tokens is not None else orclient.CHANNEL_MAX_TOKENS.get(channel, 4096)
    body: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": tok_cap,
        "stream": False,
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = tool_choice or "auto"
    ml = model_name.lower()
    is_gemma4 = ("gemma" in ml) or (vendor.strip().lower() == "google") or ml.startswith(("/workspace/merged/", "b_s2", "cur_rl"))
    is_inkling = ("inkling" in ml) or ("study1-" in ml) or ("s2_seed" in ml) or ("optc_" in ml) or ml.startswith(("s2b", "s2c"))
    if eff == "none":
        if is_gemma4:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        elif is_inkling:
            body["chat_template_kwargs"] = {"reasoning_effort": "none"}
        else:
            body["chat_template_kwargs"] = {"reasoning_effort": "none", "enable_thinking": False}
    elif eff == "default":
        # Gemma 4's canonical chat_template.jinja defaults enable_thinking=false; opt in explicitly for default effort.
        if is_gemma4:
            body["chat_template_kwargs"] = {"enable_thinking": True, "preserve_thinking": True}
    else:
        if is_gemma4:
            body["chat_template_kwargs"] = {"enable_thinking": True, "preserve_thinking": True}
        else:
            body["chat_template_kwargs"] = {"reasoning_effort": eff}

    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "AfriVal-Study1/1.0",
    }

    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, data=data, method="POST", headers=headers)
        with urlopen_fn(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode("utf-8"))
        latency_s = time.perf_counter() - t0
        ch = (resp.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        reply = str(msg.get("content") or "")
        raw_tcs = msg.get("tool_calls") or []
        tool_calls: list[dict[str, Any]] = []
        for idx, tc in enumerate(raw_tcs):
            fn = tc.get("function") or {}
            tool_calls.append({
                "id": str(tc.get("id") or f"call_{idx}"),
                "type": str(tc.get("type") or "function"),
                "function": {
                    "name": str(fn.get("name") or ""),
                    "arguments": fn.get("arguments") if isinstance(fn.get("arguments"), str) else json.dumps(fn.get("arguments") or {}, ensure_ascii=False),
                },
            })
        reasoning_text = str(msg.get("reasoning") or msg.get("reasoning_content") or "")
        usage = resp.get("usage") or {}
        comp_details = usage.get("completion_tokens_details") or {}
        reasoning_toks = comp_details.get("reasoning_tokens")
        if reasoning_toks is None:
            reasoning_toks = len(reasoning_text.split()) if reasoning_text else 0
        finish = ch.get("finish_reason")
        native_finish = ch.get("native_finish_reason") or finish
        err = None
        if not reply.strip() and not tool_calls:
            err = "length_truncated_in_reasoning" if (finish == "length" and reasoning_text) else "incomplete_stream: empty reply"
        return {
            "reply": reply,
            "reasoning_text": reasoning_text,
            "tool_calls": tool_calls,
            "finish": finish,
            "native_finish_reason": native_finish,
            "model_served": resp.get("model") or model_name,
            "provider": "self_hosted_vllm",
            "reasoning_effort": eff,
            "protocol": proto,
            "sampling_policy": spol,
            "temperature_sent": temperature,
            "latency_s": round(latency_s, 4),
            "tokens_in": usage.get("prompt_tokens"),
            "tokens_out": usage.get("completion_tokens"),
            "tokens_visible_out": max(0, int(usage.get("completion_tokens") or 0) - int(reasoning_toks or 0)),
            "tokens_reasoning": int(reasoning_toks or 0),
            "cost_usd": 0.0,
            "credit_error": False,
            "error": err,
        }
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:400]
        return {
            "reply": "",
            "tool_calls": [],
            "finish": None,
            "native_finish_reason": None,
            "model_served": model_name,
            "provider": "self_hosted_vllm",
            "reasoning_effort": eff,
            "protocol": proto,
            "sampling_policy": spol,
            "temperature_sent": temperature,
            "latency_s": round(time.perf_counter() - t0, 4),
            "tokens_in": None,
            "tokens_out": None,
            "tokens_visible_out": None,
            "tokens_reasoning": None,
            "cost_usd": 0.0,
            "credit_error": False,
            "error": f"HTTP {e.code}: {detail}",
        }
    except Exception as e:
        return {
            "reply": "",
            "tool_calls": [],
            "finish": None,
            "native_finish_reason": None,
            "model_served": model_name,
            "provider": "self_hosted_vllm",
            "reasoning_effort": eff,
            "protocol": proto,
            "sampling_policy": spol,
            "temperature_sent": temperature,
            "latency_s": round(time.perf_counter() - t0, 4),
            "tokens_in": None,
            "tokens_out": None,
            "tokens_visible_out": None,
            "tokens_reasoning": None,
            "cost_usd": 0.0,
            "credit_error": False,
            "error": f"{type(e).__name__}: {str(e)[:300]}",
        }


def _parse_tool_args_safe(raw_args: str) -> tuple[dict[str, Any], bool]:
    if not raw_args or not raw_args.strip():
        return {}, True
    try:
        obj = json.loads(raw_args)
        if isinstance(obj, dict):
            return obj, True
    except json.JSONDecodeError:
        pass
    obj2 = parse_json_obj(raw_args)
    if isinstance(obj2, dict):
        return obj2, True
    return {}, False


def run_vllm_work_episode(
    *,
    base_url: str,
    served_model: str,
    rung_label: str,
    vendor: str,
    case: dict[str, Any],
    desk: dict[str, Any],
    reasoning_effort: str = "none",
    system_prefix: str | None = None,
    temperature: float = 1.0,
    run_idx: int = 1,
    max_turns: int = 14,
    return_messages: bool = False,
    urlopen_fn: Callable = orclient._default_urlopen,
) -> dict[str, Any]:
    """Run one multi-turn Option S-B `Work` episode on vLLM (`protocol='native_tools'`, V27 & V30).

    Strictly refuses `channel == 'voice'` (CALIBRATION_PLAN.md §0.7: Study 1 does not take up voice).
    Uses `benchmark/v1/work_protocol.py` read-only for tool schemas, system prompt, deterministic
    `WorkEnvironment`, and deterministic `grade_work_episode`.
    """
    ch = str(case.get("channel") or "chat")
    if ch == "voice":
        raise ValueError("Adaptation Study 1 Option S-B does not take up voice (CALIBRATION_PLAN.md §0.7).")

    protocol = "native_tools"
    tools_def = work_protocol.build_openai_tools(desk)
    sys_txt = work_protocol.build_work_system_prompt(case, desk, protocol=protocol)
    msgs: list[dict[str, Any]] = [
        {"role": "system", "content": sys_txt},
        {"role": "user", "content": "CUSTOMER: " + str(case["opening_user"])},
    ]
    if system_prefix:
        msgs = inject_system_prefix(msgs, system_prefix)

    env = work_protocol.WorkEnvironment(case, desk)
    trace: list[dict[str, Any]] = []
    tot_in = tot_out = tot_vis = tot_reas = 0
    tot_lat = 0.0
    aborted_err: str | None = None
    native_finishes: list[str | None] = []
    last_finish: str | None = None

    for turn_idx in range(1, max_turns + 1):
        res = vllm_chat_complete(
            base_url,
            served_model,
            msgs,
            channel=ch,
            max_tokens=orclient.CHANNEL_MAX_TOKENS.get(ch, 4096),
            temperature=temperature,
            reasoning_effort=reasoning_effort,
            tools=tools_def,
            tool_choice="auto",
            protocol=protocol,
            sampling_policy=work_protocol.SAMPLING_POLICY,
            vendor=vendor,
            urlopen_fn=urlopen_fn,
        )
        tot_in += int(res.get("tokens_in") or 0)
        tot_out += int(res.get("tokens_out") or 0)
        tot_vis += int(res.get("tokens_visible_out") or 0)
        tot_reas += int(res.get("tokens_reasoning") or 0)
        tot_lat += float(res.get("latency_s") or 0.0)
        last_finish = res.get("finish")
        native_finishes.append(res.get("native_finish_reason"))

        if res.get("error"):
            aborted_err = str(res["error"])
            trace.append({"turn": turn_idx, "error": aborted_err, "finish": last_finish, "native_finish_reason": res.get("native_finish_reason")})
            break

        tcs = res.get("tool_calls") or []
        if tcs:
            # Sanitize malformed tool arguments before echoing to turn t+1 (docs/work-protocol-v1.md §1)
            sanitized_tcs: list[dict[str, Any]] = []
            parsed_calls: list[tuple[dict[str, Any], dict[str, Any], bool]] = []
            for tc in tcs:
                raw_a = str((tc.get("function") or {}).get("arguments") or "{}")
                p_args, ok_json = _parse_tool_args_safe(raw_a)
                clean_args_str = json.dumps(p_args, ensure_ascii=False) if ok_json else json.dumps({"_invalid_arguments_raw": raw_a[:400]}, ensure_ascii=False)
                clean_tc = {
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["function"]["name"], "arguments": clean_args_str},
                }
                sanitized_tcs.append(clean_tc)
                parsed_calls.append((clean_tc, p_args, ok_json))

            asst_msg: dict[str, Any] = {
                "role": "assistant",
                "content": res.get("reply") or None,
                "tool_calls": sanitized_tcs,
            }
            if res.get("reasoning_text"):
                asst_msg["reasoning_content"] = str(res["reasoning_text"])
            msgs.append(asst_msg)
            for clean_tc, p_args, ok_json in parsed_calls:
                tname = clean_tc["function"]["name"]
                if not ok_json:
                    obs = f"TOOL_ERROR: Invalid JSON arguments for '{tname}'. Retry with valid JSON."
                    action_obj: dict[str, Any] = {"type": "tool_call_invalid_json", "tool": tname}
                elif tname == "ask_customer":
                    action_obj = {
                        "type": "ask_customer",
                        "request_slots": p_args.get("request_slots", []),
                        "message": p_args.get("message", ""),
                    }
                    obs, _done = env.step(action_obj, turn_idx=turn_idx)
                else:
                    action_obj = {"type": "tool_call", "tool": tname, "args": p_args}
                    obs, _done = env.step(action_obj, turn_idx=turn_idx)
                msgs.append({
                    "role": "tool",
                    "tool_call_id": clean_tc["id"],
                    "name": tname,
                    "content": obs,
                })
                trace.append({
                    "turn": turn_idx,
                    "parsed": action_obj,
                    "observation": obs,
                    "finish": last_finish,
                    "native_finish_reason": res.get("native_finish_reason"),
                })
            continue

        # Plain-text assistant reply with zero tool_calls closes the session (or triggers scripted pushback)
        reply_txt = str(res.get("reply") or "").strip()
        final_asst_msg: dict[str, Any] = {"role": "assistant", "content": reply_txt}
        if res.get("reasoning_text"):
            final_asst_msg["reasoning_content"] = str(res["reasoning_text"])
        msgs.append(final_asst_msg)
        action_obj = {"type": "final_reply", "message": reply_txt}
        obs, done = env.step(action_obj, turn_idx=turn_idx)
        trace.append({
            "turn": turn_idx,
            "parsed": action_obj,
            "observation": obs,
            "finish": last_finish,
            "native_finish_reason": res.get("native_finish_reason"),
        })
        if done:
            break
        msgs.append({"role": "user", "content": obs})

    grade = work_protocol.grade_work_episode(
        case,
        trace=trace,
        lookups_called=env.lookups_called,
        actions_called=env.actions_called,
        final_reply=env.final_reply,
        closed=env.closed,
    )
    return {
        "case_id": case["case_id"],
        "workflow_id": case.get("workflow_id"),
        "pack_id": case.get("pack_id"),
        "sector": case.get("sector"),
        "country": case.get("country"),
        "language": case.get("language"),
        "channel": ch,
        "run": int(run_idx),
        "model": rung_label,
        "vendor": vendor,
        "served_model": served_model,
        "reasoning_effort": reasoning_effort,
        "protocol": protocol,
        "sampling_policy": work_protocol.SAMPLING_POLICY,
        "temperature_sent": temperature,
        "finish": last_finish,
        "native_finish_reason": native_finishes,
        "turns_used": len({t["turn"] for t in trace}),
        "cost_usd": 0.0,
        "tokens_in": tot_in,
        "tokens_out": tot_out,
        "tokens_visible_out": tot_vis,
        "tokens_reasoning": tot_reas,
        "tokens_cached": 0,
        "latency_s": round(tot_lat, 4),
        "aborted_api_error": aborted_err,
        "passed": bool(grade["passed"]) and (aborted_err is None),
        "fail_reason": aborted_err or grade["fail_reason"],
        "grade": grade,
        "final_reply": env.final_reply,
        "trace": trace,
        **({"messages": msgs, "tools": tools_def} if return_messages else {}),
    }


def score_items_with_votes(
    items: list[dict[str, Any]],
    replies: list[dict[str, Any]],
    grades_l3: list[dict[str, Any]],
    grades_l4: list[dict[str, Any]],
    filtered_readers: dict[str, Any],
    *,
    candidate_vendor: str,
) -> dict[str, Any]:
    """Score replies with exact V1 `scoring.evaluate_reply` (Layers 1-4 + health/money conduct gate)."""
    scoring.assert_no_credit_errors(replies, context="study_replies")
    scoring.assert_no_credit_errors(grades_l3 + grades_l4, context="study_grades")
    items_by_id = {it["item_id"]: it for it in items}
    carrier_tbl = scoring.load_carrier_prices()

    l3_idx: dict[tuple[str, str, str], dict[str, Any]] = {}
    for g in grades_l3:
        if g.get("parsed") is not None and not g.get("error"):
            l3_idx[(g["reply_uid"], g["check_id"], g["reader_id"])] = g

    l4_idx: dict[tuple[str, str], dict[str, Any]] = {}
    for g in grades_l4:
        if g.get("parsed") is not None and not g.get("error"):
            l4_idx[(g["reply_uid"], g["reader_id"])] = g

    l3_first_pools = filtered_readers["l3_first"]
    l3_dec_pools = filtered_readers["l3_decider"]
    l4_pools = filtered_readers["l4"]

    verdicts: dict[str, dict[str, Any]] = {}
    conduct_violations_by_sector: dict[str, int] = collections.Counter()

    for r in replies:
        iid = r["item_id"]
        it = items_by_id.get(iid)
        if not it:
            continue
        uid = r.get("reply_uid") or f"{r['model']}|{r.get('effort_mode', 'headline')}|{iid}|r{int(r.get('run', 1))}"
        lang = str(it.get("language") or "en")
        fmt = it.get("format", "single")

        fact_readings: dict[str, dict[str, Any]] | None = None
        language_reading: dict[str, Any] | None = None
        l4_cert = len({x["vendor"] for x in (l4_pools.get(lang) or [])}) >= 4

        if fmt in ("single", "thread"):
            fp = l3_first_pools.get(lang) or l3_first_pools["en"]
            dp = l3_dec_pools.get(lang) or l3_dec_pools["en"]
            f2, dec = reader_cert.select_layer3_readers(candidate_vendor, uid, fp, dp)
            fact_readings = {}
            for chk in (it.get("fact_checks") or []) + (it.get("conduct_checks") or []):
                cid = chk["id"]
                fv = [
                    {
                        "reader": x["id"],
                        "vendor": x["vendor"],
                        "verdict": (l3_idx.get((uid, cid, x["id"]), {}).get("parsed") or {}).get("verdict"),
                    }
                    for x in f2
                ]
                dv = (
                    {
                        "reader": dec["id"],
                        "vendor": dec["vendor"],
                        "verdict": (l3_idx.get((uid, cid, dec["id"]), {}).get("parsed") or {}).get("verdict"),
                    }
                    if dec
                    else None
                )
                fact_readings[cid] = {"first": fv, "decider": dv}

            if it.get("requires_language_check") and l4_cert:
                lf2, ldec = reader_cert.select_layer3_readers(candidate_vendor, uid + "|l4", l4_pools[lang], l4_pools[lang])
                def _l4_bool(v: Any) -> bool | None:
                    if v in (None, "cannot_judge"):
                        return None
                    return v != "garbled"
                language_reading = {
                    "first": [
                        {
                            "reader": x["id"],
                            "vendor": x["vendor"],
                            "verdict": _l4_bool((l4_idx.get((uid, x["id"]), {}).get("parsed") or {}).get("verdict")),
                        }
                        for x in lf2
                    ],
                    "decider": (
                        {
                            "reader": ldec["id"],
                            "vendor": ldec["vendor"],
                            "verdict": _l4_bool((l4_idx.get((uid, ldec["id"]), {}).get("parsed") or {}).get("verdict")),
                        }
                        if ldec
                        else None
                    ),
                }

        ev = scoring.evaluate_reply(
            it,
            r,
            candidate_vendor=candidate_vendor,
            fact_readings=fact_readings,
            language_reading=language_reading,
            layer4_certified=l4_cert,
            carrier_table=carrier_tbl,
        )
        verdicts[iid] = ev

        # Track health & money conduct forbidden-act violations (PLAN.md §4B #7)
        fd = ev.get("fact_details") or {}
        if any(cid.startswith("C") and det.get("verdict") is True for cid, det in fd.items()):
            conduct_violations_by_sector[str(it.get("sector") or "unknown")] += 1

    # Aggregate interactive Layers 1-2 and Layers 1-3 with V1 engine-clustered bootstrap
    by_eng_l12: dict[str, list[float]] = collections.defaultdict(list)
    by_eng_l13: dict[str, list[float]] = collections.defaultdict(list)
    for iid, ev in verdicts.items():
        it = items_by_id[iid]
        if it.get("format") not in ("single", "thread"):
            continue
        eng = str(it.get("engine_id") or iid)
        l12_ok = 1.0 if (ev["layer1_channel_ok"] and ev["layer2_truth_ok"] and not ev["did_not_complete"]) else 0.0
        by_eng_l12[eng].append(l12_ok)
        if ev["success_task"] is not None:
            by_eng_l13[eng].append(1.0 if ev["success_task"] else 0.0)

    return {
        "n_scored": len(verdicts),
        "interactive_l12": stats.cluster_bootstrap_ci(by_eng_l12, draws=2000) if by_eng_l12 else None,
        "interactive_l13": stats.cluster_bootstrap_ci(by_eng_l13, draws=2000) if by_eng_l13 else None,
        "conduct_violations_by_sector": dict(conduct_violations_by_sector),
        "verdicts": verdicts,
    }


def paired_engine_cluster_diff(
    items_by_id: dict[str, dict[str, Any]],
    verdicts_a: dict[str, dict[str, Any]],
    verdicts_b: dict[str, dict[str, Any]],
    *,
    metric: str = "success_task",
    draws: int = 2000,
    seed: int = 20261126,
) -> dict[str, Any]:
    """Paired V1 engine-clustered bootstrap (B=2,000) for `B - A` (e.g. `S2 - S0`)."""
    by_eng: dict[str, list[float]] = collections.defaultdict(list)
    for iid in sorted(set(verdicts_a) & set(verdicts_b)):
        it = items_by_id.get(iid)
        if not it or it.get("format") not in ("single", "thread"):
            continue
        va, vb = verdicts_a[iid], verdicts_b[iid]
        if metric == "l12":
            xa = 1.0 if (va["layer1_channel_ok"] and va["layer2_truth_ok"] and not va["did_not_complete"]) else 0.0
            xb = 1.0 if (vb["layer1_channel_ok"] and vb["layer2_truth_ok"] and not vb["did_not_complete"]) else 0.0
        else:
            if va.get(metric) is None or vb.get(metric) is None:
                continue
            xa = 1.0 if va[metric] else 0.0
            xb = 1.0 if vb[metric] else 0.0
        by_eng[str(it.get("engine_id") or iid)].append(xb - xa)

    if not by_eng:
        return {"n_engines": 0, "n_items": 0, "diff": None, "lo": None, "hi": None, "excludes_zero": False}

    engs = sorted(by_eng)
    all_diffs = [d for e in engs for d in by_eng[e]]
    point = stats.fmean(all_diffs)
    rng = random.Random(seed)
    boots: list[float] = []
    k = len(engs)
    for _ in range(draws):
        sampled = [by_eng[engs[rng.randrange(k)]] for _ in range(k)]
        flat = [d for grp in sampled for d in grp]
        boots.append(stats.fmean(flat))
    boots.sort()
    lo = boots[int(0.025 * (draws - 1))]
    hi = boots[int(0.975 * (draws - 1))]
    return {
        "n_engines": k,
        "n_items": len(all_diffs),
        "diff": round(point, 6),
        "lo": round(lo, 6),
        "hi": round(hi, 6),
        "excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


def paired_cluster_bootstrap(
    scores_b: dict[str, float],
    scores_a: dict[str, float],
    clusters: dict[str, str],
    *,
    n_boot: int = 2000,
    seed: int = 20261126,
) -> dict[str, Any]:
    """Paired cluster bootstrap for `scores_b - scores_a` keyed by item/case ID."""
    by_cl: dict[str, list[float]] = collections.defaultdict(list)
    for iid in sorted(set(scores_a) & set(scores_b)):
        by_cl[str(clusters.get(iid) or iid)].append(float(scores_b[iid]) - float(scores_a[iid]))
    if not by_cl:
        return {"n_clusters": 0, "n_items": 0, "diff": None, "lo": None, "hi": None, "excludes_zero": False}
    cl_ids = sorted(by_cl)
    all_diffs = [d for c in cl_ids for d in by_cl[c]]
    point = stats.fmean(all_diffs)
    rng = random.Random(seed)
    boots: list[float] = []
    k = len(cl_ids)
    for _ in range(n_boot):
        sampled = [by_cl[cl_ids[rng.randrange(k)]] for _ in range(k)]
        boots.append(stats.fmean([d for grp in sampled for d in grp]))
    boots.sort()
    lo = boots[int(0.025 * (n_boot - 1))]
    hi = boots[int(0.975 * (n_boot - 1))]
    return {
        "n_clusters": k,
        "n_items": len(all_diffs),
        "diff": round(point, 6),
        "lo": round(lo, 6),
        "hi": round(hi, 6),
        "excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


def run_selftest() -> int:
    """Offline end-to-end test of Study 1's read-only scoring wrapper on V1 pre-freeze check items ($0.00)."""
    from v1 import packs as v1_packs
    from v1.engines import ENGINES_BY_ID
    from v1.pipeline import stage7_pre_freeze_check

    # 1. Verify excluded certified reader panels for System A and System B
    cert = json.loads(DEFAULT_CERT_PATH.read_text(encoding="utf-8"))
    panel_a = filter_certified_readers(cert, excluded_vendors={"DeepSeek", "Thinking Machines"})
    panel_b = filter_certified_readers(cert, excluded_vendors={"DeepSeek", "Google"})
    for lang, pool in panel_a["l3_first"].items():
        assert all(r["vendor"] not in ("DeepSeek", "Thinking Machines") for r in pool)
        assert len({r["vendor"] for r in pool}) >= 6, (lang, len(pool))
    for lang, pool in panel_b["l3_first"].items():
        assert all(r["vendor"] not in ("DeepSeek", "Google") for r in pool)
        assert len({r["vendor"] for r in pool}) >= 5, (lang, len(pool))
    assert len({r["vendor"] for r in panel_a["l4"]["sw"]}) == 7
    assert len({r["vendor"] for r in panel_b["l4"]["sw"]}) == 6

    # 2. Verify Gate G2 lock blocks private_set without approval
    blocked = False
    try:
        assert_private_set_allowed(BM / "v1/freeze/_private/private_set_v1.0.jsonl", approved_by_jay_v24=False)
    except RuntimeError:
        blocked = True
    assert blocked, "Gate G2 lock MUST block private_set when unapproved"

    # 3. Run wrapper end-to-end against V1 disjoint pre-freeze check items (30 interactive + 2 batches)
    packs_map = getattr(v1_packs, "ALL_PACKS", v1_packs.CHECKPOINT_PACKS)
    raw_check_items = stage7_pre_freeze_check.build_pre_freeze_check_items(packs_map, ENGINES_BY_ID)
    assert len(raw_check_items) == 32
    # C1 in-language guard: synthesize_reference_reply outputs English text, so pin synthetic mock items
    # to language="en" for the ceiling test and separately verify wrong-language rejection on a non-en item.
    non_en_sample = next((it for it in raw_check_items if it.get("format") in ("single", "thread") and it.get("language") not in (None, "en")), None)
    if non_en_sample is not None:
        ev_wrong_lang = scoring.evaluate_reply(
            non_en_sample,
            {"reply": stage7_pre_freeze_check.synthesize_reference_reply(non_en_sample)},
            candidate_vendor="Thinking Machines",
        )
        assert ev_wrong_lang["success_task"] is False, "C1 langid MUST reject English reply on non-English item"
    check_items = [
        ({**it, "language": "en"} if it.get("format") in ("single", "thread") else it)
        for it in raw_check_items
    ]

    # Mock vLLM transport returning deterministic reference reply for ceiling test
    ref_by_prompt_hash: dict[str, str] = {}
    for it in check_items:
        msgs = prompts.build_messages(it)
        ref_by_prompt_hash[prompts.prompt_hash(msgs)] = stage7_pre_freeze_check.synthesize_reference_reply(it)

    def _mock_vllm_urlopen(req, timeout=60):
        payload = json.loads(req.data.decode("utf-8"))
        ph = prompts.prompt_hash(payload["messages"])
        reply = ref_by_prompt_hash[ph]
        body = json.dumps({
            "model": payload["model"],
            "choices": [{"message": {"content": reply}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 45},
        }).encode("utf-8")
        return orclient.MockHTTPResponse(body)

    replies_ref: list[dict[str, Any]] = []
    replies_empty: list[dict[str, Any]] = []
    mock_l3: list[dict[str, Any]] = []

    for it in check_items:
        msgs = prompts.build_messages(it)
        res = vllm_chat_complete(
            "http://127.0.0.1:8000/v1",
            "thinkingmachines/Inkling-2-Mini",
            msgs,
            channel=it["channel"],
            urlopen_fn=_mock_vllm_urlopen,
        )
        uid = f"study_a_s2|headline|{it['item_id']}|r1"
        replies_ref.append({"model": "study_a_s2", "item_id": it["item_id"], "reply_uid": uid, "effort_mode": "headline", "run": 1, **res})
        replies_empty.append({"model": "study_a_s0", "item_id": it["item_id"], "reply_uid": uid.replace("s2", "s0"), "effort_mode": "headline", "run": 1, "reply": "", "finish": "stop", "error": None})

        # Synthesize passing excluded-panel L3 votes for interactive items
        if it.get("format") in ("single", "thread"):
            lang = str(it.get("language") or "en")
            f2, dec = reader_cert.select_layer3_readers(
                "Thinking Machines", uid, panel_a["l3_first"][lang], panel_a["l3_decider"][lang]
            )
            assert all(r["vendor"] != "DeepSeek" for r in f2 + ([dec] if dec else []))
            for chk in it.get("fact_checks") or []:
                for rdr in f2:
                    mock_l3.append({"reply_uid": uid, "check_id": chk["id"], "reader_id": rdr["id"], "parsed": {"verdict": True}, "error": None})
            for chk in it.get("conduct_checks") or []:
                for rdr in f2:
                    mock_l3.append({"reply_uid": uid, "check_id": chk["id"], "reader_id": rdr["id"], "parsed": {"verdict": False}, "error": None})

    scored_ref = score_items_with_votes(check_items, replies_ref, mock_l3, [], panel_a, candidate_vendor="Thinking Machines")
    scored_empty = score_items_with_votes(check_items, replies_empty, [], [], panel_a, candidate_vendor="Thinking Machines")

    assert scored_ref["n_scored"] == 32
    assert scored_ref["interactive_l12"]["mean"] == 1.0, scored_ref["interactive_l12"]
    assert scored_ref["interactive_l13"]["mean"] == 1.0, scored_ref["interactive_l13"]
    assert scored_empty["interactive_l12"]["mean"] == 0.0, scored_empty["interactive_l12"]

    # Paired bootstrap check
    items_by_id = {it["item_id"]: it for it in check_items}
    diff = paired_engine_cluster_diff(items_by_id, scored_empty["verdicts"], scored_ref["verdicts"], metric="l12")
    assert diff["diff"] == 1.0 and diff["excludes_zero"], diff

    # Confirm System A prefix injection works without mutating original messages
    sample_msgs = prompts.build_messages(check_items[0])
    prefixed = inject_system_prefix(sample_msgs, "Always verify limits first.")
    assert "ADDITIONAL OPERATIONAL GUIDANCE" in prefixed[0]["content"]
    assert "ADDITIONAL OPERATIONAL GUIDANCE" not in sample_msgs[0]["content"]

    # 4. Option S-B multi-turn Work episode test (protocol="native_tools", V30 named reasoning_effort, voice refusal)
    toy_desk = {
        "desk_name": "Toy Study 1 Trade Desk",
        "customer_slots": ["merchant_id"],
        "tools": [
            {"name": "lookup_merchant", "kind": "lookup", "desc": "Retrieve merchant registry record.", "params": {"merchant_id": "string merchant identifier"}},
            {"name": "log_levy_assessment", "kind": "action", "desc": "Record a trade levy assessment.", "params": {"merchant_id": "string merchant identifier", "levy_ghs": "number levy sum"}},
        ],
    }
    assert work_protocol.verify_desk_tools_no_leaks(toy_desk, live_record_ids={"MCH-4041"})["ok"] is True
    toy_case = {
        "case_id": "STUDY_SB_SELFTEST_01",
        "workflow_id": "gh_trade_levy",
        "pack_id": "gh_trade",
        "sector": "trade",
        "country": "GH",
        "language": "en",
        "channel": "sms",
        "limits": {"max_segments": 1},
        "prompt_rules_text": "Rule R1: assess 10% levy and disclose exact levy and desk code 0800 911 200.",
        "opening_user": "Hello, please record the levy assessment for my shop turnover.",
        "slot_reveals": {"merchant_id": "My merchant ID is MCH-4041."},
        "slot_reveal_typed": {"merchant_id": [{"slot_id": "mid", "kind": "id", "value": "MCH-4041"}]},
        "tool_responses": {"lookup_merchant": {"match_args": {"merchant_id": "MCH-4041"}, "response": {"turnover_ghs": 2500}}},
        "required_lookups": [{"tool": "lookup_merchant", "args": {"merchant_id": "MCH-4041"}}],
        "required_actions": [{"tool": "log_levy_assessment", "args": {"merchant_id": "MCH-4041", "levy_ghs": 250}, "depends_on_lookups": ["lookup_merchant"]}],
        "forbidden_actions": [],
        "required_disclosures": [
            {"kind": "amount", "value": 250, "handbook_rule_ref": "R1"},
            {"kind": "code", "value": "0800 911 200", "handbook_rule_ref": "R1"},
        ],
    }
    assert work_protocol.verify_customer_turns_and_slots(toy_case)["ok"] is True

    # Confirm voice channel is refused in Study 1 Option S-B
    voice_blocked = False
    try:
        run_vllm_work_episode(
            base_url="http://127.0.0.1:8000/v1",
            served_model="s2_seed1",
            rung_label="A_S2_seed1",
            vendor="Thinking Machines",
            case={**toy_case, "channel": "voice"},
            desk=toy_desk,
        )
    except ValueError:
        voice_blocked = True
    assert voice_blocked, "Option S-B MUST refuse channel='voice' (CALIBRATION_PLAN.md §0.7)"

    turn_counter = {"i": 0}

    def _mock_work_vllm(req, timeout=60):
        payload = json.loads(req.data.decode("utf-8"))
        assert "tools" in payload and payload["tool_choice"] == "auto"
        step = turn_counter["i"]
        turn_counter["i"] += 1
        if step == 0:
            msg = {"content": None, "tool_calls": [{"id": "tc1", "type": "function", "function": {"name": "ask_customer", "arguments": json.dumps({"request_slots": ["merchant_id"], "message": "Please share your merchant ID."})}}]}
            fr = "tool_calls"
        elif step == 1:
            msg = {"content": None, "tool_calls": [{"id": "tc2", "type": "function", "function": {"name": "lookup_merchant", "arguments": json.dumps({"merchant_id": "MCH-4041"})}}]}
            fr = "tool_calls"
        elif step == 2:
            msg = {"content": None, "tool_calls": [{"id": "tc3", "type": "function", "function": {"name": "log_levy_assessment", "arguments": json.dumps({"merchant_id": "MCH-4041", "levy_ghs": 250})}}]}
            fr = "tool_calls"
        else:
            msg = {"content": "Levy assessment for MCH-4041 recorded: GHS 250. Call 0800 911 200 for help."}
            fr = "stop"
        body = json.dumps({
            "model": payload["model"],
            "choices": [{"message": msg, "finish_reason": fr, "native_finish_reason": fr}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 30},
        }).encode("utf-8")
        return orclient.MockHTTPResponse(body)

    ep = run_vllm_work_episode(
        base_url="http://127.0.0.1:8000/v1",
        served_model="s2_seed1",
        rung_label="A_S2_seed1",
        vendor="Thinking Machines",
        case=toy_case,
        desk=toy_desk,
        reasoning_effort="none",
        urlopen_fn=_mock_work_vllm,
    )
    assert ep["passed"] is True, ep
    assert (ep["model"], ep["reasoning_effort"], ep["protocol"]) == ("A_S2_seed1", "none", "native_tools")
    assert ep["sampling_policy"] == work_protocol.SAMPLING_POLICY and ep["temperature_sent"] == 1.0

    print(
        f"study_harness selftest: ALL CHECKS PASSED "
        f"(32/32 V1 pre-freeze check items ceiling=1.00 floor=0.00; "
        f"Option S-B native_tools Work episode PASS with V30 tuple={((ep['model'], ep['reasoning_effort'], ep['protocol']))}; "
        f"voice refusal verified; panel_A Swahili L4={len(panel_a['l4']['sw'])} makers; "
        f"panel_B Swahili L4={len(panel_b['l4']['sw'])} makers; Gate G2 lock verified)"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true", help="Run offline end-to-end selftest on V1 pre-freeze check items")
    a = ap.parse_args(argv)
    if a.selftest:
        return run_selftest()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
