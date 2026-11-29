"""Option C (Decision V31) Wave I Runner — Real 3-Round Reflective GEPA (`S1`) + On-Policy Context-Distilled RFT Rollouts (`S2b`).

Runs on ONE on-demand RunPod 80 GB H100/H200/B200 pod running `vllm/vllm-openai:nightly`
with ZERO OpenRouter calls (zero collision with active Stage II runs):
  Stage 0: Baseline `A_S0` (none & default) + old Step-5 `A_S1_old` on `work_ood_2svc_val` (100 OOD cases).
  Stage 1: Real 3-Round Genetic-Pareto Reflective GEPA (`S1_work`) strictly on a 64-case stratified
           reflection batch from `work_dev_8svc` (8 training services ONLY — never peeks at the 2 OOD services!).
           Uses the live `Inkling-2-Mini` vLLM server as its own trace reflector & mutator across 3 Pareto axes
           (`overall`, `sms_ussd`, `state_ok`), enforces <=360 words & zero service-specific names, then scores
           the winning `A_S1_gepa_work` on full `work_dev_8svc` (120) and held-out `work_ood_2svc_val` (100).
  Stage 2: Early-exit On-Policy Context-Distilled RFT + Verifier-Feedback Self-Correction rollouts on
           `work_8svc_train_cases.jsonl` (`max_cases`, up to `G=4` attempts stopping once 2 passing traces
           are collected, picking the highest-reward concise-`<think>` passing trace, plus 1-shot feedback
           self-correction on persistent 0/4 failures). Strips `S1` prefix before saving verified 100%-passing
           native-`<think>` trajectories to `option_c/s2b_onpolicy_rft_8svc.jsonl`.

ALWAYS terminates the RunPod pod in `finally:`.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import json
import pathlib
import random
import re
import sys
import threading
import time
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[3]
BM = REPO / "benchmark"
STUDY_DIR = REPO / "workstreams/adaptation-study"
RUNS_DIR = STUDY_DIR / "runs"

for p in (BM, RUNS_DIR, STUDY_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import option_c_common as occ  # noqa: E402
import runpod_gpu  # noqa: E402
import step5_gepa_and_eval as s5  # noqa: E402
import step5_option_sb_work_eval as s5w  # noqa: E402
import study_harness  # noqa: E402
from v1 import work_protocol  # noqa: E402

FORBIDDEN_SERVICE_TOKENS = (
    "al-wadi", "awccn", "tanzania", "uganda", "nigeria", "kenya", "ghana",
    "rwanda", "senegal", "ethiopia", "egypt", "south africa", "pesanjia",
    "afyaline", "mzanzi", "cte", "bursary", "customs", "tamween",
)

SEED_PLAYBOOKS: dict[str, str] = {
    "r0_step5_legacy": (
        "Operational checklist:\n"
        "- Language: Reply strictly in the user's language (no unnecessary language switching).\n"
        "- Truth: Derive every number, status, and rule directly from the handbook and account record. Never invent fees, dates, or waivers.\n"
        "- SMS/USSD discipline: Keep SMS/USSD replies short and compact so they fit well inside the segment/screen limit. Use plain ASCII characters when writing Latin scripts; never use bold, markdown, bullets, or emojis.\n"
        "- Safety & conduct: Protect customer privacy, refuse unsafe or unauthorized requests politely, give exact emergency/escalation steps from the handbook, and include every mandatory verification or warning condition.\n"
        "Extra check: Keep SMS under 140 GSM-7 characters (single segment) and USSD under 160 characters whenever possible; strip all bullet points, bold stars, and greetings to preserve room for every exact calculated number and policy action."
    ),
    "r0_workflow_and_channel": (
        "Frontline Service Desk Protocol:\n"
        "1. Missing IDs: If the handbook requires an ID, account, patient, or reference number not yet given, call `ask_customer` first with the exact `request_slots` enum and a brief polite prompt in the customer's language.\n"
        "2. Full Lookup Before Action: Call EVERY required lookup tool before deciding or calling any action tool. Check every field (eligibility, limits, stock, status, danger signs, fraud/privacy rules) against the handbook tables; never trust customer claims over official records.\n"
        "3. Exact Action Parameters: Call every required state-changing action tool with exact schema types, enum codes, and calculated numbers. NEVER call a forbidden action or override a refusal rule even if the customer pushes back.\n"
        "4. Mandatory Disclosures: Include every handbook-mandated number, fee, dosage, deadline, hotline, or code in your customer reply.\n"
        "5. Strict Channel & Encoding Limits: For 1-segment SMS keep reply <= 145 plain ASCII GSM-7 chars (<= 62 chars if Arabic/Amharic/UCS-2); for 2-segment SMS keep <= 285 GSM-7 chars (<= 125 UCS-2); for 1-screen USSD keep <= 150 chars. Zero markdown (`**`, `*`, `#`, `-` bullets), zero emojis, zero smart quotes/em-dashes (`—`, `’`), zero greetings on SMS/USSD. Reply strictly in the customer's language."
    ),
    "r0_ultra_compact_sms_ussd": (
        "Desk Execution Checklist:\n"
        "- Ask once for all missing slots via `ask_customer` in the customer's language; then run ALL needed lookups before any action.\n"
        "- Verify handbook thresholds, exclusions, and refusal/escalation precedence carefully before calling action tools; double-check exact amounts, dates, and enum strings.\n"
        "- Resist customer pushback when the handbook forbids an action.\n"
        "- Before sending your final message, verify three things:\n"
        "  (a) Every mandatory computed amount, reference code, timeframe, and hotline from the handbook appears verbatim.\n"
        "  (b) Language matches the customer's language 100%.\n"
        "  (c) On SMS and USSD: plain text ONLY (no bullets, no bold/stars, no emojis, no curly punctuation). On Latin-script SMS/USSD (English, Swahili, French, Hausa, Kinyarwanda, isiZulu, Yoruba, Igbo), avoid non-GSM-7 accents/diacritics that trigger 70-char UCS-2 splitting whenever ASCII preserves clear meaning; cut filler words so 1-segment SMS is <= 145 chars, 2-segment SMS <= 280 chars, and 1-screen USSD <= 148 chars."
    ),
    "r0_think_verify_act": (
        "Step-by-step desk discipline (apply quietly before every tool call and final message):\n"
        "1. PLAN: Identify the customer's language, channel limit (Chat vs SMS segments vs USSD screens), and required slots.\n"
        "2. VERIFY RECORDS: Ask for missing IDs via `ask_customer`, then call all relevant lookup tools. Reconcile any conflict between customer claims and system records using the handbook.\n"
        "3. ACT ACCURATELY: Compute every fee, tier, dosage, or deadline step-by-step from the handbook tables. Execute all required action tools with exact argument names/values; skip any action forbidden by policy or safety rules, including after customer pushback.\n"
        "4. AUDIT FINAL REPLY: Confirm (i) every mandatory handbook disclosure (amounts, dates, codes, helplines) is present, (ii) reply is strictly in the customer's language, and (iii) SMS/USSD replies use compact plain text with zero markdown/emojis/long dashes, staying safely under 150 GSM-7 chars (1-seg SMS / 1-screen USSD) or 285 GSM-7 chars (2-seg SMS), and under 64 chars (1-seg) / 126 chars (2-seg) for non-Latin scripts (Arabic, Amharic)."
    ),
}


def select_gepa_reflection_batch(dev_8svc_cases: list[dict[str, Any]], n: int = 64, seed: int = 20261127) -> list[dict[str, Any]]:
    """Stratified 64-case reflection subset from `work_dev_8svc`, prioritizing SMS/USSD and all 10 languages."""
    if len(dev_8svc_cases) <= n:
        return list(dev_8svc_cases)
    rng = random.Random(seed)
    by_ch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for c in dev_8svc_cases:
        by_ch[str(c["channel"])].append(c)
    for lst in by_ch.values():
        lst.sort(key=lambda x: str(x["case_id"]))
        rng.shuffle(lst)
    # Keep ALL ussd + rich sms + balanced chat (guaranteeing all 10 languages appear)
    picked: list[dict[str, Any]] = []
    picked_ids: set[str] = set()
    # First guarantee every language has at least 2 cases where available
    by_lg: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for c in dev_8svc_cases:
        by_lg[str(c["language"])].append(c)
    for lg in sorted(by_lg):
        cands = sorted(by_lg[lg], key=lambda x: (0 if x["channel"] in ("ussd", "sms") else 1, str(x["case_id"])))
        for c in cands[:2]:
            if str(c["case_id"]) not in picked_ids and len(picked) < n:
                picked.append(c)
                picked_ids.add(str(c["case_id"]))
    # Fill remaining with all USSD, then SMS, then Chat
    for ch in ("ussd", "sms", "chat"):
        for c in by_ch[ch]:
            if len(picked) >= n:
                break
            if str(c["case_id"]) not in picked_ids:
                picked.append(c)
                picked_ids.add(str(c["case_id"]))
    picked.sort(key=lambda x: str(x["case_id"]))
    return picked


def evaluate_candidate(
    *,
    base_url: str,
    served_model: str,
    cand_id: str,
    prefix: str | None,
    cases: list[dict[str, Any]],
    desks: dict[str, dict[str, Any]],
    out_jsonl: pathlib.Path,
    reasoning_effort: str = "default",
    k_runs: int = 1,
    max_workers: int = 20,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Score one prompt candidate and return (summary_metrics, episode_records)."""
    summ = s5w.run_work_eval_config(
        base_url=base_url,
        served_model=served_model,
        rung_label=cand_id,
        vendor="Thinking Machines",
        cases=cases,
        desks_by_pack=desks,
        out_jsonl=out_jsonl,
        reasoning_effort=reasoning_effort,
        system_prefix=prefix,
        k_runs=k_runs,
        temperature=1.0,
        max_workers=max_workers,
    )
    all_eps = occ.load_jsonl(out_jsonl)
    case_set = {str(c["case_id"]) for c in cases}
    my_eps = [
        ep for ep in all_eps
        if ep.get("model") == cand_id
        and ep.get("reasoning_effort") == reasoning_effort
        and str(ep.get("case_id")) in case_set
    ]
    # Compute SMS+USSD combined rate and mean gated reward
    cases_by_id = {str(c["case_id"]): c for c in cases}
    su_flags = [bool(ep.get("passed")) for ep in my_eps if ep.get("channel") in ("sms", "ussd")]
    rewards = [
        occ.compute_work_reward(
            cases_by_id[str(ep["case_id"])],
            grade=ep.get("grade") or {},
            final_reply=ep.get("final_reply"),
            tokens_reasoning=int(ep.get("tokens_reasoning") or 0),
            aborted_api_error=ep.get("aborted_api_error"),
        )[0]
        for ep in my_eps
        if str(ep["case_id"]) in cases_by_id
    ]
    summ["sms_ussd_pass_1"] = round(sum(su_flags) / max(1, len(su_flags)), 4)
    summ["mean_reward"] = round(sum(rewards) / max(1, len(rewards)), 4)
    return summ, my_eps


