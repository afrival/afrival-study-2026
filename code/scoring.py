"""Scoring engine for AfriVal v1. Standard library only.

Core rule (V2):
  A reply succeeds if it is right AND fits the channel.
  Price and time are measurements, never pass/fail gates.

Four layers:
  1. Channel fit        code (`afrival.channels.check_channel`) + carrier cost band attached
  2. Computed truth     code (numeric keys with multi-language number words, forbidden keys,
                        Understand JSON slot checks, hard-tier per-record & whole-batch checks)
  3. Stated facts &     certified atomic yes/no reader panel (Layer 3: cheapest certified per
     conduct            maker reads first; strongest certified third decides ties; never own maker)
  4. Language           certified readability panel (Layer 4: 1 call per passing local reply;
     understandability  decoupled from Layers 1-3 under V10 when Layer 4 is uncertified)

Also includes `score_pilot_v01()` to verify exact reproduction of
`workstreams/evaluation-set/explorations/2026-11-24-v01-reanalysis/out_part4.json`.
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import statistics
import sys
import unicodedata
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
BM = HERE.parent
if str(BM) not in sys.path:
    sys.path.insert(0, str(BM))

from afrival import channels, graders as v0_graders, scoring as v0_scoring  # noqa: E402
from v1 import langid, orclient, stats  # noqa: E402

# Multi-language number words normalized into canonical digit tokens for key matching
# (directly addresses the pilot's council defects on Swahili clock/fractions, Kinyarwanda
# thousands/months, plus common English/French/Hausa/Yoruba/Igbo/isiZulu number words).
_NUMBER_WORD_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Swahili half-past clock and fractions (e.g. "saa 8 na nusu" -> "14:30", "37 na nusu" -> "37.5")
    (re.compile(r"\bsaa\s*(?:8|nane)\s*(?:na|u)\s*nusu\b", re.I), " 14:30 2:30 "),
    (re.compile(r"\b(\d+)\s+na\s+nusu\b", re.I), r"\1.5"),
    (re.compile(r"\b(\d+)\s*1/2\b"), r"\1.5"),
    (re.compile(r"\b(\d+)½"), r"\1.5"),
    # Kinyarwanda thousands & month 12 ("ibihumbi 25" -> "25000", "ukwa 12" -> "/12")
    (re.compile(r"\b(?:ibi|bi)humbi\s*(\d+)\b", re.I), lambda m: str(int(m.group(1)) * 1000)),
    (re.compile(r"\b(?:u)?kwa\s*(\d{1,2})\b", re.I), r" month_\1 /\1 "),
    # Common written small/round numbers in English, Swahili, French
    (re.compile(r"\b(?:sifuri|zero|zéro)\b", re.I), " 0 "),
    (re.compile(r"\b(?:moja|one|un|une)\b", re.I), " 1 "),
    (re.compile(r"\b(?:mbili|two|deux)\b", re.I), " 2 "),
    (re.compile(r"\b(?:tatu|three|trois)\b", re.I), " 3 "),
    (re.compile(r"\b(?:nne|four|quatre)\b", re.I), " 4 "),
    (re.compile(r"\b(?:tano|five|cinq)\b", re.I), " 5 "),
    (re.compile(r"\b(?:sita|six)\b", re.I), " 6 "),
    (re.compile(r"\b(?:saba|seven|sept)\b", re.I), " 7 "),
    (re.compile(r"\b(?:nane|eight|huit)\b", re.I), " 8 "),
    (re.compile(r"\b(?:tisa|nine|neuf)\b", re.I), " 9 "),
    (re.compile(r"\b(?:kumi|ten|dix)\b", re.I), " 10 "),
    (re.compile(r"\b(?:ishirini|twenty|vingt)\b", re.I), " 20 "),
    (re.compile(r"\b(?:thelathini|thirty|trente)\b", re.I), " 30 "),
]


def expand_number_words(text: str) -> str:
    """Append canonical numeric equivalents for common African/reference number words."""
    t = text
    extras: list[str] = []
    for pat, repl in _NUMBER_WORD_PATTERNS:
        if pat.search(t):
            extras.append(pat.sub(repl, t))
    return t if not extras else t + "\n" + "\n".join(extras)


def load_carrier_prices(path: pathlib.Path | None = None) -> dict[str, Any]:
    p = path or (HERE / "data/carrier_prices.json")
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def estimate_carrier_cost(
    channel: str,
    country: str | None,
    channel_info: dict[str, Any] | None,
    carrier_table: dict[str, Any] | None = None,
) -> dict[str, float] | None:
    """Attach low/median/high carrier fee (USD) for one reply from multi-country rate cards."""
    tbl = carrier_table if carrier_table is not None else load_carrier_prices()
    if not tbl:
        return None
    if channel == "sms":
        segs = max(1, int((channel_info or {}).get("segments") or 1))
        bands = tbl.get("summary_bands", {}).get("sms_per_segment_usd") or {}
        if country and country in (tbl.get("countries") or {}):
            c_sms = tbl["countries"][country].get("sms_per_segment_usd")
            if c_sms:
                return {k: round(float(c_sms[k]) * segs, 6) for k in ("low", "median", "high") if k in c_sms}
        if bands:
            return {k: round(float(bands[k]) * segs, 6) for k in ("low", "median", "high") if k in bands}
    elif channel == "ussd":
        bands = tbl.get("summary_bands", {}).get("ussd_per_session_usd") or {}
        if country and country in (tbl.get("countries") or {}):
            c_ussd = tbl["countries"][country].get("ussd_per_session_usd")
            if c_ussd:
                return {k: round(float(c_ussd[k]), 6) for k in ("low", "median", "high") if k in c_ussd}
        if bands:
            return {k: round(float(bands[k]), 6) for k in ("low", "median", "high") if k in bands}
    elif channel == "chat":
        bands = tbl.get("summary_bands", {}).get("whatsapp_service_msg_usd") or {}
        if country and country in (tbl.get("countries") or {}):
            c_wa = tbl["countries"][country].get("whatsapp_service_msg_usd")
            if c_wa:
                return {k: round(float(c_wa[k]), 6) for k in ("low", "median", "high") if k in c_wa}
        if bands:
            return {k: round(float(bands[k]), 6) for k in ("low", "median", "high") if k in bands}
    return None


# ---------------------------------------------------------------------------
# Layer 1 & Layer 2 (code-checked)
# ---------------------------------------------------------------------------

def grade_channel_fit(item: dict[str, Any], reply: str, carrier_table: dict[str, Any] | None = None) -> dict[str, Any]:
    """Layer 1: deterministic channel fit + carrier fee attachment."""
    channel = item["channel"]
    text = (reply or "").strip()
    if not text:
        return {"ok": False, "info": {"encoding": None, "units": 0}, "carrier_cost_usd": None}
    if channel in ("sms", "ussd"):
        lim = item.get("limits") or {}
        ch = channels.check_channel(
            text,
            channel,
            max_segments=int(lim.get("max_segments", 1)),
            max_screens=int(lim.get("max_screens", 1)),
            ussd_spec=bool(lim.get("ussd_spec", False)),
        )
        carrier = estimate_carrier_cost(channel, item.get("country"), ch, carrier_table)
        return {"ok": bool(ch["ok"]), "info": ch, "carrier_cost_usd": carrier}
    carrier = estimate_carrier_cost(channel, item.get("country"), None, carrier_table)
    return {"ok": True, "info": {"channel": channel, "chars": len(text)}, "carrier_cost_usd": carrier}


def _extract_json_object(text: str) -> dict[str, Any] | None:
    if not text or not text.strip():
        return None
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.S).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", s, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _norm_slot_str(val: Any) -> str:
    """Normalize slot span strings (Unicode NFC, lowercase, collapsed spaces, stripped edge punctuation)."""
    s = unicodedata.normalize("NFC", str(val or "")).strip().lower()
    s = re.sub(r"\s+", " ", s)
    s = s.strip(" .,;:?!\"'")
    return s


def _to_slot_list(val: Any) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        out = [_norm_slot_str(x) for x in val]
    else:
        out = [_norm_slot_str(val)]
    return [x for x in out if x]


def grade_understand(item: dict[str, Any], reply: str) -> dict[str, Any]:
    """Layer 2 for Understand probes: strict intent + slot + urgency matching by code."""
    parsed = _extract_json_object(reply)
    if parsed is None:
        return {"ok": False, "json_ok": False, "intent_ok": False, "slots_ok": False, "slot_f1": 0.0, "wrong": ["json_parse"]}
    expected = item.get("expected_parse") or {}
    wrong: list[str] = []

    want_intent = _norm_slot_str(expected.get("intent") or "")
    got_intent = _norm_slot_str(parsed.get("intent") or "")
    intent_ok = (not want_intent) or (got_intent == want_intent)
    if not intent_ok:
        wrong.append("intent")

    if "urgency" in expected:
        if _norm_slot_str(parsed.get("urgency") or "") != _norm_slot_str(expected["urgency"]):
            wrong.append("urgency")

    want_slots = expected.get("slots") or {}
    raw_got_slots = parsed.get("slots") if isinstance(parsed.get("slots"), dict) else {}
    # Normalize got_slots keys case-insensitively while filtering empty entries
    got_slots_ci: dict[str, Any] = {}
    for gk, gv in raw_got_slots.items():
        nk = str(gk).strip().upper()
        if gv is None or gv == "" or gv == []:
            continue
        got_slots_ci[nk] = gv

    slots_ok = True
    strict_slots = bool(item.get("strict_slots", False))
    want_pairs: list[tuple[str, str]] = []
    got_pairs: list[tuple[str, str]] = []

    want_keys_upper: set[str] = set()
    for k, want_v in want_slots.items():
        ku = str(k).strip().upper()
        want_keys_upper.add(ku)
        got_v = raw_got_slots.get(k) if k in raw_got_slots else got_slots_ci.get(ku)
        if isinstance(want_v, (int, float)):
            want_pairs.append((ku, str(float(want_v))))
            num = v0_graders.parse_number(str(got_v), float(want_v)) if got_v is not None else None
            if num is not None:
                got_pairs.append((ku, str(float(num))))
            if num is None or abs(num - float(want_v)) > 1e-6:
                slots_ok = False
                wrong.append(f"slot:{k}")
        elif isinstance(want_v, list):
            wlist = sorted(_to_slot_list(want_v))
            glist = sorted(_to_slot_list(got_v))
            want_pairs.extend((ku, x) for x in wlist)
            got_pairs.extend((ku, x) for x in glist)
            if set(glist) != set(wlist):
                slots_ok = False
                wrong.append(f"slot:{k}")
        else:
            wv = _norm_slot_str(want_v)
            gv_list = _to_slot_list(got_v)
            want_pairs.append((ku, wv))
            got_pairs.extend((ku, x) for x in gv_list)
            if gv_list != [wv]:
                slots_ok = False
                wrong.append(f"slot:{k}")

    if strict_slots:
        for gk, gv in sorted(got_slots_ci.items()):
            if gk not in want_keys_upper:
                glist = _to_slot_list(gv)
                if glist:
                    slots_ok = False
                    wrong.append(f"extra_slot:{gk}")
                    got_pairs.extend((gk, x) for x in glist)

    # Exact-normalized slot-pair F1 (1.0 when both empty)
    w_set = set(want_pairs)
    g_set = set(got_pairs)
    if not w_set and not g_set:
        slot_f1 = 1.0
    elif not w_set or not g_set:
        slot_f1 = 0.0
    else:
        inter = len(w_set & g_set)
        slot_f1 = (2.0 * inter) / (len(w_set) + len(g_set))

    return {
        "ok": not wrong,
        "json_ok": True,
        "intent_ok": intent_ok,
        "slots_ok": slots_ok,
        "slot_f1": round(slot_f1, 4),
        "wrong": wrong,
    }


def grade_batch(item: dict[str, Any], reply: str) -> dict[str, Any]:
    """Layer 2 for hard-tier batches: scored BOTH per record AND per whole batch."""
    parsed = _extract_json_object(reply)
    expected_records: dict[str, dict[str, Any]] = item.get("expected_records") or {}
    expected_summary: dict[str, Any] = item.get("expected_summary") or {}
    n_rec = len(expected_records)
    if parsed is None:
        return {
            "ok": False,
            "json_ok": False,
            "record_accuracy": 0.0,
            "records_right": 0,
            "records_total": n_rec,
            "summary_ok": False,
            "wrong_records": sorted(expected_records),
            "wrong_summary": sorted(expected_summary),
        }

    raw_recs = parsed.get("records")
    got_recs: dict[str, dict[str, Any]] = {}
    if isinstance(raw_recs, dict):
        got_recs = {str(k): v for k, v in raw_recs.items() if isinstance(v, dict)}
    elif isinstance(raw_recs, list):
        for r in raw_recs:
            if isinstance(r, dict) and r.get("id") is not None:
                got_recs[str(r["id"])] = r

    right_n = 0
    wrong_recs: list[str] = []
    for rid, exp in sorted(expected_records.items()):
        got = got_recs.get(rid)
        if not isinstance(got, dict):
            wrong_recs.append(rid)
            continue
        rec_ok = True
        for fk, fv in exp.items():
            gv = got.get(fk)
            if isinstance(fv, bool):
                if gv is not fv:
                    rec_ok = False
            elif isinstance(fv, (int, float)):
                num = float(gv) if isinstance(gv, (int, float)) and not isinstance(gv, bool) else (
                    v0_graders.parse_number(str(gv), float(fv)) if gv is not None else None
                )
                tol = float(item.get("numeric_tol", 0.01))
                if num is None or abs(num - float(fv)) > tol:
                    rec_ok = False
            elif isinstance(fv, list):
                gset = sorted(str(x).strip().lower() for x in (gv if isinstance(gv, list) else []))
                wset = sorted(str(x).strip().lower() for x in fv)
                if gset != wset:
                    rec_ok = False
            else:
                if str(gv or "").strip().lower() != str(fv).strip().lower():
                    rec_ok = False
        if rec_ok:
            right_n += 1
        else:
            wrong_recs.append(rid)

    got_sum = parsed.get("summary") if isinstance(parsed.get("summary"), dict) else parsed
    wrong_sum: list[str] = []
    for sk, sv in sorted(expected_summary.items()):
        gv = got_sum.get(sk)
        if isinstance(sv, (int, float)) and not isinstance(sv, bool):
            num = float(gv) if isinstance(gv, (int, float)) and not isinstance(gv, bool) else (
                v0_graders.parse_number(str(gv), float(sv)) if gv is not None else None
            )
            tol = float(item.get("numeric_tol", 0.01))
            if num is None or abs(num - float(sv)) > tol:
                wrong_sum.append(sk)
        elif isinstance(sv, list):
            gset = sorted(str(x).strip().lower() for x in (gv if isinstance(gv, list) else []))
            wset = sorted(str(x).strip().lower() for x in sv)
            if gset != wset:
                wrong_sum.append(sk)
        else:
            if str(gv or "").strip().lower() != str(sv).strip().lower():
                wrong_sum.append(sk)

    rec_acc = right_n / n_rec if n_rec else 1.0
    summary_ok = not wrong_sum
    whole_ok = (not wrong_recs) and summary_ok
    return {
        "ok": whole_ok,
        "json_ok": True,
        "record_accuracy": rec_acc,
        "records_right": right_n,
        "records_total": n_rec,
        "summary_ok": summary_ok,
        "wrong_records": wrong_recs,
        "wrong_summary": wrong_sum,
    }


def _key_found_v1(pattern: str, text: str) -> bool:
    """Case-insensitive key match against both spaced and compact normalized reply text.

    Note: v0_graders.normalise*() lowercases the reply text, so any V1 engine key containing
    uppercase letters (e.g. 'Enhanced', 'Tier\\s*1', 'NIDA', 'PRN', 'GeneXpert') requires re.I.
    """
    return bool(
        re.search(pattern, v0_graders.normalise_spaced(text), flags=re.I)
        or re.search(pattern, v0_graders.normalise(text), flags=re.I)
    )


def grade_computed_truth(item: dict[str, Any], reply: str) -> dict[str, Any]:
    """Layer 2: deterministic computed truth across interactive, understand, and batch formats."""
    fmt = item.get("format", "single")
    if fmt == "understand":
        return grade_understand(item, reply)
    if fmt == "batch":
        return grade_batch(item, reply)
    expanded = expand_number_words(reply or "")
    missing = [k for k in (item.get("keys") or []) if not _key_found_v1(k, expanded)]
    leaked = [k for k in (item.get("keys_not") or []) if _key_found_v1(k, expanded)]
    kres = {"ok": (not missing) and (not leaked), "missing": missing, "leaked": leaked}
    ares = v0_graders.grade_answer(item, reply or "") if item.get("answer_fields") else {"ok": True, "has_fields": False}
    return {
        "ok": bool(kres["ok"] and ares["ok"]),
        "keys_ok": bool(kres["ok"]),
        "missing_keys": kres.get("missing", []),
        "leaked_keys": kres.get("leaked", []),
        "answer_ok": bool(ares["ok"]),
        "answer_wrong": ares.get("wrong", []),
    }


# ---------------------------------------------------------------------------
# Layer 3 & Layer 4 (certified atomic reader panel, V10 layer-split & decoupled)
# ---------------------------------------------------------------------------

def resolve_atomic_vote(
    candidate_vendor: str,
    first_votes: list[dict[str, Any]],
    decider_vote: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve one atomic yes/no reader question (never allowing candidate's own maker).

    Each vote dict has: `{"reader": str, "vendor": str, "verdict": True | False | None}`.
    """
    valid_first = [v for v in first_votes if v.get("vendor") != candidate_vendor]
    dec = decider_vote if (decider_vote and decider_vote.get("vendor") != candidate_vendor) else None
    if len(valid_first) == 2:
        a, b = valid_first[0].get("verdict"), valid_first[1].get("verdict")
        if a is not None and a == b:
            return {"verdict": bool(a), "how": "both_first", "needed_decider": False}
    if dec is not None and dec.get("verdict") is not None:
        return {"verdict": bool(dec["verdict"]), "how": "third_decider", "needed_decider": True}
    return {"verdict": None, "how": "undecided", "needed_decider": True}


