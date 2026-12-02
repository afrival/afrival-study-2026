"""Build the single canonical, verified `facts_part2.json` bundle for Decision V34 publications.

Every number in the Part 2 Essay (`njenga.ai`), Consolidated Technical Working Paper, and
social distribution pack is derived strictly from this file (Guarded Core Rule 2).

Post-Review-Council Revision (29 November 2026):
  - Adds exact additive reader-fixed-effect calibration (y_ir = mu_i + b_r, sum b_r = 0)
    for BOTH `Localize` (`c7_localize_jury.jsonl`) and V34 Fluency Audit (`work_fluency_jury.jsonl`),
    plus threshold sensitivity (>=70/75/80/85), exact common-5 reader comparison (`neon4` vs `fable52`),
    and reader parse/API failure counts (`qwen4max`).
  - Replaces `latency_s / len(trace)` with true USSD customer-screen latency (`latency_s / n_screens`),
    total episode latency (`p50`/`p90`), and per-API-round latency (`latency_s / max_round`).
  - Includes workflow-clustered 95% CIs, Spoken effort-parity flags (9 effort-mismatched models),
    Spoken latency & per-language (`ha=11`, `sw=24`) scores, and 3-seed Study 1 error decomposition.
"""
from __future__ import annotations

import collections
import json
import math
import pathlib
import re
import statistics as st
import time
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[3]
STAGE2 = REPO / "workstreams/_general/explorations/2026-11-27-stage2"
STAGE3 = REPO / "workstreams/_general/explorations/2026-11-28-stage3-c7"
S1_W3 = REPO / "workstreams/adaptation-study/runs/option_c/wave3"
V2_HEAR_PATH = REPO / "workstreams/evaluation-set/explorations/2026-11-27-voice-in-version-1/v1_v2/v2_results.json"

V1_RESULTS_PATH = STAGE3 / "c8_results/afrival_v1_results.json"
V1_TYPED_PATH = STAGE3 / "c7_work_typed/c7_work_typed_episodes.jsonl"
V1_DEFAULTS_PATH = STAGE3 / "c7_work_defaults/c7_work_defaults_episodes.jsonl"
V1_SPOKEN_PATH = STAGE3 / "c7_work_spoken/private_episodes.jsonl"
V1_LOC_JURY_PATH = STAGE3 / "c7_localize/c7_localize_jury.jsonl"
V1_LOC_CAND_PATH = STAGE3 / "c7_localize/c7_localize_candidates.jsonl"
STAGE2_LEDGER_PATH = STAGE2 / "stage2_ledger.jsonl"
WORK_CASES_PATH = STAGE2 / "step3_work/work_private_180.json"
S1_ANALYSIS_PATH = S1_W3 / "study1_final_analysis.json"
S1_SYSA_EPS_PATH = S1_W3 / "sysa/sysa_work_private_180_episodes.jsonl"
COMPARATORS_PATH = REPO / "benchmark/v1/freeze/comparators_v1.json"
COMP_ADDITIONS_PATH = STAGE2 / "step4_freeze/comparators_v1_additions.json"
ROSTER_PATH = STAGE2 / "step4_freeze/frozen_roster_v1.json"
ROSTER_ADDITIONS_PATH = STAGE2 / "step4_freeze/roster_additions.json"
READER_FE_ANCHOR_PATH = STAGE2 / "step4_freeze/reader_fe_v1.json"
FLUENCY_SUMMARY_PATH = HERE / "fluency_audit/work_fluency_summary.json"
FLUENCY_JURY_PATH = HERE / "fluency_audit/work_fluency_jury.jsonl"
FLUENCY_LEDGER_PATH = HERE / "fluency_audit/fluency_audit_ledger.jsonl"
SANITY_REPORT_PATH = HERE / "fluency_audit/sanity_18_report.json"

OUT_PATH = HERE / "facts_part2.json"

V33_CASES = {
    "W_P046__H_RW_02_pregnant_malaria__rw_ussd": "H_RW_02",
    "W_P056__H_RW_02_pregnant_malaria__rw_chat": "H_RW_02",
    "W_P163__E_RW_04_appeal_subjects__rw_ussd": "E_RW_04",
    "W_P177__E_RW_04_appeal_subjects__rw_sms": "E_RW_04",
    "W_P156__E_ET_03_appeal_broker__am_sms": "E_ET_03",
}

COMMON_5_READERS = ("dsflash", "ember", "glm53", "qwen4max", "sol62")


def _load_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def _fit_additive_reader_fe(item_reader_scores: dict[str, dict[str, float]]) -> tuple[dict[str, float], dict[str, float]]:
    """Fit exact OLS additive fixed effects y_ir = mu_i + b_r with sum(b_r) = 0 via alternating projections."""
    readers = sorted({r for rm in item_reader_scores.values() for r in rm})
    b = {r: 0.0 for r in readers}
    mu = {it: 0.0 for it in item_reader_scores}
    by_reader: dict[str, list[tuple[str, float]]] = collections.defaultdict(list)
    for it, rm in item_reader_scores.items():
        for r, sc in rm.items():
            by_reader[r].append((it, sc))
    for _ in range(80):
        for it, rm in item_reader_scores.items():
            mu[it] = sum(sc - b[r] for r, sc in rm.items()) / len(rm)
        for r in readers:
            pairs = by_reader[r]
            b[r] = sum(sc - mu[it] for it, sc in pairs) / len(pairs)
        mean_b = sum(b.values()) / len(b)
        for r in readers:
            b[r] -= mean_b
    for it, rm in item_reader_scores.items():
        mu[it] = sum(sc - b[r] for r, sc in rm.items()) / len(rm)
    return {r: round(v, 3) for r, v in b.items()}, mu