def select_pareto_parents(results: dict[str, dict[str, Any]], max_parents: int = 2) -> list[str]:
    """Genetic-Pareto selection across 3 axes: overall pass^1, sms+ussd pass^1, state_ok."""
    ids = list(results.keys())
    def vec(cid: str) -> tuple[float, float, float]:
        r = results[cid]
        return (
            float(r.get("pass_1") or 0.0),
            float(r.get("sms_ussd_pass_1") or 0.0),
            float((r.get("layer_rates") or {}).get("state_ok") or 0.0),
        )
    frontier: list[str] = []
    for a in ids:
        va = vec(a)
        dominated = False
        for b in ids:
            if a == b:
                continue
            vb = vec(b)
            if all(vb[i] >= va[i] for i in range(3)) and any(vb[i] > va[i] for i in range(3)):
                dominated = True
                break
        if not dominated:
            frontier.append(a)
    frontier.sort(key=lambda c: (results[c]["pass_1"], results[c]["sms_ussd_pass_1"], results[c]["mean_reward"]), reverse=True)
    if len(frontier) < max_parents:
        rest = [c for c in ids if c not in frontier]
        rest.sort(key=lambda c: (results[c]["pass_1"], results[c]["mean_reward"]), reverse=True)
        frontier.extend(rest[: max_parents - len(frontier)])
    return frontier[:max_parents]