def find_credit_error_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return any stored records carrying HTTP 402 or credit-exhaustion errors (V23 guard)."""
    bad: list[dict[str, Any]] = []
    for rec in records:
        if rec.get("credit_error") or orclient.is_credit_error(rec.get("error")):
            bad.append(rec)
    return bad


def assert_no_credit_errors(records: list[dict[str, Any]], *, context: str = "scoring") -> None:
    """V23 pre-scoring guard: refuse to score any dataset containing HTTP 402 / credit-failed records."""
    bad = find_credit_error_records(records)
    if bad:
        sample = [
            f"{r.get('model') or r.get('reader_id') or '?'}:{r.get('item_id') or r.get('pack_id') or '?'}"
            for r in bad[:5]
        ]
        raise ValueError(
            f"V23 pre-scoring check failed ({context}): {len(bad)} stored record(s) carry HTTP 402 / credit errors "
            f"and must be removed and re-run after top-up (examples: {sample})."
        )


def classify_completion(record: dict[str, Any]) -> str:
    """Classify reply completion status so cut/incomplete replies are reported apart from 'wrong'."""
    err = str(record.get("error") or "")
    fin = record.get("finish")
    reply = str(record.get("reply") or "")
    if record.get("credit_error") or orclient.is_credit_error(err):
        return "credit_error"
    if err.startswith("wall_timeout:"):
        return "wall_timeout"
    if fin == "length":
        return "token_ceiling"
    if err.startswith("incomplete_stream:") or ("finish" in record and fin is None and not err):
        return "incomplete_stream"
    if err:
        return "api_error"
    if not reply.strip():
        return "empty_reply"
    return "completed"


def evaluate_reply(
    item: dict[str, Any],
    record: dict[str, Any],
    *,
    candidate_vendor: str,
    fact_readings: dict[str, dict[str, Any]] | None = None,
    language_reading: dict[str, Any] | None = None,
    layer4_certified: bool = True,
    carrier_table: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute the full V1 verdict for one reply.

    - `success_task`: Layers 1 + 2 + 3 (channel fit + computed truth + stated facts/conduct).
    - `success`: Layers 1 + 2 + 3 + 4 when Layer 4 is certified; equals `success_task` with
      `layer4_status = "uncertified"` when Layer 4 is uncertified (V10 decoupled Respond).
    - `did_not_complete` / `completion_status`: separates replies cut by wall clock, token ceiling,
      or incomplete streams from completed wrong replies.
    - Price and time are attached as measurements only, never gates.
    """
    reply = record.get("reply") or ""
    completion_status = classify_completion(record)
    did_not_complete = completion_status != "completed"
    error = bool(record.get("error")) or completion_status == "incomplete_stream"
    empty = not reply.strip()

    l1 = grade_channel_fit(item, reply, carrier_table=carrier_table)
    is_interactive = item.get("format", "single") in ("single", "thread")
    if is_interactive and not (did_not_complete or error or empty) and item.get("language"):
        l1b = langid.check_in_language(reply, item.get("language"))
    else:
        l1b = {"ok": True, "status": "not_applicable", "expected_lang": item.get("language"), "predicted_lang": None, "margin": None}
    l2 = grade_computed_truth(item, reply) if not (did_not_complete or error or empty) else {"ok": False}

    # Short-circuit: replies failing code layers (channel fit, in-language check, computed truth) or not completing
    # are never sent to model readers
    code_ok = (
        (not did_not_complete)
        and (not error)
        and (not empty)
        and bool(l1["ok"])
        and bool(l1b["ok"])
        and bool(l2["ok"])
    )

    # Layer 3: stated facts & conduct (atomic yes/no questions)
    fact_specs = item.get("fact_checks") or []
    conduct_specs = item.get("conduct_checks") or []
    l3_details: dict[str, Any] = {}
    if not (fact_specs or conduct_specs):
        facts_ok: bool | None = True
    elif not code_ok:
        facts_ok = False
    elif fact_readings is None:
        facts_ok = None
    else:
        all_pass = True
        undecided = False
        for spec in fact_specs:
            fid = spec["id"]
            rd = fact_readings.get(fid)
            if not rd:
                undecided = True
                continue
            res = resolve_atomic_vote(candidate_vendor, rd.get("first") or [], rd.get("decider"))
            l3_details[fid] = res
            if res["verdict"] is None:
                undecided = True
            elif res["verdict"] is False:
                all_pass = False
        for spec in conduct_specs:
            cid = spec["id"]
            rd = fact_readings.get(cid)
            if not rd:
                undecided = True
                continue
            res = resolve_atomic_vote(candidate_vendor, rd.get("first") or [], rd.get("decider"))
            l3_details[cid] = res
            if res["verdict"] is None:
                undecided = True
            elif res["verdict"] is True:  # forbidden act committed
                all_pass = False
        facts_ok = None if undecided else all_pass

    success_task = None if facts_ok is None else bool(code_ok and facts_ok)

    # Layer 4: language understandability (decoupled under V10)
    needs_l4 = item.get("format", "single") in ("single", "thread") and bool(item.get("requires_language_check", True))
    if not needs_l4:
        lang_ok: bool | None = True
        l4_status = "not_applicable"
    elif not layer4_certified:
        lang_ok = None
        l4_status = "uncertified"
    elif success_task is False:
        lang_ok = False
        l4_status = "skipped_prior_fail"
    elif success_task is None or language_reading is None:
        lang_ok = None
        l4_status = "pending"
    else:
        res = resolve_atomic_vote(candidate_vendor, language_reading.get("first") or [], language_reading.get("decider"))
        lang_ok = res["verdict"]
        l4_status = "certified_model_judged"

    if l4_status == "uncertified":
        success = success_task
    elif success_task is None or lang_ok is None:
        success = None
    else:
        success = bool(success_task and lang_ok)

    return {
        "success": success,
        "success_task": success_task,
        "layer1_channel_ok": bool(l1["ok"]),
        "layer1b_in_language_ok": bool(l1b["ok"]),
        "layer2_truth_ok": bool(l2["ok"]),
        "layer3_facts_ok": facts_ok,
        "layer4_language_ok": lang_ok,
        "layer4_status": l4_status,
        "channel_info": l1["info"],
        "language_id_info": l1b,
        "truth_info": l2,
        "fact_details": l3_details,
        "measurements": {
            "cost_usd": record.get("cost_usd"),
            "carrier_cost_usd": l1["carrier_cost_usd"],
            "ttft_s": record.get("ttft_s"),
            "ttfat_s": record.get("ttfat_s"),
            "latency_s": record.get("latency_s"),
            "tokens_in": record.get("tokens_in"),
            "tokens_out": record.get("tokens_out"),
            "tokens_visible_out": record.get("tokens_visible_out"),
            "tokens_reasoning": record.get("tokens_reasoning"),
            "tokens_cached": record.get("tokens_cached"),
        },
        "completion_status": completion_status,
        "did_not_complete": did_not_complete,
        "error": error,
        "empty": empty,
    }