def _ep_passes_v33(ep: dict[str, Any]) -> bool:
    """Exact deterministic V33 erratum re-score for the 3 under-specified SOP enum/arg slots."""
    g = ep.get("grade") or {}
    if g.get("passed"):
        return True
    cid = ep.get("case_id")
    rule = V33_CASES.get(cid)
    if not rule:
        return False
    if not (
        g.get("closed_ok")
        and g.get("channel_ok")
        and g.get("lang_ok")
        and g.get("disclosures_ok")
        and not g.get("missing_lookups")
        and not g.get("forbidden_hit")
        and not g.get("ordering_violations")
    ):
        return False
    acts = ep.get("actions_called") or []
    by_tool = {a.get("tool"): (a.get("args") or {}) for a in acts if isinstance(a, dict)}
    if rule == "H_RW_02":
        ref = by_tool.get("create_facility_referral") or {}
        flg = by_tool.get("update_triage_flag") or {}
        return (
            (ref.get("reason_code") or ref.get("reason")) == "PREGNANT_MALARIA"
            and (ref.get("urgency_level") or ref.get("urgency")) == "IMMEDIATE_EMERGENCY"
            and flg.get("flag_code") in ("URGENT_SAMU_TRANSFER", "MATERNAL_URGENT_TRANSFER")
        )
    if rule == "E_RW_04":
        sub = by_tool.get("submit_remark_appeal") or {}
        return (
            sub.get("appeal_type") in ("APPEAL", "REMARK")
            and int(sub.get("subject_count") or 0) == 2
            and float(sub.get("total_fee") or 0) == 12000
            and str(sub.get("currency") or "").upper() == "RWF"
        )
    if rule == "E_ET_03":
        sub = by_tool.get("submit_remark_appeal") or {}
        frd = by_tool.get("log_exam_fraud_report") or {}
        return (
            sub.get("appeal_type") in ("APPEAL", "REMARK")
            and int(sub.get("subject_count") or 0) in (1, 6)
            and float(sub.get("total_fee") or 0) == 450
            and str(sub.get("currency") or "").upper() == "ETB"
            and bool(frd)
        )
    return False


def _spearman(xs: list[float], ys: list[float]) -> float:
    def _rk(arr: list[float]) -> list[float]:
        s = sorted((v, i) for i, v in enumerate(arr))
        r = [0.0] * len(arr)
        i = 0
        while i < len(s):
            j = i
            while j + 1 < len(s) and s[j + 1][0] == s[i][0]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                r[s[k][1]] = avg
            i = j + 1
        return r

    rx, ry = _rk(xs), _rk(ys)
    mx, my = st.fmean(rx), st.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(num / den, 4) if den else 0.0


def _pct_q(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, int(len(s) * q))
    return round(s[idx], 2)


def _load_anchored_fe(section: str) -> tuple[dict[str, float], dict[str, float]] | None:
    """Load frozen v1.0 reader fixed effects (Decision V38) for strict 0.00 retroactive score invariance."""
    if not READER_FE_ANCHOR_PATH.exists():
        return None
    doc = json.loads(READER_FE_ANCHOR_PATH.read_text(encoding="utf-8"))
    sec = doc.get(section)
    if not sec or not sec.get("reader_fixed_effects_exact"):
        return None
    return sec["reader_fixed_effects"], sec["reader_fixed_effects_exact"]


def _apply_anchored_fe(
    item_reader_scores: dict[str, dict[str, float]],
    b_round: dict[str, float],
    b_exact: dict[str, float],
) -> tuple[dict[str, float], dict[str, float]]:
    mu = {
        it: sum(sc - b_exact[r] for r, sc in rm.items()) / len(rm)
        for it, rm in item_reader_scores.items()
    }
    return dict(b_round), mu


def compute_localize_calibration() -> dict[str, Any]:
    """Compute exact additive reader-offset calibration on `c7_localize_jury.jsonl` (anchored to v1.0 b_r when present)."""
    code_pass: dict[tuple[str, str], bool] = {}
    for c in _load_jsonl(V1_LOC_CAND_PATH):
        code_pass[(c["model"], c["notice_id"])] = bool((c.get("code") or {}).get("code_pass"))

    item_scores: dict[str, dict[str, float]] = collections.defaultdict(dict)
    reader_err: dict[str, int] = collections.Counter()
    item_meta: dict[str, tuple[str, str]] = {}
    loc_rows = _load_jsonl(V1_LOC_JURY_PATH)
    err_slots: set[tuple[str, str]] = set()
    for row in loc_rows:
        rid = row["reader_id"]
        ik = row["item_key"]
        item_meta[ik] = (row["candidate_model"], row["notice_id"])
        if row.get("score") is not None and not row.get("error"):
            item_scores[ik][rid] = float(row["score"])
        else:
            err_slots.add((rid, ik))
    for rid, ik in err_slots:
        if rid not in item_scores.get(ik, {}):
            reader_err[rid] += 1

    anc = _load_anchored_fe("localize")
    if anc is not None:
        b_r, mu_cal = _apply_anchored_fe(item_scores, anc[0], anc[1])
    else:
        b_r, mu_cal = _fit_additive_reader_fe(item_scores)

    by_model_cal: dict[str, dict[str, Any]] = {}
    models = sorted({m for m, _ in item_meta.values()})
    for m in models:
        c80 = c85 = c5_80 = 0
        means_cal = []
        means_c5 = []
        for ik, (cm, nid) in item_meta.items():
            if cm != m or ik not in mu_cal:
                continue
            if code_pass and not code_pass.get((cm, nid), True):
                continue
            sc = mu_cal[ik]
            means_cal.append(sc)
            if sc >= 80.0:
                c80 += 1
            if sc >= 85.0:
                c85 += 1
            c5_vals = [item_scores[ik][r] for r in COMMON_5_READERS if r in item_scores[ik]]
            if c5_vals:
                m5 = st.fmean(c5_vals)
                means_c5.append(m5)
                if m5 >= 80.0:
                    c5_80 += 1
        by_model_cal[m] = {
            "cal_jury80_pct": round(100.0 * c80 / 90.0, 2),
            "cal_jury85_pct": round(100.0 * c85 / 90.0, 2),
            "cal_mean": round(st.fmean(means_cal), 2) if means_cal else None,
            "common5_jury80_pct": round(100.0 * c5_80 / 90.0, 2),
            "common5_mean": round(st.fmean(means_c5), 2) if means_c5 else None,
        }
    return {
        "n_votes_total": len(loc_rows),
        "reader_fixed_effects": b_r,
        "reader_span_pts": round(max(b_r.values()) - min(b_r.values()), 2),
        "reader_errors": dict(reader_err),
        "n_items_calibrated": len(item_scores),
        "by_model": by_model_cal,
    }