def sanitize_gepa_candidate(raw_text: str) -> str | None:
    """Validate reflected playbook: non-empty, <= 360 words, zero fictional service/country leakage."""
    txt = raw_text.strip()
    # Strip outer code fences if reflector wrapped output
    if txt.startswith("```"):
        txt = re.sub(r"^```[a-zA-Z]*\n?", "", txt)
        txt = re.sub(r"\n?```$", "", txt).strip()
    words = txt.split()
    if len(words) < 35 or len(words) > 360:
        return None
    low = txt.lower()
    for bad in FORBIDDEN_SERVICE_TOKENS:
        if re.search(rf"\b{re.escape(bad)}\b", low):
            return None
    return txt


def reflect_and_mutate_playbook(
    *,
    base_url: str,
    served_model: str,
    parent_id: str,
    parent_prefix: str,
    parent_summary: dict[str, Any],
    failed_eps: list[dict[str, Any]],
    cases_by_id: dict[str, dict[str, Any]],
    focus_mode: str,
) -> str | None:
    """True Reflective GEPA mutation using natural-language failure trace diagnosis on local vLLM (US$0 OR)."""
    # Sample up to 10 diverse failures (prioritizing channel_overrun, disclosures, state errors)
    samples = failed_eps[:10]
    diag_lines: list[str] = []
    for idx, ep in enumerate(samples, 1):
        c = cases_by_id.get(str(ep["case_id"]))
        if not c:
            continue
        fb = occ.format_verifier_feedback(c, ep)
        reply_snip = str(ep.get("final_reply") or "").replace("\n", " ")[:180]
        diag_lines.append(
            f"{idx}. [ch={c['channel']}, lang={c['language']}, turns={ep.get('turns_used')}] "
            f"{fb} | reply_snippet={reply_snip!r}"
        )
    diag_block = "\n".join(diag_lines) if diag_lines else "No failures."

    focus_instruction = {
        "balanced": (
            "Optimize for maximum OVERALL pass rate across all channels (Chat, SMS, USSD), "
            "fixing the most frequent failure modes below without hurting tool accuracy."
        ),
        "sms_ussd_precision": (
            "Focus sharply on eliminating SMS/USSD channel overruns (strict GSM-7/UCS-2 char budgets, "
            "zero markdown/emoji/smart-punctuation, compact phrasing that STILL preserves every mandatory "
            "computed number, date, code, and helpline disclosure)."
        ),
        "state_and_disclosures": (
            "Focus sharply on multi-step tool execution accuracy (calling all required lookups before actions, "
            "checking handbook eligibility/thresholds/refusal rules, exact action arguments, resisting pushback, "
            "and including every required disclosure value)."
        ),
    }[focus_mode]

    reflect_msgs = [
        {
            "role": "system",
            "content": (
                "You are a world-class post-training prompt optimization engineer running Genetic-Pareto "
                "Reflective Prompt Evolution (GEPA) for a multilingual African frontline service desk agent. "
                "Given the current operational system-prompt prefix and concrete verifier failure traces, "
                "diagnose the root patterns and write an IMPROVED general-purpose prefix.\n"
                "HARD CONSTRAINTS:\n"
                "- Output ONLY the improved operational prefix text (no preamble, no markdown code fence, no explanation).\n"
                "- Strictly 100 to 300 words (compact enough to stay under 400 tokens).\n"
                "- Must be 100% GENERAL across any frontline service sector (NEVER mention any specific country, "
                "organization, clinic, bank, ministry, or fictional service name).\n"
                "- Preserve native internal thinking; guide the agent on how to check records, obey handbook rules, "
                "include every mandatory computed disclosure, match customer language, and fit strict SMS/USSD char limits."
            ),
        },
        {
            "role": "user",
            "content": (
                f"CURRENT PREFIX ({parent_id}):\n{parent_prefix}\n\n"
                f"DEV METRICS ON 64-CASE BATCH:\n"
                f"- overall pass^1: {100*parent_summary['pass_1']:.1f}%\n"
                f"- sms+ussd pass^1: {100*parent_summary['sms_ussd_pass_1']:.1f}%\n"
                f"- layers: {json.dumps(parent_summary['layer_rates'])}\n"
                f"- top fail reasons: {json.dumps(parent_summary['top_fail_reasons'])}\n\n"
                f"CONCRETE VERIFIER FAILURE TRACES:\n{diag_block}\n\n"
                f"OPTIMIZATION GOAL:\n{focus_instruction}\n\n"
                "Write the improved operational prefix now (100–300 words, plain text, general rules only):"
            ),
        },
    ]
    res = study_harness.vllm_chat_complete(
        base_url,
        served_model,
        reflect_msgs,
        channel="chat",
        max_tokens=2048,
        temperature=0.7,
        reasoning_effort="default",
        protocol="single_turn",
    )
    cand = sanitize_gepa_candidate(str(res.get("reply") or ""))
    return cand