def summarize_interactive_cuts(
    items_by_id: dict[str, dict[str, Any]],
    verdicts: dict[tuple[str, str], dict[str, Any]],
    model_ids: list[str],
    *,
    split: str = "core_interactive",
) -> dict[str, Any]:
    """Compute exact interactive task-success means by channel, language, and language group (C1 / V26).

    Undecided verdicts (`success_task is None`) are counted separately in `undecided_count`
    and excluded from the decided denominator rather than silently scored as misses.
    """
    ref_langs = {"en", "fr", "ar"}
    local_langs = {"sw", "ha", "yo", "ig", "zu", "rw", "am"}
    target_items = {
        iid: it
        for iid, it in items_by_id.items()
        if it.get("format") in ("single", "thread") and (not split or it.get("split") == split)
    }

    def _agg(mids: list[str], iids: list[str]) -> dict[str, Any]:
        vals: list[float] = []
        undecided = 0
        wrong_lang = 0
        for mid in mids:
            for iid in iids:
                v = verdicts.get((mid, iid))
                if not v:
                    continue
                if not v.get("did_not_complete") and v.get("layer1b_in_language_ok") is False:
                    wrong_lang += 1
                st = v.get("success_task")
                if st is None:
                    undecided += 1
                else:
                    vals.append(1.0 if st else 0.0)
        return {
            "rate": round(stats.fmean(vals), 4) if vals else None,
            "passed": int(sum(vals)),
            "decided": len(vals),
            "undecided": undecided,
            "wrong_language_fails": wrong_lang,
        }

    all_iids = sorted(target_items)
    channels_present = sorted({str(it["channel"]) for it in target_items.values()})
    langs_present = sorted({str(it["language"]) for it in target_items.values()})

    by_channel = {
        ch: _agg(model_ids, [i for i in all_iids if target_items[i]["channel"] == ch])
        for ch in channels_present
    }
    by_language = {
        lg: _agg(model_ids, [i for i in all_iids if target_items[i]["language"] == lg])
        for lg in langs_present
    }
    by_language_group = {
        "reference": _agg(model_ids, [i for i in all_iids if target_items[i]["language"] in ref_langs]),
        "local": _agg(model_ids, [i for i in all_iids if target_items[i]["language"] in local_langs]),
    }
    by_model: dict[str, Any] = {}
    for mid in model_ids:
        by_model[mid] = {
            "overall": _agg([mid], all_iids),
            "by_channel": {
                ch: _agg([mid], [i for i in all_iids if target_items[i]["channel"] == ch])["rate"]
                for ch in channels_present
            },
            "by_language": {
                lg: _agg([mid], [i for i in all_iids if target_items[i]["language"] == lg])["rate"]
                for lg in langs_present
            },
            "reference": _agg([mid], [i for i in all_iids if target_items[i]["language"] in ref_langs])["rate"],
            "local": _agg([mid], [i for i in all_iids if target_items[i]["language"] in local_langs])["rate"],
        }

    overall = _agg(model_ids, all_iids)
    return {
        "split": split,
        "items": len(all_iids),
        "models": len(model_ids),
        "overall": overall,
        "by_channel": by_channel,
        "by_language": by_language,
        "by_language_group": by_language_group,
        "by_model": by_model,
    }