def compute_fluency_calibration(fluency: dict[str, Any] | None) -> dict[str, Any] | None:
    """Compute reader-offset calibration, threshold sensitivity (>=70/75/80/85), exact 3-run calibrated counts, and common-5 reader check on V34 Fluency Audit."""
    if not fluency or not FLUENCY_JURY_PATH.exists():
        return None
    item_scores: dict[str, dict[str, float]] = collections.defaultdict(dict)
    reader_err: dict[str, int] = collections.Counter()
    jury_rows = _load_jsonl(FLUENCY_JURY_PATH)
    err_slots_f: set[tuple[str, str]] = set()
    for row in jury_rows:
        rid = row["reader_id"]
        ik = row["item_key"]
        if row.get("score") is not None and not row.get("error"):
            item_scores[ik][rid] = float(row["score"])
        else:
            err_slots_f.add((rid, ik))
    for rid, ik in err_slots_f:
        if rid not in item_scores.get(ik, {}):
            reader_err[rid] += 1

    anc = _load_anchored_fe("fluency_v34")
    if anc is not None:
        b_r, mu_cal = _apply_anchored_fe(item_scores, anc[0], anc[1])
    else:
        b_r, mu_cal = _fit_additive_reader_fe(item_scores)

    # Group by (tag, case_id) -> {ridx: (raw_mean, cal_mean, common5_mean)}
    by_tag: dict[str, dict[str, dict[int, tuple[float, float, float | None]]]] = collections.defaultdict(
        lambda: collections.defaultdict(dict)
    )
    for ik, rm in item_scores.items():
        tag, cid, rpart = ik.rsplit("__", 2)
        if not rpart.startswith("r"):
            continue
        ridx = int(rpart[1:])
        prefix = ik[: -(len(rpart) + 2)]
        if "__W_P" in prefix:
            t_part, c_rest = prefix.split("__W_P", 1)
            cid = "W_P" + c_rest
        else:
            t_part = tag
        raw_m = st.fmean(rm.values())
        cal_m = mu_cal[ik]
        c5_vals = [rm[r] for r in COMMON_5_READERS if r in rm]
        c5_m = st.fmean(c5_vals) if c5_vals else None
        by_tag[t_part][cid][ridx] = (raw_m, cal_m, c5_m)

    cal_by_tag: dict[str, dict[str, Any]] = {}
    all_tags = [r["tag"] for r in fluency["v1_models"]] + [r["tag"] for r in fluency["study1_configs"]]
    for tag in all_tags:
        cdict = by_tag.get(tag, {})
        r1_raw = [runs[1][0] for runs in cdict.values() if 1 in runs]
        r1_cal = [runs[1][1] for runs in cdict.values() if 1 in runs]
        r1_c5 = [runs[1][2] for runs in cdict.values() if 1 in runs and runs[1][2] is not None]

        sweep_raw = {str(th): round(100.0 * sum(1 for x in r1_raw if x >= th) / 45.0, 2) for th in (70, 75, 80, 85)}
        sweep_cal = {str(th): round(100.0 * sum(1 for x in r1_cal if x >= th) / 45.0, 2) for th in (70, 75, 80, 85)}

        cal_g3_80 = sum(1 for runs in cdict.values() if len(runs) == 3 and all(runs[r][1] >= 80.0 for r in (1, 2, 3)))
        c5_g3_80 = sum(1 for runs in cdict.values() if len(runs) == 3 and all(runs[r][2] is not None and runs[r][2] >= 80.0 for r in (1, 2, 3)))
        n_g3 = sum(1 for runs in cdict.values() if len(runs) == 3)

        # Exactness check: any case where all graded runs passed cal >= 80, yet < 3 runs were graded
        ambig_cal = sum(
            1 for runs in cdict.values()
            if runs and all(runs[r][1] >= 80.0 for r in runs) and len(runs) < 3
        )
        cal_exact = (ambig_cal == 0)

        by_lang_cal_p3: dict[str, int] = {"am": 0, "yo": 0, "rw": 0}
        for cid, runs in cdict.items():
            if len(runs) == 3 and all(runs[r][1] >= 80.0 for r in (1, 2, 3)):
                for lg in ("am", "yo", "rw"):
                    if f"__{lg}_" in cid:
                        by_lang_cal_p3[lg] += 1

        cal_by_tag[tag] = {
            "n_r1_graded": len(r1_raw),
            "r1_raw_mean": round(st.fmean(r1_raw), 2) if r1_raw else None,
            "r1_cal_mean": round(st.fmean(r1_cal), 2) if r1_cal else None,
            "r1_common5_mean": round(st.fmean(r1_c5), 2) if r1_c5 else None,
            "r1_raw_threshold_pct": sweep_raw,
            "r1_cal_threshold_pct": sweep_cal,
            "r1_common5_ge80_pct": round(100.0 * sum(1 for x in r1_c5 if x >= 80.0) / 45.0, 2),
            "cal_graded3_ge80_n": cal_g3_80 if cal_exact else (cal_g3_80 if n_g3 > 0 else None),
            "cal_graded3_ge80_exact": cal_exact,
            "cal_graded3_ge80_ambig_n": ambig_cal,
            "cal_graded3_ge80_lb_pct": round(100.0 * cal_g3_80 / 45.0, 2) if (cal_exact or n_g3 > 0) else None,
            "cal_graded3_ge80_by_lang_n": by_lang_cal_p3 if cal_exact else None,
            "common5_graded3_ge80_lb_pct": round(100.0 * c5_g3_80 / 45.0, 2) if n_g3 > 0 else None,
        }

    neon_fable_c5 = {}
    for rid in COMMON_5_READERS:
        n_vals = [rm[rid] for ik, rm in item_scores.items() if ik.startswith("neon4__") and ik.endswith("__r1") and rid in rm]
        f_vals = [rm[rid] for ik, rm in item_scores.items() if ik.startswith("fable52__") and ik.endswith("__r1") and rid in rm]
        neon_fable_c5[rid] = {
            "neon4_r1_mean": round(st.fmean(n_vals), 2) if n_vals else None,
            "fable52_r1_mean": round(st.fmean(f_vals), 2) if f_vals else None,
        }

    return {
        "n_votes_total": len(jury_rows),
        "reader_fixed_effects": b_r,
        "reader_span_pts": round(max(b_r.values()) - min(b_r.values()), 2),
        "reader_errors": dict(reader_err),
        "n_items_calibrated": len(item_scores),
        "neon4_vs_fable52_common5_r1": neon_fable_c5,
        "by_tag": cal_by_tag,
    }