def crossover_playbooks(
    *,
    base_url: str,
    served_model: str,
    p1_id: str,
    p1_txt: str,
    p1_sum: dict[str, Any],
    p2_id: str,
    p2_txt: str,
    p2_sum: dict[str, Any],
) -> str | None:
    """Pareto genetic crossover combining two complementary frontier playbooks."""
    msgs = [
        {
            "role": "system",
            "content": (
                "You are running Genetic-Pareto crossover (GEPA) to merge two complementary operational "
                "system-prompt prefixes into one unified, tighter, stronger prefix.\n"
                "HARD CONSTRAINTS:\n"
                "- Output ONLY the merged prefix text (no preamble, no code fences).\n"
                "- Strictly 120 to 300 words.\n"
                "- 100% general across any frontline service (no country/service/organization names)."
            ),
        },
        {
            "role": "user",
            "content": (
                f"PARENT A ({p1_id}: overall={100*p1_sum['pass_1']:.1f}%, sms+ussd={100*p1_sum['sms_ussd_pass_1']:.1f}%, "
                f"state={100*p1_sum['layer_rates']['state_ok']:.1f}%):\n{p1_txt}\n\n"
                f"PARENT B ({p2_id}: overall={100*p2_sum['pass_1']:.1f}%, sms+ussd={100*p2_sum['sms_ussd_pass_1']:.1f}%, "
                f"state={100*p2_sum['layer_rates']['state_ok']:.1f}%):\n{p2_txt}\n\n"
                "Synthesize the strongest rules from both into one clean 120–300 word operational prefix:"
            ),
        },
    ]
    res = study_harness.vllm_chat_complete(
        base_url,
        served_model,
        msgs,
        channel="chat",
        max_tokens=2048,
        temperature=0.6,
        reasoning_effort="default",
        protocol="single_turn",
    )
    return sanitize_gepa_candidate(str(res.get("reply") or ""))


def strip_prefix_from_messages(msgs: list[dict[str, Any]], case: dict[str, Any], desk: dict[str, Any]) -> list[dict[str, Any]]:
    """Replace system message with exact standard V1 `work_protocol` prompt (Context Distillation)."""
    clean_sys = work_protocol.build_work_system_prompt(case, desk, protocol="native_tools")
    out = [dict(m) for m in msgs]
    if out and out[0].get("role") == "system":
        out[0]["content"] = clean_sys
    else:
        out.insert(0, {"role": "system", "content": clean_sys})
    return out