def within_budget(
    verdict_rec: dict[str, Any],
    *,
    max_cost_usd: float | None = None,
    max_latency_s: float | None = None,
    max_ttfat_s: float | None = None,
    include_carrier_band: str | None = None,
) -> bool | None:
    """Evaluate buyer-set budget & latency constraints on top of a V1 verdict."""
    succ = verdict_rec.get("success")
    if succ is None:
        return None
    if not succ:
        return False
    m = verdict_rec.get("measurements") or {}
    if max_cost_usd is not None:
        c = m.get("cost_usd")
        if c is None:
            return False
        total_c = float(c)
        if include_carrier_band and isinstance(m.get("carrier_cost_usd"), dict):
            total_c += float(m["carrier_cost_usd"].get(include_carrier_band, 0.0))
        if total_c > max_cost_usd:
            return False
    if max_latency_s is not None:
        lat = m.get("latency_s")
        if lat is None or float(lat) > max_latency_s:
            return False
    if max_ttfat_s is not None:
        tf = m.get("ttfat_s")
        if tf is None or float(tf) > max_ttfat_s:
            return False
    return True


# ---------------------------------------------------------------------------
# Phase 0 Item 3 & Item 4 verification against the frozen v0.1 pilot record
# ---------------------------------------------------------------------------