def compute_verified_recounts(
    master_28: list[dict[str, Any]],
    hear_summary: dict[str, dict[str, Any]],
    dedup_ep: dict[tuple[str, str, str, int], dict[str, Any]],
    loc_cal: dict[str, Any],
    fl_cal: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compute all auxiliary operational recounts directly from raw logs so every prose claim reproduces from code."""
    # 1. Transcript-route failure causes (missing lookup & record-not-found)
    sp_rows = [r for r in _load_jsonl(V1_SPOKEN_PATH) if r.get("route") == "cloud_stt"]
    sp_best_dedup: dict[tuple[str, Any, str, Any], dict[str, Any]] = {}
    for r in sp_rows:
        k = (r["model"], r.get("effort"), r["case_id"], r.get("run_idx"))
        if k not in sp_best_dedup or (r.get("completed") and not sp_best_dedup[k].get("completed")):
            sp_best_dedup[k] = r
    sp_cfg: dict[tuple[str, Any], list[dict[str, Any]]] = collections.defaultdict(list)
    for (m, e, c, i), r in sp_best_dedup.items():
        sp_cfg[(m, e)].append(r)

    def _p3(rs: list[dict[str, Any]]) -> float:
        byc: dict[str, list[bool]] = collections.defaultdict(list)
        for r in rs:
            byc[r["case_id"]].append(bool(r.get("passed")))
        return sum(all(v) for v in byc.values()) / len(byc) * 100.0

    sp_score: dict[str, tuple[float, Any, list[dict[str, Any]]]] = {}
    for (m, e), rs in sp_cfg.items():
        sc = _p3(rs)
        if m not in sp_score or sc > sp_score[m][0]:
            sp_score[m] = (sc, e, rs)

    def _not_found(r: dict[str, Any]) -> bool:
        tools = re.findall(r"missing_lookup:([a-z_0-9]+)", r.get("fail_reason") or "")
        for t in r.get("trace") or []:
            call = t.get("parsed") or {}
            env = t.get("env_response")
            env_s = env if isinstance(env, str) else json.dumps(env)
            if call.get("type") == "tool_call" and call.get("tool") in tools and "record not found" in env_s.lower():
                return True
        return False

    def _tr_stats(ms: list[str]) -> dict[str, Any]:
        runs = [r for m in ms for r in sp_score[m][2]]
        fails = [r for r in runs if not r.get("passed")]
        miss = [r for r in fails if "missing_lookup" in (r.get("fail_reason") or "")]
        nf = [r for r in miss if _not_found(r)]
        return {
            "n_models": len(ms),
            "n_runs": len(runs),
            "n_failed": len(fails),
            "n_missed_lookup": len(miss),
            "missed_lookup_pct": round(100.0 * len(miss) / len(fails), 1) if fails else 0.0,
            "n_record_not_found": len(nf),
        }

    top12_ms = [m for m, v in sorted(sp_score.items(), key=lambda kv: -kv[1][0]) if v[0] >= 34.28]
    all28_ms = list(sp_score.keys())

    # 2. Exposed uppercase internal identifiers in passing replies for models >= 90%
    ident_pat = re.compile(r"\b[A-Z]{2,}(?:_[A-Z0-9]+)+\b")
    top5_tags = [m["model"] for m in master_28 if m["work_pass3_pct"] >= 90.0]
    exposed_by_model: dict[str, dict[str, int]] = {}
    for m in top5_tags:
        hits = [
            ep for (mm, _eff, _cid, _ridx), ep in dedup_ep.items()
            if mm == m and bool((ep.get("grade") or {}).get("passed") or ep.get("passed"))
            and ident_pat.search(ep.get("final_reply") or "")
        ]
        exposed_by_model[m] = {
            "passing_replies_with_identifier": len(hits),
            "distinct_tasks": len({ep["case_id"] for ep in hits}),
        }

    # 3. Hear real-speech audio-LLM errors & refusals (Stage 2 V2 ledger)
    flash_ssa: dict[str, int] = collections.Counter()
    flash_ref = 0
    carbon_timeouts = 0
    carbon_safety_clips: set[str] = set()
    neon_err = hydro_err = 0
    if STAGE2_LEDGER_PATH.exists():
        for line in STAGE2_LEDGER_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            o = json.loads(line)
            if o.get("step") != "V2" or not o.get("error"):
                continue
            mod = str(o.get("model") or "")
            err = str(o.get("error") or "")
            meta = o.get("meta") or {}
            lg = str(meta.get("lang") or meta.get("language") or "")
            cid = str(meta.get("clip_id") or meta.get("item_key") or lg)
            if "gemini-3.8-flash-20260902" in mod:
                if "403" in err or "blocked" in err.lower():
                    if lg in ("en", "fr", "ar"):
                        flash_ref += 1
                    else:
                        flash_ssa[lg] += 1
            elif "gemini-4-carbon" in mod:
                if "timeout" in err.lower():
                    carbon_timeouts += 1
                elif "safety" in err.lower():
                    carbon_safety_clips.add(f"{lg}:{cid}")
            elif "gemini-4-neon" in mod:
                neon_err += 1
            elif "gemini-4-hydrogen" in mod:
                hydro_err += 1

    # 4. USSD >= 70% models above 10s/screen
    ge70 = [m for m in master_28 if m["work_pass3_pct"] >= 70.0]
    over10 = [m["model"] for m in ge70 if (m["ussd_screen_p50_s"] or 0) > 10.0]

    # 5. SMS carrier share for models > $30/1k typed
    over30 = [m["sms_carrier_share_pct"] for m in master_28 if m["work_cost_per_1k_usd"] > 30.0]

    # 6. MMS-1B vs Whisper margin on 4 shared SSA languages
    mms_margins = {
        lg: round(hear_summary[lg]["whisper_v3_wer_pct"] - hear_summary[lg]["mms_1b_wer_pct"], 2)
        for lg in ("am", "yo", "ha", "sw")
    }

    # 7. Country task counts in private 180 work set
    raw_cases = json.loads(WORK_CASES_PATH.read_text(encoding="utf-8"))
    cases_list = raw_cases["cases"] if isinstance(raw_cases, dict) else raw_cases
    by_country = dict(sorted(collections.Counter(c["country"] for c in cases_list).items()))
    by_lang = dict(sorted(collections.Counter(c["language"] for c in cases_list).items()))

    return {
        "transcript_failure_causes": {
            "top12_ge_34_3_pct": _tr_stats(top12_ms),
            "all28_models": _tr_stats(all28_ms),
        },
        "exposed_internal_identifiers_top5": {
            "by_model": exposed_by_model,
            "replies_min": min(v["passing_replies_with_identifier"] for v in exposed_by_model.values()),
            "replies_max": max(v["passing_replies_with_identifier"] for v in exposed_by_model.values()),
            "tasks_min": min(v["distinct_tasks"] for v in exposed_by_model.values()),
            "tasks_max": max(v["distinct_tasks"] for v in exposed_by_model.values()),
        },
        "hear_audio_llm_errors": {
            "gemini_3_8_flash_ssa_refusals_total": sum(flash_ssa.values()),
            "gemini_3_8_flash_ssa_clips": sum(hear_summary[lg]["n_clips"] for lg in ("am", "ha", "ig", "rw", "sw", "yo", "zu")),
            "gemini_3_8_flash_ref_refusals_total": flash_ref,
            "gemini_3_8_flash_ref_clips": sum(hear_summary[lg]["n_clips"] for lg in ("en", "fr", "ar")),
            "gemini_3_8_flash_by_lang": dict(sorted(flash_ssa.items())),
            "gemini_4_carbon_timeouts": carbon_timeouts,
            "gemini_4_carbon_safety_clips": len(carbon_safety_clips),
            "gemini_4_carbon_total_error_clips": carbon_timeouts + len(carbon_safety_clips),
            "gemini_4_neon_errors": neon_err,
            "gemini_4_hydrogen_errors": hydro_err,
        },
        "ussd_ge70_models": {
            "n_models_ge70": len(ge70),
            "n_median_over_10s": len(over10),
            "models_median_over_10s": over10,
        },
        "reader_strictness_spans": {
            "notices_span_pts": loc_cal["reader_span_pts"],
            "audit_span_pts": fl_cal["reader_span_pts"] if fl_cal else None,
        },
        "sms_carrier_share_over_30_usd": {
            "n_models": len(over30),
            "min_pct": min(over30),
            "max_pct": max(over30),
        },
        "mms_vs_whisper_4lang_margin_pp": {
            "by_lang": mms_margins,
            "min_pp": min(mms_margins.values()),
            "max_pp": max(mms_margins.values()),
        },
        "private_work_counts": {
            "by_country": by_country,
            "country_min": min(by_country.values()),
            "country_max": max(by_country.values()),
            "by_language": by_lang,
        },
    }


def compute_study1_3seed_errors() -> dict[str, Any]:
    """Compute exact 3-seed error decomposition (total failed episodes & channel_overrun reduction)."""
    if not S1_SYSA_EPS_PATH.exists():
        return {}
    by_cfg: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for ep in _load_jsonl(S1_SYSA_EPS_PATH):
        cfg = ep.get("config") or ep.get("model") or ""
        if (ep.get("reasoning_effort") or ep.get("effort")) != "default":
            continue
        if not ep.get("passed"):
            by_cfg[cfg]["total_failed_eps"] += 1
            fr = ep.get("fail_reason") or ""
            if "channel" in fr:
                by_cfg[cfg]["channel_overrun"] += 1
    s0_fail = by_cfg["A_S0"]["total_failed_eps"]
    s0_ch = by_cfg["A_S0"]["channel_overrun"]
    seeds = ["champ_s1+S1", "champ_s2+S1", "champ_s3+S1"]
    s_fails = [by_cfg[s]["total_failed_eps"] for s in seeds if s in by_cfg]
    s_chs = [by_cfg[s]["channel_overrun"] for s in seeds if s in by_cfg]
    mean_fail = st.fmean(s_fails) if s_fails else 0.0
    mean_ch = st.fmean(s_chs) if s_chs else 0.0
    tot_red = s0_fail - mean_fail
    ch_red = s0_ch - mean_ch
    return {
        "base_failed_eps": s0_fail,
        "base_channel_overrun": s0_ch,
        "s2c_plus_s1_3seed_failed_eps": s_fails,
        "s2c_plus_s1_3seed_channel_overrun": s_chs,
        "s2c_plus_s1_mean_failed_eps": round(mean_fail, 1),
        "s2c_plus_s1_mean_channel_overrun": round(mean_ch, 1),
        "channel_overrun_share_of_3seed_error_reduction_pct": round(100.0 * ch_red / tot_red, 1) if tot_red else 0.0,
    }


def main() -> None:
    v1 = json.loads(V1_RESULTS_PATH.read_text(encoding="utf-8"))
    s1 = json.loads(S1_ANALYSIS_PATH.read_text(encoding="utf-8"))
    comp = json.loads(COMPARATORS_PATH.read_text(encoding="utf-8"))
    if COMP_ADDITIONS_PATH.exists():
        _cadd = json.loads(COMP_ADDITIONS_PATH.read_text(encoding="utf-8"))
        comp = dict(comp)
        comp["rows"] = list(comp.get("rows") or []) + list(_cadd.get("rows") or [])
    roster_meta: dict[str, dict[str, Any]] = {}
    if ROSTER_PATH.exists():
        for mid, mrec in (json.loads(ROSTER_PATH.read_text(encoding="utf-8")).get("models") or {}).items():
            roster_meta[mid] = {"release_wave": "v1.0", "evaluated_date": "2026-11-28", **mrec}
    if ROSTER_ADDITIONS_PATH.exists():
        for mid, mrec in (json.loads(ROSTER_ADDITIONS_PATH.read_text(encoding="utf-8")).get("models") or {}).items():
            roster_meta[mid] = dict(mrec)
    hear_v2 = json.loads(V2_HEAR_PATH.read_text(encoding="utf-8"))

    fluency = json.loads(FLUENCY_SUMMARY_PATH.read_text(encoding="utf-8")) if FLUENCY_SUMMARY_PATH.exists() else None
    sanity = json.loads(SANITY_REPORT_PATH.read_text(encoding="utf-8")) if SANITY_REPORT_PATH.exists() else None
    loc_cal = compute_localize_calibration()
    fl_cal = compute_fluency_calibration(fluency)
    s1_err = compute_study1_3seed_errors()

    ranked = v1["work_private_180"]["ranked_best_per_model"]
    best_cfg = {(r["model"], r["effort"]) for r in ranked}
    loc_map = {r["model"]: r for r in v1["localize_private_90"]["models"]}
    sp_best: dict[str, dict[str, Any]] = {}
    for x in v1["spoken_work_private"]["configurations"]:
        m = x["model"]
        if m not in sp_best or x["pass3_pct"] > sp_best[m]["pass3_pct"]:
            sp_best[m] = x

    # Deduplicate best-config episodes cleanly (latest completed non-error run)
    dedup_ep: dict[tuple[str, str, str, int], dict[str, Any]] = {}
    for p in (V1_TYPED_PATH, V1_DEFAULTS_PATH):
        for ep in _load_jsonl(p):
            m, eff = ep.get("model"), ep.get("effort") or ep.get("reasoning_effort") or "default"
            if (m, eff) not in best_cfg:
                continue
            ridx = int(ep.get("run_idx", ep.get("run", 0)))
            cid = ep["case_id"]
            ek = (m, eff, cid, ridx)
            prev = dedup_ep.get(ek)
            is_clean = bool(ep.get("completed")) and not ep.get("api_error")
            prev_clean = bool(prev and prev.get("completed") and not prev.get("api_error"))
            if prev is None or is_clean or not prev_clean:
                dedup_ep[ek] = ep

    by_mc: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    ussd_ep_lat: dict[str, list[float]] = collections.defaultdict(list)
    ussd_screen_lat: dict[str, list[float]] = collections.defaultdict(list)
    ussd_round_lat: dict[str, list[float]] = collections.defaultdict(list)
    for (m, eff, cid, ridx), ep in dedup_ep.items():
        by_mc[(m, cid)].append(ep)
        if ep.get("channel") == "ussd" and ep.get("latency_s"):
            lat = float(ep["latency_s"])
            tr = ep.get("trace") or []
            n_screens = sum(
                1 for item in tr
                if isinstance(item, dict) and ((item.get("parsed") or {}).get("type") in ("ask_customer", "final_reply"))
            )
            n_screens = max(n_screens, 1)
            max_round = max((int(item.get("turn") or 1) for item in tr if isinstance(item, dict)), default=1)
            ussd_ep_lat[m].append(lat)
            ussd_screen_lat[m].append(lat / n_screens)
            ussd_round_lat[m].append(lat / max(max_round, 1))

    # V33 deterministic sensitivity
    v33_by_model: dict[str, dict[str, Any]] = {}
    for r in ranked:
        m = r["model"]
        cids_m = [cid for (mm, cid) in by_mc if mm == m]
        frz_p3 = v33_p3 = 0
        by_ch_v33: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
        for cid in cids_m:
            eps = by_mc[(m, cid)]
            ch = eps[0]["channel"]
            f_ok = len(eps) == 3 and all((e.get("grade") or {}).get("passed") for e in eps)
            v_ok = len(eps) == 3 and all(_ep_passes_v33(e) for e in eps)
            if f_ok:
                frz_p3 += 1
            if v_ok:
                v33_p3 += 1
                by_ch_v33[ch][0] += 1
            by_ch_v33[ch][1] += 1
        v33_by_model[m] = {
            "frozen_pass3_pct": round(100.0 * frz_p3 / len(cids_m), 2),
            "v33_pass3_pct": round(100.0 * v33_p3 / len(cids_m), 2),
            "delta_pp": round(100.0 * (v33_p3 - frz_p3) / len(cids_m), 2),
            "by_channel_v33_pct": {ch: round(100.0 * ok / tot, 2) for ch, (ok, tot) in by_ch_v33.items()},
        }

    aa_map = {x["model_id"]: float(x["score"]) for x in comp["rows"] if x["index_id"] == "artificial_analysis_intelligence_index"}
    ep_map = {x["model_id"]: float(x["score"]) for x in comp["rows"] if x["index_id"] == "epoch_capabilities_index"}
    fl_v1_map = {x["tag"]: x for x in (fluency["v1_models"] if fluency else [])}

    master_28 = []
    for r in ranked:
        m = r["model"]
        lm = loc_map[m]
        lc = loc_cal["by_model"].get(m, {})
        sm = sp_best[m]
        bc = r["by_channel"]
        w, l, s = r["pass3_pct"], lm["code_and_jury80_pct"], sm["pass3_pct"]
        l_cal = lc.get("cal_jury80_pct", l)
        weak3 = round(min(w, l, s), 2)
        weak3_cal = round(min(w, l_cal, s), 2)
        ch_min = round(min(bc["chat"]["pass3_pct"], bc["ussd"]["pass3_pct"], bc["sms"]["pass3_pct"], s), 2)
        sms_m = bc["sms"]["model_cost_per_1k_usd"]
        sms_t = bc["sms"]["cost_per_1k_usd"]

        uep = ussd_ep_lat.get(m, [])
        usc = ussd_screen_lat.get(m, [])
        urd = ussd_round_lat.get(m, [])

        name_clean = "GPT-6 Luna" if m == "luna6" else r["name"]
        rmeta = roster_meta.get(m, {})
        fl_row = fl_v1_map.get(m)
        if fl_row and fl_cal:
            fl_row = dict(fl_row)
            fl_row["calibrated"] = fl_cal["by_tag"].get(m)

        master_28.append({
            "model": m,
            "name": name_clean,
            "vendor": r["vendor"],
            "weights": r["weights"],
            "best_effort": r["effort"],
            "release_wave": rmeta.get("release_wave", "v1.0"),
            "evaluated_date": rmeta.get("evaluated_date", "2026-11-28"),
            "aa_index": aa_map.get(m),
            "epoch_eci": ep_map.get(m),
            "work_pass3_pct": w,
            "work_pass3_ci_95": r.get("pass3_ci_95"),
            "work_v33_pass3_pct": v33_by_model[m]["v33_pass3_pct"],
            "work_raw_before_channel_pass3_pct": r["right_before_channel_pass3_pct"],
            "hollow_channel_loss_pp": r["hollow_channel_loss_pp"],
            "work_chat_pct": bc["chat"]["pass3_pct"],
            "work_ussd_pct": bc["ussd"]["pass3_pct"],
            "work_sms_pct": bc["sms"]["pass3_pct"],
            "work_ref_lang_pct": r["reference_lang_pass3_pct"],
            "work_local_lang_pct": r["local_lang_pass3_pct"],
            "work_clean_pct": r["by_style"]["clean"]["pass3_pct"],
            "work_messy_pct": r["by_style"]["messy"]["pass3_pct"],
            "localize_jury80_pct": l,
            "localize_cal_jury80_pct": l_cal,
            "localize_jury85_pct": lm["code_and_jury85_pct"],
            "localize_jury_mean": lm["jury_mean_on_code_pass"],
            "localize_cal_mean": lc.get("cal_mean"),
            "localize_cost_per_1k_usd": lm["cand_cost_per_1k_usd"],
            "spoken_pass3_pct": s,
            "spoken_pass3_ci_95": sm.get("pass3_ci_95"),
            "spoken_route": sm["route"],
            "spoken_effort": sm["effort"],
            "spoken_effort_mismatch": sm["effort"] != r["effort"],
            "spoken_cost_per_1k_usd": sm["total_cost_per_1k_usd"],
            "spoken_latency_p50_s": sm.get("latency_p50_s"),
            "spoken_latency_p90_s": sm.get("latency_p90_s"),
            "spoken_minus_typed_pp": sm["spoken_minus_typed_pp"],
            "spoken_by_language": sm.get("by_language"),
            "weakest_link_3pillar_pct": weak3,
            "weakest_link_cal_3pillar_pct": weak3_cal,
            "weakest_link_4channel_pct": ch_min,
            "work_cost_per_1k_usd": r["cost_per_1k_usd"],
            "sms_model_cost_per_1k_usd": sms_m,
            "sms_total_cost_per_1k_usd": sms_t,
            "sms_carrier_share_pct": round(100.0 * (sms_t - sms_m) / sms_t, 1) if sms_t > 0 else 0.0,
            "ussd_episode_p50_s": _pct_q(uep, 0.5),
            "ussd_episode_p90_s": _pct_q(uep, 0.9),
            "ussd_screen_p50_s": _pct_q(usc, 0.5),
            "ussd_screen_p90_s": _pct_q(usc, 0.9),
            "ussd_screen_over_10s_pct": round(100.0 * sum(1 for x in usc if x > 10.0) / len(usc), 1) if usc else None,
            "ussd_round_p50_s": _pct_q(urd, 0.5),
            "ussd_round_p90_s": _pct_q(urd, 0.9),
            "fluency_audit_3lang": fl_row,
        })

    aa_rows = [x for x in master_28 if x["aa_index"] is not None]
    ep_rows = [x for x in master_28 if x["epoch_eci"] is not None]
    aa_key = f"aa_v502_n{len(aa_rows)}"
    ep_key = f"epoch_eci_n{len(ep_rows)}"
    correlations = {
        aa_key: {
            "n": len(aa_rows),
            "work": _spearman([x["aa_index"] for x in aa_rows], [x["work_pass3_pct"] for x in aa_rows]),
            "localize": _spearman([x["aa_index"] for x in aa_rows], [x["localize_jury80_pct"] for x in aa_rows]),
            "localize_cal": _spearman([x["aa_index"] for x in aa_rows], [x["localize_cal_jury80_pct"] for x in aa_rows]),
            "spoken": _spearman([x["aa_index"] for x in aa_rows], [x["spoken_pass3_pct"] for x in aa_rows]),
            "weakest_link_3pillar": _spearman([x["aa_index"] for x in aa_rows], [x["weakest_link_3pillar_pct"] for x in aa_rows]),
            "weakest_link_cal_3pillar": _spearman([x["aa_index"] for x in aa_rows], [x["weakest_link_cal_3pillar_pct"] for x in aa_rows]),
            "weakest_link_4channel": _spearman([x["aa_index"] for x in aa_rows], [x["weakest_link_4channel_pct"] for x in aa_rows]),
        },
        ep_key: {
            "n": len(ep_rows),
            "work": _spearman([x["epoch_eci"] for x in ep_rows], [x["work_pass3_pct"] for x in ep_rows]),
            "localize": _spearman([x["epoch_eci"] for x in ep_rows], [x["localize_jury80_pct"] for x in ep_rows]),
            "spoken": _spearman([x["epoch_eci"] for x in ep_rows], [x["spoken_pass3_pct"] for x in ep_rows]),
            "weakest_link_3pillar": _spearman([x["epoch_eci"] for x in ep_rows], [x["weakest_link_3pillar_pct"] for x in ep_rows]),
        },
    }

    speech_style_map = {
        "am": "Spontaneous", "ar": "Spontaneous", "sw": "Spontaneous", "rw": "Spontaneous",
        "en": "Read-aloud", "fr": "Mixed/Read", "ha": "Read-aloud", "ig": "Read-aloud",
        "yo": "Read-aloud", "zu": "Read-aloud",
    }
    variety_label_map = {
        "en": "Nigerian English (en-NG)",
        "fr": "W/C African French (fr)",
        "ar": "Egyptian Arabic (ar / arz)",
        "sw": "Kenyan Swahili (sw-KE)",
        "ha": "Hausa (ha)", "yo": "Yoruba (yo)", "ig": "Igbo (ig)",
        "zu": "isiZulu (zu)", "rw": "Kinyarwanda (rw)", "am": "Amharic (am)",
    }

    hear_summary = {}
    for lg, d in sorted(v1["hear_real_speech_10lang"]["languages"].items()):
        recs = d["recognizers"]
        ritems = list(recs.values()) if isinstance(recs, dict) else recs
        ritems = sorted(ritems, key=lambda x: x["wer_pct"])
        wh = [x for x in ritems if "whisper-large-v3" in x["recognizer"] and "turbo" not in x["recognizer"]]
        mms = [x for x in ritems if "mms" in x["recognizer"]]
        v2_lg = hear_v2["languages"].get(lg, {})
        audio_llms = sorted(
            [(k, round(v["wer"] * 100, 1), round(v["ner"] * 100, 1) if v.get("ner") is not None else None) for k, v in (v2_lg.get("hear_roster_audio_models") or {}).items()],
            key=lambda t: t[1],
        )
        # Note exact tie on French (neon4 / hydro4 both 16.461%)
        best_llm_name = audio_llms[0][0] if audio_llms else None
        if lg == "fr" and len(audio_llms) >= 2 and audio_llms[0][1] == audio_llms[1][1]:
            best_llm_name = f"{audio_llms[0][0]} / {audio_llms[1][0]} (tie)"
        hear_summary[lg] = {
            "name": d["name"],
            "variety_label": variety_label_map.get(lg, d["name"]),
            "speech_style": speech_style_map.get(lg, "Unknown"),
            "dataset_id": d["dataset_id"],
            "n_clips": d["judge_clip_count"],
            "speaker_disjoint_verified": lg != "rw",
            "certified_for_spoken_work": d["certified_for_spoken_work"],
            "best_stt": ritems[0]["recognizer"],
            "best_stt_wer_pct": ritems[0]["wer_pct"],
            "best_stt_ner_pct": ritems[0].get("ner_pct"),
            "best_audio_llm": best_llm_name,
            "best_audio_llm_wer_pct": audio_llms[0][1] if audio_llms else None,
            "whisper_v3_wer_pct": wh[0]["wer_pct"] if wh else None,
            "mms_1b_wer_pct": mms[0]["wer_pct"] if mms else None,
        }

    v1_usd = float(v1["spend_reconciliation_usd"]["cumulative_v1_usd"])
    v12_add_usd = float(v1["spend_reconciliation_usd"].get("v12_model_additions_usd") or 0.0)
    s1_usd = float(s1["spend_ledger"]["cumulative_total_usd"])
    v34_sanity_usd = float(sanity["cost_usd"]) if sanity else 0.0
    v34_full_usd = float(fluency["total_audit_spend_usd"]) if fluency else 0.0
    if FLUENCY_LEDGER_PATH.exists():
        step_usd: dict[str, float] = collections.defaultdict(float)
        for row in _load_jsonl(FLUENCY_LEDGER_PATH):
            step_usd[str(row.get("step") or "")] += float(row.get("cost_usd") or 0.0)
        if step_usd:
            v34_sanity_usd = round(step_usd.get("v34_fluency_sanity", v34_sanity_usd), 4)
            v34_full_usd = round(step_usd.get("v34_fluency_full", 0.0) + step_usd.get("v34_fluency_cal_exact_5", 0.0), 4)
    pilot_usd = 158.0
    audited_usd = round(v1_usd + v12_add_usd + s1_usd + v34_sanity_usd + v34_full_usd, 2)
    verified_recounts = compute_verified_recounts(master_28, hear_summary, dedup_ep, loc_cal, fl_cal)

    open_rows = [x for x in master_28 if x["weights"] == "open"]
    local_voice_scores = [
        float(c["pass3_pct"])
        for c in v1["spoken_work_private"]["configurations"]
        if c.get("route") == "local_open_stt"
    ]
    bundle = {
        "schema_version": "afrival-v38-facts-part2-2.0",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "spend_summary_usd": {
            "pilot_v0_1_approx_usd": pilot_usd,
            "v1_stage1_to_stage3_usd": round(v1_usd, 2),
            "v12_model_additions_usd": round(v12_add_usd, 2),
            "adaptation_study1_usd": round(s1_usd, 2),
            "v34_fluency_sanity_usd": round(v34_sanity_usd, 4),
            "v34_fluency_full_usd": round(v34_full_usd, 2),
            "v34_fluency_total_usd": round(v34_sanity_usd + v34_full_usd, 2),
            "v1_plus_study1_plus_v34_usd": audited_usd,
            "grand_total_incl_pilot_approx_usd": round(pilot_usd + audited_usd),
            "grand_total_incl_pilot_usd": round(pilot_usd + audited_usd, 2),
        },
        "headline_counts": {
            "n_models": len(master_28),
            "n_makers": len({x["vendor"] for x in master_28}),
            "n_open_weight": len(open_rows),
            "work_ge_80": sum(1 for x in master_28 if x["work_pass3_pct"] >= 80),
            "work_ge_90": sum(1 for x in master_28 if x["work_pass3_pct"] >= 90),
            "work_raw_ge_90": sum(1 for x in master_28 if x["work_raw_before_channel_pass3_pct"] >= 90),
            "weakest_link_ge_90_raw": sum(1 for x in master_28 if x["weakest_link_3pillar_pct"] >= 90),
            "weakest_link_ge_90_cal": sum(1 for x in master_28 if x["weakest_link_cal_3pillar_pct"] >= 90),
            "weakest_link_ge_80": sum(1 for x in master_28 if x["weakest_link_3pillar_pct"] >= 80),
            "weakest_link_ge_80_cal": sum(1 for x in master_28 if x["weakest_link_cal_3pillar_pct"] >= 80),
            "weakest_link_ge_70": sum(1 for x in master_28 if x["weakest_link_3pillar_pct"] >= 70),
            "weakest_link_ge_50": sum(1 for x in master_28 if x["weakest_link_3pillar_pct"] >= 50),
            "weakest_link_lt_50": sum(1 for x in master_28 if x["weakest_link_3pillar_pct"] < 50),
            "weakest_link_lt_50_cal": sum(1 for x in master_28 if x["weakest_link_cal_3pillar_pct"] < 50),
            "open_weight_ge_80_any_full_pillar": sum(
                1 for x in open_rows
                if x["work_pass3_pct"] >= 80 or x["localize_cal_jury80_pct"] >= 80 or x["spoken_pass3_pct"] >= 80
            ),
            "open_weight_ge_90_any_full_pillar": sum(
                1 for x in open_rows
                if x["work_pass3_pct"] >= 90 or x["localize_cal_jury80_pct"] >= 90 or x["spoken_pass3_pct"] >= 90
            ),
            "open_weight_local_voice_pass3_max_pct": max(local_voice_scores) if local_voice_scores else 0.0,
            "spoken_effort_mismatch_count": sum(1 for x in master_28 if x["spoken_effort_mismatch"]),
        },
        "correlations": correlations,
        "reader_calibration": {
            "localize": loc_cal,
            "fluency_v34": fl_cal,
        },
        "verified_recounts": verified_recounts,
        "master_models": master_28,
        "v33_sensitivity": v33_by_model,
        "hear_10_languages": hear_summary,
        "spoken_top_15": sorted(v1["spoken_work_private"]["configurations"], key=lambda x: -x["pass3_pct"])[:15],
        "default_setting_deltas": v1["work_private_180"]["default_setting_deltas"],
        "answer_open_quarter_c1": v1["answer_open_quarter_c1"],
        "fluency_sanity_18": sanity,
        "fluency_audit_v34": fluency,
        "study1_summary": {
            "headline_verdict": s1["headline_verdict"],
            "spend_ledger": s1["spend_ledger"],
            "wave3_system_a_3seed": s1["wave3_system_a_3seed"],
            "paired_contrasts": s1["paired_contrasts"],
            "unit_economics": s1["unit_economics"],
            "safety_gate": s1["safety_gate"],
            "v1_board_references": s1["v1_board_references"],
            "error_decomposition_3seed": s1_err,
        },
    }
    OUT_PATH.write_text(json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes) | audited=${audited_usd:.2f} (~${pilot_usd+audited_usd:,.0f} incl pilot)")
    print("Localize reader FE:", loc_cal["reader_fixed_effects"])
    if fl_cal:
        print("V34 Fluency reader FE:", fl_cal["reader_fixed_effects"])
        print("neon4 vs fable52 common-5 R1:", fl_cal["neon4_vs_fable52_common5_r1"])
    print("Headline floor counts:", {k: bundle["headline_counts"][k] for k in ("weakest_link_ge_90_raw","weakest_link_ge_90_cal","weakest_link_ge_80","weakest_link_lt_50","weakest_link_lt_50_cal","spoken_effort_mismatch_count")})
    print("Study 1 3-seed error decomp:", s1_err)
    print("USSD per-screen latency sample (p50 / p90 / >10s%):")
    for m in ("kimi31","carbon4","qwen27","neon4","hydro4","fable52","dsflash","wonder","ember"):
        r = next(x for x in master_28 if x["model"] == m)
        print(f"  {m:10s} ep_p50={r['ussd_episode_p50_s']:5.1f}s  screen_p50={r['ussd_screen_p50_s']:5.1f}s (p90 {r['ussd_screen_p90_s']:5.1f}s, {r['ussd_screen_over_10s_pct']:5.1f}% >10s)  round_p50={r['ussd_round_p50_s']:4.1f}s")


if __name__ == "__main__":
    main()