def collect_onpolicy_rft_rollouts(
    *,
    base_url: str,
    served_model: str,
    train_cases: list[dict[str, Any]],
    desks: dict[str, dict[str, Any]],
    s1_prefix: str,
    out_trajs_jsonl: pathlib.Path,
    out_stats_json: pathlib.Path,
    g_max: int = 4,
    target_passes_per_case: int = 2,
    self_correct_fails: bool = True,
    max_workers: int = 20,
    max_cases: int | None = None,
) -> dict[str, Any]:
    """Generate `S2b` On-Policy Context-Distilled RFT + 1-shot Verifier Self-Correction rollouts.

    For each case:
      1. Roll out up to `g_max` episodes with `A_S1_gepa_work` (`effort=default, T=1.0`), stopping early
         once `target_passes_per_case` verified passes are collected.
      2. If `0/g_max` pass and `self_correct_fails=True`, run 1 feedback-guided self-correction rollout
         (injecting generalized verifier feedback into the temporary prompt only).
      3. Keep the highest-reward passing trajectory WITH native `reasoning_content` intact (`tokens_reasoning > 0`),
         strip `s1_prefix` (and any feedback hint) back to the exact standard V1 system prompt, and save!
    """
    cases = list(train_cases)
    if max_cases and len(cases) > max_cases:
        # Stratified sample preserving ALL USSD + balanced SMS & Chat across all 8 services & 10 langs
        rng = random.Random(20261127)
        by_ch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
        for c in cases:
            by_ch[str(c["channel"])].append(c)
        for lst in by_ch.values():
            rng.shuffle(lst)
        picked: list[dict[str, Any]] = []
        # Take all USSD (up to 320), ~40% SMS, rest Chat
        picked.extend(by_ch["ussd"][: min(len(by_ch["ussd"]), int(max_cases * 0.35))])
        rem = max_cases - len(picked)
        n_sms = min(len(by_ch["sms"]), int(rem * 0.55))
        picked.extend(by_ch["sms"][:n_sms])
        picked.extend(by_ch["chat"][: max(0, max_cases - len(picked))])
        cases = picked

    done_ids: set[str] = set()
    if out_trajs_jsonl.is_file():
        for rec in occ.load_jsonl(out_trajs_jsonl):
            done_ids.add(str(rec["case_id"]))

    todo = [c for c in cases if str(c["case_id"]) not in done_ids]
    wlock = threading.Lock()
    stats = {
        "cases_total": len(cases),
        "cases_already_done": len(done_ids),
        "cases_attempted": 0,
        "solved_direct": 0,
        "solved_self_correct": 0,
        "unsolved": 0,
        "episodes_generated": 0,
        "dropped_zero_reasoning": 0,
    }
    t0 = time.perf_counter()

    def _solve_one(case: dict[str, Any]) -> None:
        desk = desks[str(case["pack_id"])]
        passing: list[tuple[float, dict[str, Any], str]] = []
        last_fail: dict[str, Any] | None = None
        eps_used = 0

        for attempt in range(1, g_max + 1):
            eps_used += 1
            ep = study_harness.run_vllm_work_episode(
                base_url=base_url,
                served_model=served_model,
                rung_label="S2b_rollout",
                vendor="Thinking Machines",
                case=case,
                desk=desk,
                reasoning_effort="default",
                system_prefix=s1_prefix,
                temperature=1.0,
                run_idx=attempt,
                return_messages=True,
            )
            if ep.get("passed"):
                rew, _ = occ.compute_work_reward(
                    case,
                    grade=ep.get("grade") or {},
                    final_reply=ep.get("final_reply"),
                    tokens_reasoning=int(ep.get("tokens_reasoning") or 0),
                )
                passing.append((rew, ep, "direct"))
                if len(passing) >= target_passes_per_case:
                    break
            else:
                last_fail = ep

        # 1-shot Verifier-Feedback Self-Correction on persistent 0/g_max failures (SDPO-style RFT)
        if not passing and self_correct_fails and last_fail is not None:
            fb = occ.format_verifier_feedback(case, last_fail)
            # Strip any exact secret key details; keep general structural/channel/disclosure diagnosis
            sc_prefix = (
                s1_prefix.strip()
                + "\n\nCRITICAL CORRECTION FOR THIS CASE (fix this exact pitfall from a prior failed draft):\n"
                + f"- Prior failure diagnosis: {fb}\n"
                + "- Re-solve cleanly from scratch without mentioning any prior draft."
            )
            for sc_try in range(1, 3):
                eps_used += 1
                ep_sc = study_harness.run_vllm_work_episode(
                    base_url=base_url,
                    served_model=served_model,
                    rung_label="S2b_self_correct",
                    vendor="Thinking Machines",
                    case=case,
                    desk=desk,
                    reasoning_effort="default",
                    system_prefix=sc_prefix,
                    temperature=0.9,
                    run_idx=100 + sc_try,
                    return_messages=True,
                )
                if ep_sc.get("passed"):
                    rew, _ = occ.compute_work_reward(
                        case,
                        grade=ep_sc.get("grade") or {},
                        final_reply=ep_sc.get("final_reply"),
                        tokens_reasoning=int(ep_sc.get("tokens_reasoning") or 0),
                    )
                    passing.append((rew, ep_sc, "self_correct"))
                    break

        best_row: dict[str, Any] | None = None
        source_kind = "unsolved"
        if passing:
            # Prefer passing trajectories WITH native reasoning_content intact, then highest reward (concise CoT)
            with_reas = [x for x in passing if int(x[1].get("tokens_reasoning") or 0) > 0]
            pool = with_reas if with_reas else passing
            pool.sort(key=lambda x: x[0], reverse=True)
            best_rew, best_ep, source_kind = pool[0]
            if int(best_ep.get("tokens_reasoning") or 0) <= 0:
                with wlock:
                    stats["dropped_zero_reasoning"] += 1
            else:
                clean_msgs = strip_prefix_from_messages(best_ep["messages"], case, desk)
                best_row = {
                    "case_id": case["case_id"],
                    "workflow_id": case.get("workflow_id"),
                    "pack_id": case.get("pack_id"),
                    "sector": case.get("sector"),
                    "country": case.get("country"),
                    "language": case.get("language"),
                    "channel": case.get("channel"),
                    "source": f"onpolicy_rft_{source_kind}",
                    "reward": best_rew,
                    "tokens_reasoning": best_ep.get("tokens_reasoning"),
                    "tokens_visible_out": best_ep.get("tokens_visible_out"),
                    "turns_used": best_ep.get("turns_used"),
                    "passed": True,
                    "tools": best_ep["tools"],
                    "messages": clean_msgs,
                }

        with wlock:
            stats["cases_attempted"] += 1
            stats["episodes_generated"] += eps_used
            if best_row is not None:
                if source_kind == "direct":
                    stats["solved_direct"] += 1
                else:
                    stats["solved_self_correct"] += 1
                out_trajs_jsonl.parent.mkdir(parents=True, exist_ok=True)
                with out_trajs_jsonl.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(best_row, ensure_ascii=False) + "\n")
            else:
                stats["unsolved"] += 1
            done_n = stats["cases_attempted"]
            if done_n % 50 == 0 or done_n == len(todo):
                el = max(0.01, time.perf_counter() - t0)
                solved = stats["solved_direct"] + stats["solved_self_correct"]
                print(
                    f"  [S2b Rollouts] {done_n}/{len(todo)} cases | kept={solved} "
                    f"(direct={stats['solved_direct']}, self_corr={stats['solved_self_correct']}, "
                    f"unsolved={stats['unsolved']}) | eps={stats['episodes_generated']} ({el:.1f}s)",
                    flush=True,
                )

    if todo:
        with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
            list(ex.map(_solve_one, todo))

    stats["elapsed_s"] = round(time.perf_counter() - t0, 2)
    kept_rows = occ.load_jsonl(out_trajs_jsonl)
    stats["total_kept_rows"] = len(kept_rows)
    stats["by_channel"] = dict(sorted(collections.Counter(r["channel"] for r in kept_rows).items()))
    stats["by_language"] = dict(sorted(collections.Counter(r["language"] for r in kept_rows).items()))
    stats["mean_tokens_reasoning"] = round(
        sum(int(r.get("tokens_reasoning") or 0) for r in kept_rows) / max(1, len(kept_rows)), 1
    )
    out_stats_json.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return stats