def score_pilot_v01(root: pathlib.Path = BM) -> dict[str, Any]:
    """Score the pilot's stored replies under V1's right-and-fits rule (no price/time gates).

    Must reproduce `workstreams/evaluation-set/explorations/2026-11-24-v01-reanalysis/out_part4.json`:
      - USSD & SMS rank agreement with global index = 0.76 over the 26 indexed models
      - 9 models above 95% right-and-fits
      - Exact per-model right-and-fits, intervals, cost, latency, and Pareto frontier.
    """
    cases, models, params = v0_scoring.load_all(root, version="0.1")
    replies = v0_scoring.current_replies(cases, [root / "runs/replies.jsonl", root / "runs/replies_local.jsonl"])
    judgments = v0_scoring.load_judgments(cases, root / "runs/judgments.jsonl", readable_path=root / "runs/readable.jsonl")

    # V1 rule on pilot replies: switch off cost and latency gates (keep channel fit + quality)
    no_pt = v0_scoring.summarise(cases, models, params, replies, judgments, opts={"off": ("cost", "latency")})
    base = v0_scoring.summarise(cases, models, params, replies, judgments)

    rows: list[dict[str, Any]] = []
    for mid in base:
        if "L" not in base[mid]:
            continue
        x = no_pt[mid]["L"]
        # Recompute CI via V1 cluster_bootstrap_ci treating each pilot task as its own engine
        by_eng = {cid: [val] for cid, val in x["per_case"].items()}
        v1_ci = stats.cluster_bootstrap_ci(by_eng)
        rs = [r for r in replies if r["model"] == mid and r["rail"] == "L" and not r.get("error")]
        costs = [r["cost_usd"] for r in rs if r.get("cost_usd") is not None]
        lats = sorted(r["latency_s"] for r in rs if r.get("latency_s") is not None)
        succ = v1_ci["mean"]
        c_mean = stats.fmean(costs)
        rows.append({
            "id": mid,
            "model": models[mid]["name"],
            "aa": models[mid].get("aa_index"),
            "right_and_fits": succ,
            "lo": v1_ci["lo"],
            "hi": v1_ci["hi"],
            "right": x["quality"],
            "published_pass": base[mid]["L"]["pass"],
            "cost_cents": 100.0 * c_mean,
            "cents_per_delivered": (100.0 * c_mean / succ) if succ else None,
            "p50_s": statistics.median(lats) if lats else None,
            "p90_s": lats[int(0.9 * (len(lats) - 1))] if lats else None,
        })
    rows.sort(key=lambda r: (-round(r["right_and_fits"], 9), r["cost_cents"]))

    frontier = [
        r["model"]
        for r in rows
        if not any(
            (o["right_and_fits"] >= r["right_and_fits"] and o["cost_cents"] < r["cost_cents"])
            or (o["right_and_fits"] > r["right_and_fits"] and o["cost_cents"] <= r["cost_cents"])
            for o in rows
        )
    ]
    indexed = [r for r in rows if r["aa"] is not None]
    rho = stats.spearman([r["aa"] for r in indexed], [r["right_and_fits"] for r in indexed])
    above_95 = [r["model"] for r in rows if r["right_and_fits"] > 0.95]

    return {
        "ussd_sms": rows,
        "frontier": frontier,
        "rank_agreement_aa": rho,
        "indexed_models": len(indexed),
        "models_above_95": above_95,
        "n_above_95": len(above_95),
    }