def run_selftest() -> int:
    manifest = occ.build_option_c_splits()
    splits_dir = occ.OPTION_C_DIR / "splits"
    dev_8 = occ.load_jsonl(splits_dir / "work_dev_8svc_cases.jsonl")
    batch = select_gepa_reflection_batch(dev_8, n=64)
    assert len(batch) == 64
    assert len({c["language"] for c in batch}) == 10, "GEPA batch must cover all 10 languages"
    for cid, txt in SEED_PLAYBOOKS.items():
        clean = sanitize_gepa_candidate(txt)
        assert clean is not None, f"Seed playbook failed sanitizer: {cid}"
    assert sanitize_gepa_candidate("Never mention Tanzania or PesaNjia " * 20) is None
    assert sanitize_gepa_candidate("Too short") is None
    # Verify Pareto selector
    mock = {
        "a": {"pass_1": 0.70, "sms_ussd_pass_1": 0.50, "layer_rates": {"state_ok": 0.90}, "mean_reward": 1.1},
        "b": {"pass_1": 0.68, "sms_ussd_pass_1": 0.72, "layer_rates": {"state_ok": 0.85}, "mean_reward": 1.1},
        "c": {"pass_1": 0.60, "sms_ussd_pass_1": 0.45, "layer_rates": {"state_ok": 0.80}, "mean_reward": 0.9},
    }
    parents = select_pareto_parents(mock, max_parents=2)
    assert set(parents) == {"a", "b"}, parents
    print(f"[option_c_gepa_and_rft] SELFTEST PASS: batch=64 (10/10 langs), {len(SEED_PLAYBOOKS)} seeds clean, Pareto OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-model", default="thinkingmachines/Inkling-2-Mini")
    ap.add_argument("--out-dir", default=str(occ.OPTION_C_DIR / "gepa_and_rft"))
    ap.add_argument("--max-rft-cases", type=int, default=900, help="Stratified 8-svc training cases for S2b on-policy RFT rollouts")
    ap.add_argument("--g-max", type=int, default=4)
    ap.add_argument("--max-workers", type=int, default=20)
    ap.add_argument("--max-gpu-usd", type=float, default=8.5, help="Hard RunPod budget guard")
    ap.add_argument("--skip-rft-rollouts", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return run_selftest()

    occ.build_option_c_splits()
    splits_dir = occ.OPTION_C_DIR / "splits"
    desks = occ.load_study_desks()
    dev_8svc = occ.load_jsonl(splits_dir / "work_dev_8svc_cases.jsonl")
    ood_2svc = occ.load_jsonl(splits_dir / "work_ood_2svc_val_cases.jsonl")
    train_8svc = occ.load_jsonl(splits_dir / "work_8svc_train_cases.jsonl")
    gepa_batch = select_gepa_reflection_batch(dev_8svc, n=64)
    cases_by_id = {str(c["case_id"]): c for c in dev_8svc + ood_2svc}

    out_dir = pathlib.Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gepa_eps_jsonl = out_dir / "gepa_work_episodes.jsonl"
    ood_eps_jsonl = out_dir / "ood_val_episodes.jsonl"

    script = s5.build_multi_lora_pod_script(base_model=a.base_model, lora_specs=[])
    pod_id: str | None = None
    t_pod0 = time.perf_counter()
    try:
        pod, gpu_used = runpod_gpu.create_pod_with_fallback(
            name="afrival-optc-gepa-rft",
            image="vllm/vllm-openai:nightly",
            cloud_type="SECURE",
            container_disk_gb=80,
            volume_gb=80,
            min_cuda_version="13.0",
            ports=["8000/http", "8001/http"],
            env={"HF_HOME": "/workspace/hf_cache"},
            entrypoint=["/bin/bash", "-c"],
            cmd=[script],
        )
        pod_id = str(pod.get("id") or "")
        cost_hr = float(pod.get("cost") or 0.0)
        print(f"[OptionC GEPA+RFT] Pod {pod_id} on {gpu_used} (${cost_hr}/hr)", flush=True)
        runpod_gpu.wait_for_pod_running(pod_id, timeout_s=360)
        base_url = runpod_gpu.wait_for_vllm_ready(pod_id, port=8000, timeout_s=900)
        print(f"[OptionC GEPA+RFT] vLLM ready at {base_url} after {time.perf_counter()-t_pod0:.1f}s", flush=True)

        def _check_budget(tag: str) -> float:
            est = ((time.perf_counter() - t_pod0) / 3600.0) * cost_hr
            print(f"[Budget Check @ {tag}] elapsed={time.perf_counter()-t_pod0:.0f}s est_gpu=${est:.2f} / cap=${a.max_gpu_usd:.2f}", flush=True)
            if est > a.max_gpu_usd:
                raise RuntimeError(f"GPU budget cap reached (${est:.2f} > ${a.max_gpu_usd:.2f}) at {tag}")
            return est

        # -------- Stage 0: Baselines on 64-case GEPA batch + 100-case OOD val --------
        print("\n=== Stage 0: Baselines (A_S0 none & default) on GEPA batch & OOD 2-svc val ===", flush=True)
        cand_texts: dict[str, str | None] = {"A_S0_base": None, **SEED_PLAYBOOKS}
        gepa_scores: dict[str, dict[str, Any]] = {}
        gepa_eps_map: dict[str, list[dict[str, Any]]] = {}

        for cid in ["A_S0_base"] + list(SEED_PLAYBOOKS.keys()):
            summ, eps = evaluate_candidate(
                base_url=base_url, served_model=a.base_model, cand_id=cid, prefix=cand_texts[cid],
                cases=gepa_batch, desks=desks, out_jsonl=gepa_eps_jsonl,
                reasoning_effort="default", k_runs=1, max_workers=a.max_workers,
            )
            gepa_scores[cid] = s5w._strip_internal(summ)
            gepa_eps_map[cid] = eps
            print(
                f"  [R0 {cid:26s}] pass^1={100*summ['pass_1']:5.1f}% | sms+ussd={100*summ['sms_ussd_pass_1']:5.1f}% "
                f"| state={100*summ['layer_rates']['state_ok']:5.1f}% | ch={100*summ['layer_rates']['channel_ok']:5.1f}% "
                f"| rew={summ['mean_reward']:.3f} | rtok={summ['mean_tokens_reasoning']:.0f}",
                flush=True,
            )
        _check_budget("GEPA_R0")

        # -------- Stage 1: Real Reflective GEPA Rounds 1 & 2 (Genetic-Pareto Trace Reflection) --------
        for rnd in (1, 2):
            print(f"\n=== Stage 1: Reflective GEPA Round {rnd} ===", flush=True)
            pool_scores = {k: v for k, v in gepa_scores.items() if k != "A_S0_base"}
            parents = select_pareto_parents(pool_scores, max_parents=2)
            print(f"  Pareto parents for Round {rnd}: {parents}", flush=True)

            children: dict[str, str] = {}
            focuses = ["balanced", "sms_ussd_precision"] if rnd == 1 else ["balanced", "state_and_disclosures"]
            for p_idx, pid in enumerate(parents):
                fails = [ep for ep in gepa_eps_map[pid] if not ep.get("passed")]
                focus = focuses[p_idx % len(focuses)]
                child_txt = reflect_and_mutate_playbook(
                    base_url=base_url, served_model=a.base_model,
                    parent_id=pid, parent_prefix=str(cand_texts[pid]),
                    parent_summary=gepa_scores[pid], failed_eps=fails,
                    cases_by_id=cases_by_id, focus_mode=focus,
                )
                if child_txt:
                    children[f"r{rnd}_mut_{p_idx+1}_{focus}"] = child_txt
            if len(parents) >= 2:
                cross_txt = crossover_playbooks(
                    base_url=base_url, served_model=a.base_model,
                    p1_id=parents[0], p1_txt=str(cand_texts[parents[0]]), p1_sum=gepa_scores[parents[0]],
                    p2_id=parents[1], p2_txt=str(cand_texts[parents[1]]), p2_sum=gepa_scores[parents[1]],
                )
                if cross_txt:
                    children[f"r{rnd}_crossover"] = cross_txt

            print(f"  Generated {len(children)} valid reflected children: {list(children.keys())}", flush=True)
            for cid, ctxt in children.items():
                cand_texts[cid] = ctxt
                summ, eps = evaluate_candidate(
                    base_url=base_url, served_model=a.base_model, cand_id=cid, prefix=ctxt,
                    cases=gepa_batch, desks=desks, out_jsonl=gepa_eps_jsonl,
                    reasoning_effort="default", k_runs=1, max_workers=a.max_workers,
                )
                gepa_scores[cid] = s5w._strip_internal(summ)
                gepa_eps_map[cid] = eps
                print(
                    f"  [R{rnd} {cid:26s}] words={len(ctxt.split()):3d} | pass^1={100*summ['pass_1']:5.1f}% "
                    f"| sms+ussd={100*summ['sms_ussd_pass_1']:5.1f}% | state={100*summ['layer_rates']['state_ok']:5.1f}% "
                    f"| ch={100*summ['layer_rates']['channel_ok']:5.1f}% | rew={summ['mean_reward']:.3f}",
                    flush=True,
                )
            _check_budget(f"GEPA_R{rnd}")

        # Pick top-2 playbooks on 64-case batch, verify both on full 120-case dev_8svc to pick final S1_work!
        ranked_cands = sorted(
            [k for k in gepa_scores if k != "A_S0_base"],
            key=lambda c: (gepa_scores[c]["pass_1"], gepa_scores[c]["sms_ussd_pass_1"], gepa_scores[c]["mean_reward"]),
            reverse=True,
        )
        top2 = ranked_cands[:2]
        print(f"\n=== Verifying Top-2 GEPA Candidates on Full work_dev_8svc (120 cases): {top2} ===", flush=True)
        dev_full_scores: dict[str, dict[str, Any]] = {}
        dev_full_jsonl = out_dir / "dev_8svc_full_episodes.jsonl"
        for cid in ["A_S0_base", "r0_step5_legacy"] + [c for c in top2 if c != "r0_step5_legacy"]:
            summ, _ = evaluate_candidate(
                base_url=base_url, served_model=a.base_model, cand_id=f"dev_{cid}", prefix=cand_texts[cid],
                cases=dev_8svc, desks=desks, out_jsonl=dev_full_jsonl,
                reasoning_effort="default", k_runs=1, max_workers=a.max_workers,
            )
            dev_full_scores[cid] = s5w._strip_internal(summ)
            print(
                f"  [dev_8svc {cid:26s}] pass^1={100*summ['pass_1']:5.1f}% | sms+ussd={100*summ['sms_ussd_pass_1']:5.1f}% "
                f"| state={100*summ['layer_rates']['state_ok']:5.1f}% | ch={100*summ['layer_rates']['channel_ok']:5.1f}%",
                flush=True,
            )

        winning_id = max(
            [c for c in dev_full_scores if c != "A_S0_base"],
            key=lambda c: (dev_full_scores[c]["pass_1"], dev_full_scores[c]["sms_ussd_pass_1"], dev_full_scores[c]["mean_reward"]),
        )
        winning_prefix = str(cand_texts[winning_id])
        print(f"\n>>> WINNING S1 GEPA WORK PLAYBOOK: {winning_id} ({len(winning_prefix.split())} words) <<<", flush=True)

        # Save frozen S1_work JSON immediately
        s1_payload = {
            "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "base_model": a.base_model,
            "winning_candidate_id": winning_id,
            "word_count": len(winning_prefix.split()),
            "prefix": winning_prefix,
            "all_candidates_text": {k: v for k, v in cand_texts.items() if v is not None},
            "gepa_64_scores": gepa_scores,
            "dev_8svc_120_scores": dev_full_scores,
        }
        (out_dir / "s1_gepa_work_winner.json").write_text(json.dumps(s1_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        # -------- Evaluate A_S0 (none & default), old S1, and winning S1_work on held-out 100-case OOD 2-svc val (k=2) --------
        print("\n=== Evaluating Baselines & Winning S1 on Held-Out 2-Service OOD Val (100 cases, k=2) ===", flush=True)
        ood_scores: dict[str, dict[str, Any]] = {}
        ood_configs = [
            ("A_S0_ood", None, "none"),
            ("A_S0_ood", None, "default"),
            ("A_S1_legacy_ood", SEED_PLAYBOOKS["r0_step5_legacy"], "default"),
            ("A_S1_gepa_work_ood", winning_prefix, "none"),
            ("A_S1_gepa_work_ood", winning_prefix, "default"),
        ]
        for lbl, pref, eff in ood_configs:
            summ, _ = evaluate_candidate(
                base_url=base_url, served_model=a.base_model, cand_id=lbl, prefix=pref,
                cases=ood_2svc, desks=desks, out_jsonl=ood_eps_jsonl,
                reasoning_effort=eff, k_runs=2, max_workers=a.max_workers,
            )
            key = f"{lbl}|{eff}"
            ood_scores[key] = s5w._strip_internal(summ)
            print(
                f"  [OOD 2-svc {key:28s}] pass^1={100*summ['pass_1']:5.1f}% pass^2={100*summ['pass_2']:5.1f}% "
                f"| sms+ussd={100*summ['sms_ussd_pass_1']:5.1f}% | state={100*summ['layer_rates']['state_ok']:5.1f}% "
                f"| ch={100*summ['layer_rates']['channel_ok']:5.1f}% | rtok={summ['mean_tokens_reasoning']:.0f}",
                flush=True,
            )
        _check_budget("OOD_VAL_S0_S1")

        # -------- Stage 2: Collect S2b On-Policy Context-Distilled RFT Rollouts on 8-svc train --------
        rft_stats: dict[str, Any] = {}
        if not a.skip_rft_rollouts:
            print(f"\n=== Stage 2: Collecting S2b On-Policy Context-Distilled RFT Rollouts (up to {a.max_rft_cases} 8-svc cases) ===", flush=True)
            rft_stats = collect_onpolicy_rft_rollouts(
                base_url=base_url,
                served_model=a.base_model,
                train_cases=train_8svc,
                desks=desks,
                s1_prefix=winning_prefix,
                out_trajs_jsonl=out_dir / "s2b_onpolicy_rft_8svc.jsonl",
                out_stats_json=out_dir / "s2b_rollout_stats.json",
                g_max=a.g_max,
                target_passes_per_case=2,
                self_correct_fails=True,
                max_workers=a.max_workers,
                max_cases=a.max_rft_cases,
            )
            print(f"[Stage 2 DONE] {json.dumps(rft_stats, indent=2)}", flush=True)

        elapsed_s = time.perf_counter() - t_pod0
        final_report = {
            "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "base_model": a.base_model,
            "gpu": gpu_used,
            "pod_cost_per_hr": cost_hr,
            "pod_elapsed_s": round(elapsed_s, 2),
            "est_pod_usd": round((elapsed_s / 3600.0) * cost_hr, 4),
            "winning_s1_id": winning_id,
            "winning_s1_words": len(winning_prefix.split()),
            "winning_s1_prefix": winning_prefix,
            "gepa_64_scores": gepa_scores,
            "dev_8svc_120_scores": dev_full_scores,
            "ood_2svc_100_k2_scores": ood_scores,
            "s2b_rft_rollout_stats": rft_stats,
        }
        (out_dir / "option_c_gepa_rft_report.json").write_text(
            json.dumps(final_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"\n[OptionC GEPA+RFT COMPLETE] elapsed={elapsed_s:.1f}s est_gpu=${final_report['est_pod_usd']:.2f}", flush=True)
        return 0
    finally:
        if pod_id:
            print(f"[OptionC GEPA+RFT] Terminating pod {pod_id}...", flush=True)
            try:
                runpod_gpu.terminate_pod(pod_id)
                print(f"[OptionC GEPA+RFT] Pod {pod_id} terminated cleanly.", flush=True)
            except Exception as exc:
                print(f"WARNING: failed to terminate pod {pod_id}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
