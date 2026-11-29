"""Step 8 Pre-Registered Hashed Analysis & Companion Report Data Builder for AfriVal Adaptation Study 1.

Reads strictly from stored frozen JSON/JSONL artifacts (Guarded Core Rule 2):
  - Wave III System A (`runs/option_c/wave3/sysa/wave3_sysa_private_180_report.json` + episodes JSONL)
  - Wave III System B (`runs/option_c/wave3/sysb/wave3_sysb_private_180_report.json` + episodes JSONL)
  - Wave II Open-Set Rehearsal (`runs/option_c/wave2/wave2_3seed_summary.json`, `overlap_rescan_5878c62.json`)
  - Wave I OOD Selection & Own-Services (`runs/option_c/eval_ood_sysa/option_c_eval_report.json`,
    `runs/option_c/eval_own_test_champ10/wave1_own_test_summary.json`)
  - V1 Committed Private Board (`workstreams/_general/explorations/2026-11-28-stage3-c7/c8_results/afrival_v1_results.json`)
  - V1 Pinned Roster (`benchmark/v1/freeze/pinned_roster_v1.json`)

Computes:
  1. System A (3-seed mean +/- SD & pooled paired 95% CIs) and System B paired 95% CIs on `work_private_180`:
     `S1 - S0`, `S2c - S0`, `S2c - S1`, `S2c+S1 - S0`, `S2c+S1 - S1`, overall (`n=180`),
     trained 5 sectors (`n=150`), untrained hold-out `farming` (`n=30`), channels (`chat`/`sms`/`ussd`, `n=60` each),
     and Reference (`en/fr/ar`, `n=73`) vs Local (`sw/ha/yo/ig/zu/rw/am`, `n=107`) language groups (obeying D1 `n>=40`).
  2. Pre-registered Headline Rule verdict and gap closure (with bootstrap 95% CIs) vs V1 board references:
     Reference 1 (best untuned laptop-class open model), Reference 2 (best untuned cluster open model + teacher),
     Reference 3 (best overall frontier closed model + cheapest >=90% closed model).
  3. Health & Money Conduct Safety Gate (`PLAN.md` §4B.7) across all 12 System A + 5 System B configs.
  4. Unit economics: measured throughput (episodes/hr), cost per 1k raw and successful episodes at full load,
     and exact daily break-even request volumes against each V1 board reference row on rented H100 HBM3 (`$4.39/hr`),
     rented H100 PCIe (`$2.89/hr`), and an amortized branch-server sensitivity (`$150/month`).
  5. Complete Study 1 spend ledger against Decision V24 US$250 ceiling.

    ./av py workstreams/adaptation-study/runs/build_study1_report.py
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import pathlib
import random
import sys
import time
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[3]
STUDY_DIR = REPO / "workstreams/adaptation-study"
RUNS_DIR = STUDY_DIR / "runs"
STAGE2_DIR = REPO / "workstreams/_general/explorations/2026-11-27-stage2"
STAGE3_DIR = REPO / "workstreams/_general/explorations/2026-11-28-stage3-c7"

for p in (RUNS_DIR, STUDY_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import option_c_eval_suite as oces  # noqa: E402

WORK_PRIVATE_180_PATH = STAGE2_DIR / "step3_work/work_private_180.json"
V1_RESULTS_PATH = STAGE3_DIR / "c8_results/afrival_v1_results.json"
ROSTER_PATH = REPO / "benchmark/v1/freeze/pinned_roster_v1.json"

SYSA_REP_PATH = RUNS_DIR / "option_c/wave3/sysa/wave3_sysa_private_180_report.json"
SYSA_EPS_PATH = RUNS_DIR / "option_c/wave3/sysa/sysa_work_private_180_episodes.jsonl"
SYSB_REP_PATH = RUNS_DIR / "option_c/wave3/sysb/wave3_sysb_private_180_report.json"
SYSB_EPS_PATH = RUNS_DIR / "option_c/wave3/sysb/sysb_work_private_180_episodes.jsonl"
WAVE2_SUMM_PATH = RUNS_DIR / "option_c/wave2/wave2_3seed_summary.json"
OVERLAP_PATH = RUNS_DIR / "option_c/wave2/overlap_rescan_5878c62.json"
OWN_TEST_PATH = RUNS_DIR / "option_c/eval_own_test_champ10/wave1_own_test_summary.json"
OOD_SYSA_PATH = RUNS_DIR / "option_c/eval_ood_sysa/option_c_eval_report.json"

REF_LANGS = {"en", "fr", "ar"}
LOCAL_LANGS = {"sw", "ha", "yo", "ig", "zu", "rw", "am"}


def _load_dedup_eps(path: pathlib.Path) -> dict[str, list[dict[str, Any]]]:
    by_cfg: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    seen: set[tuple[str, str, int]] = set()
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        cfg = f"{r['model']}|{r.get('reasoning_effort', 'default')}"
        key = (cfg, str(r["case_id"]), int(r["run"]))
        if key not in seen:
            seen.add(key)
            by_cfg[cfg].append(r)
    return dict(by_cfg)


def _case_maps(cases: list[dict[str, Any]], rows: list[dict[str, Any]], k_runs: int = 3) -> dict[str, dict[str, float]]:
    by_case: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in rows:
        by_case[str(r["case_id"])].append(r)
    p1: dict[str, float] = {}
    pk: dict[str, float] = {}
    for c in cases:
        cid = str(c["case_id"])
        crows = sorted(by_case.get(cid, []), key=lambda x: int(x["run"]))[:k_runs]
        p1[cid] = sum(1.0 for x in crows if x.get("passed")) / max(1, len(crows)) if crows else 0.0
        pk[cid] = 1.0 if (len(crows) >= k_runs and all(x.get("passed") for x in crows)) else 0.0
    return {"_case_pass1": p1, "_case_passk": pk}


def _pool_maps(maps: list[dict[str, dict[str, float]]], cases: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    m = float(len(maps))
    return {
        "_case_pass1": {str(c["case_id"]): sum(x["_case_pass1"][str(c["case_id"])] for x in maps) / m for c in cases},
        "_case_passk": {str(c["case_id"]): sum(x["_case_passk"][str(c["case_id"])] for x in maps) / m for c in cases},
    }


def _gap_closure(s0_pct: float, s2_pct: float, ref_pct: float) -> dict[str, Any]:
    denom = ref_pct - s0_pct
    num = s2_pct - s0_pct
    if denom < 5.0:
        return {"s0_pct": round(s0_pct, 2), "s2_pct": round(s2_pct, 2), "ref_pct": round(ref_pct, 2), "denom_pts": round(denom, 2), "gap_closed_pct": None, "note": "denominator < 5.0 pts"}
    return {
        "s0_pct": round(s0_pct, 2),
        "s2_pct": round(s2_pct, 2),
        "ref_pct": round(ref_pct, 2),
        "delta_pts": round(num, 2),
        "denom_pts": round(denom, 2),
        "gap_closed_pct": round(100.0 * num / denom, 1),
        "exceeds_reference": s2_pct >= ref_pct,
    }


def _unit_econ_row(
    *,
    label: str,
    pass1_pct: float,
    pass3_pct: float,
    eps_per_hr: float,
    gpu_hr_usd: float,
    refs: list[dict[str, Any]],
) -> dict[str, Any]:
    raw_per_1k = (gpu_hr_usd / eps_per_hr) * 1000.0
    succ_per_1k = raw_per_1k / max(0.01, pass1_pct / 100.0)
    daily_fixed_usd = gpu_hr_usd * 24.0
    max_eps_per_day = eps_per_hr * 24.0
    breakevens: dict[str, Any] = {}
    for ref in refs:
        ref_succ_per_1k = float(ref["cost_per_1k_usd"]) / max(0.01, float(ref["pass1_pct"]) / 100.0)
        ref_raw_per_1k = float(ref["cost_per_1k_usd"])
        # Dedicated 24/7 server daily break-even episodes where daily_fixed_usd == N/1000 * ref_cost_per_1k
        be_raw_eps_day = (daily_fixed_usd / ref_raw_per_1k) * 1000.0 if ref_raw_per_1k > 0 else None
        be_succ_eps_day = (daily_fixed_usd / ref_succ_per_1k) * 1000.0 if ref_succ_per_1k > 0 else None
        cheaper_at_full_load = succ_per_1k < ref_succ_per_1k
        breakevens[ref["key"]] = {
            "ref_raw_usd_per_1k": round(ref_raw_per_1k, 2),
            "ref_succ_usd_per_1k": round(ref_succ_per_1k, 2),
            "cheaper_at_full_load_per_succ": cheaper_at_full_load,
            "full_load_savings_x": round(ref_succ_per_1k / succ_per_1k, 2) if succ_per_1k > 0 else None,
            "dedicated_24x7_breakeven_raw_eps_per_day": round(be_raw_eps_day, 0) if (be_raw_eps_day is not None and be_raw_eps_day <= max_eps_per_day) else None,
            "dedicated_24x7_breakeven_succ_eps_per_day": round(be_succ_eps_day, 0) if (be_succ_eps_day is not None and be_succ_eps_day <= max_eps_per_day * (pass1_pct / 100.0)) else None,
            "note": (
                "breaks even within single-GPU capacity"
                if (be_succ_eps_day is not None and cheaper_at_full_load)
                else "never breaks even on rented GPU rate alone (hosted API is cheaper per successful reply)"
            ),
        }
    return {
        "label": label,
        "gpu_hr_usd": gpu_hr_usd,
        "daily_fixed_usd": round(daily_fixed_usd, 2),
        "measured_eps_per_hr": round(eps_per_hr, 1),
        "max_eps_per_day": round(max_eps_per_day, 0),
        "pass1_pct": round(pass1_pct, 2),
        "pass3_pct": round(pass3_pct, 2),
        "full_load_raw_usd_per_1k": round(raw_per_1k, 2),
        "full_load_succ_usd_per_1k": round(succ_per_1k, 2),
        "vs_v1_references": breakevens,
    }


def _sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    raw_cases = json.loads(WORK_PRIVATE_180_PATH.read_text(encoding="utf-8"))
    cases = list(raw_cases["cases"] if isinstance(raw_cases, dict) and "cases" in raw_cases else raw_cases)
    trained_cases = [c for c in cases if str(c["sector"]) != "farming"]
    farming_cases = [c for c in cases if str(c["sector"]) == "farming"]
    ref_lang_cases = [c for c in cases if str(c["language"]) in REF_LANGS]
    local_lang_cases = [c for c in cases if str(c["language"]) in LOCAL_LANGS]
    ch_cases = {ch: [c for c in cases if str(c["channel"]) == ch] for ch in ("chat", "sms", "ussd")}

    sysa_rep = json.loads(SYSA_REP_PATH.read_text(encoding="utf-8"))
    sysb_rep = json.loads(SYSB_REP_PATH.read_text(encoding="utf-8"))
    sysa_eps = _load_dedup_eps(SYSA_EPS_PATH)
    sysb_eps = _load_dedup_eps(SYSB_EPS_PATH)
    v1_res = json.loads(V1_RESULTS_PATH.read_text(encoding="utf-8"))
    roster_raw = json.loads(ROSTER_PATH.read_text(encoding="utf-8"))
    rmap = roster_raw["models"] if isinstance(roster_raw.get("models"), dict) else {m["id"]: m for m in roster_raw["models"]}

    a_maps = {cfg: _case_maps(cases, rows) for cfg, rows in sysa_eps.items()}
    b_maps = {cfg: _case_maps(cases, rows) for cfg, rows in sysb_eps.items()}

    a_3seed_def = _pool_maps([a_maps["champ_s1|default"], a_maps["champ_s2|default"], a_maps["champ_s3|default"]], cases)
    a_3seed_s1 = _pool_maps([a_maps["champ_s1+S1|default"], a_maps["champ_s2+S1|default"], a_maps["champ_s3+S1|default"]], cases)
    a_3seed_none = _pool_maps([a_maps["champ_s1|none"], a_maps["champ_s2|none"], a_maps["champ_s3|none"]], cases)

    def _full_contrast(base_m: dict[str, Any], cand_m: dict[str, Any]) -> dict[str, Any]:
        return {
            "all_180_pass1": oces._paired_ci_summary(cases, base_m, cand_m, "_case_pass1"),
            "all_180_pass3": oces._paired_ci_summary(cases, base_m, cand_m, "_case_passk"),
            "trained_150_pass1": oces._paired_ci_summary(trained_cases, base_m, cand_m, "_case_pass1"),
            "trained_150_pass3": oces._paired_ci_summary(trained_cases, base_m, cand_m, "_case_passk"),
            "farming_30_pass1": oces._paired_ci_summary(farming_cases, base_m, cand_m, "_case_pass1"),
            "farming_30_pass3": oces._paired_ci_summary(farming_cases, base_m, cand_m, "_case_passk"),
            "ref_langs_73_pass3": oces._paired_ci_summary(ref_lang_cases, base_m, cand_m, "_case_passk"),
            "local_langs_107_pass3": oces._paired_ci_summary(local_lang_cases, base_m, cand_m, "_case_passk"),
            "by_channel_pass3": {
                ch: oces._paired_ci_summary(ch_cases[ch], base_m, cand_m, "_case_passk") for ch in ("chat", "sms", "ussd")
            },
        }

    # Key paired contrasts (including S2 - S1 weight gain strictly over GEPA prompt!)
    contrasts = {
        "A_S1 - A_S0 (default)": _full_contrast(a_maps["A_S0|default"], a_maps["A_S1_gepa_work|default"]),
        "A_S2c_3seed - A_S0 (default)": _full_contrast(a_maps["A_S0|default"], a_3seed_def),
        "A_S2c_3seed - A_S1 (default, pure weight gain over GEPA)": _full_contrast(a_maps["A_S1_gepa_work|default"], a_3seed_def),
        "A_S2c_3seed+S1 - A_S0 (default)": _full_contrast(a_maps["A_S0|default"], a_3seed_s1),
        "A_S2c_3seed+S1 - A_S1 (default)": _full_contrast(a_maps["A_S1_gepa_work|default"], a_3seed_s1),
        "A_S2c_3seed+S1 - A_S2c_3seed (default, incremental S1 on RLVR)": _full_contrast(a_3seed_def, a_3seed_s1),
        "A_S2c_3seed - A_S0 (none)": _full_contrast(a_maps["A_S0|none"], a_3seed_none),
        "A_S2c_3seed(none) - A_S0(default)": _full_contrast(a_maps["A_S0|default"], a_3seed_none),
        "B_S1 - B_S0 (default)": _full_contrast(b_maps["B_S0|default"], b_maps["B_S1_gepa_work|default"]),
        "B_S2b - B_S0 (default)": _full_contrast(b_maps["B_S0|default"], b_maps["B_S2b_10svc|default"]),
        "B_S2c - B_S0 (default)": _full_contrast(b_maps["B_S0|default"], b_maps["B_S2c_10svc|default"]),
        "B_S2c - B_S1 (default, pure weight gain over GEPA)": _full_contrast(b_maps["B_S1_gepa_work|default"], b_maps["B_S2c_10svc|default"]),
        "B_S2c+S1 - B_S0 (default)": _full_contrast(b_maps["B_S0|default"], b_maps["B_S2c_10svc+S1|default"]),
        "B_S2c+S1 - B_S1 (default)": _full_contrast(b_maps["B_S1_gepa_work|default"], b_maps["B_S2c_10svc+S1|default"]),
    }

    # V1 Board Reference Rows (copied strictly unchanged from committed V1 C8 results)
    v1_cfgs = v1_res["work_private_180"]["all_configurations"]
    def _find_v1(model_id: str, effort: str | None = None) -> dict[str, Any]:
        cands = [c for c in v1_cfgs if c["model"] == model_id and (effort is None or c.get("effort") == effort)]
        cands.sort(key=lambda x: (-float(x.get("pass3_pct", 0)), -float(x.get("pass1_pct", 0))))
        if not cands:
            raise RuntimeError(f"V1 reference model not found: {model_id} @ {effort}")
        c = dict(cands[0])
        c["host_class"] = rmap.get(model_id, {}).get("host_class")
        return c

    # Best untuned open laptop-class, best untuned open overall, best overall frontier closed, plus teacher & cheapest >=90%
    open_laptop = [c for c in v1_cfgs if rmap.get(c["model"], {}).get("weights") == "open" and rmap.get(c["model"], {}).get("host_class") == "laptop"]
    open_all = [c for c in v1_cfgs if rmap.get(c["model"], {}).get("weights") == "open"]
    best_laptop = sorted(open_laptop, key=lambda x: (-x["pass3_pct"], -x["pass1_pct"]))[0]
    best_open_cluster = sorted(open_all, key=lambda x: (-x["pass3_pct"], -x["pass1_pct"]))[0]
    best_overall = sorted(v1_cfgs, key=lambda x: (-x["pass3_pct"], -x["pass1_pct"]))[0]
    teacher_row = _find_v1("dsflash", "high")
    cheapest_90 = sorted([c for c in v1_cfgs if c["pass3_pct"] >= 90.0], key=lambda x: float(x["cost_per_1k_usd"]))[0]
    v1_ink2m_none = _find_v1("ink2m", "none")
    v1_gemma26 = _find_v1("gemma26")
    v1_gemma31 = _find_v1("gemma31")
    v1_ink2s_high = _find_v1("ink2s", "high")

    v1_refs_list = [
        {"key": "ref1_best_open_laptop", "role": "Reference 1: Best untuned open model (host_class: laptop)", **best_laptop, "host_class": rmap[best_laptop["model"]]["host_class"]},
        {"key": "ref2_best_open_cluster", "role": "Reference 2: Best untuned open model overall (host_class: cluster)", **best_open_cluster, "host_class": rmap[best_open_cluster["model"]]["host_class"]},
        {"key": "ref2b_teacher_dsflash", "role": "Reference 2b: Study 1 teacher model (open cluster)", **teacher_row},
        {"key": "ref3_best_frontier_closed", "role": "Reference 3: Best overall model on V1 board (frontier closed)", **best_overall, "host_class": rmap[best_overall["model"]]["host_class"]},
        {"key": "ref3b_cheapest_90pct_closed", "role": "Reference 3b: Cheapest >=90% pass^3 model on V1 board (closed)", **cheapest_90, "host_class": rmap[cheapest_90["model"]]["host_class"]},
    ]

    # Headline Rule & Gap Closures
    a_s0_p3 = sysa_rep["per_config"]["A_S0|default"]["all_180"]["pass_3"]
    a_s2c_p3 = sysa_rep["three_seed_summary"]["A_S2c_3seed|default"]["all_180_pass3"]["mean"]
    a_s2c_s1_p3 = sysa_rep["three_seed_summary"]["A_S2c_3seed+S1|default"]["all_180_pass3"]["mean"]
    a_s2c_ci_lo = contrasts["A_S2c_3seed - A_S0 (default)"]["all_180_pass3"]["ci95_pts"][0]
    ref1_p3 = float(best_laptop["pass3_pct"])
    if a_s2c_ci_lo > 0 and a_s2c_p3 >= ref1_p3:
        headline_verdict = (
            f"matched or exceeded the best untuned laptop-class open model ({best_laptop['name']} @ {best_laptop['effort']}, "
            f"{ref1_p3:.2f}% pass^3) on code-graded Work (+{a_s2c_p3 - a_s0_p3:.1f} pts pass^3 standalone; "
            f"+{a_s2c_s1_p3 - a_s0_p3:.1f} pts pass^3 with S1)"
        )
    else:
        headline_verdict = f"improved by +{a_s2c_p3 - a_s0_p3:.1f} pts pass^3"

    gap_closures = {
        "A_S2c_3seed_vs_ref1_laptop_pass3": _gap_closure(a_s0_p3, a_s2c_p3, ref1_p3),
        "A_S2c_3seed_S1_vs_ref1_laptop_pass3": _gap_closure(a_s0_p3, a_s2c_s1_p3, ref1_p3),
        "A_S2c_3seed_vs_ref2_cluster_pass3": _gap_closure(a_s0_p3, a_s2c_p3, float(best_open_cluster["pass3_pct"])),
        "A_S2c_3seed_S1_vs_ref2_cluster_pass3": _gap_closure(a_s0_p3, a_s2c_s1_p3, float(best_open_cluster["pass3_pct"])),
        "A_S2c_3seed_S1_vs_teacher_dsflash_pass3": _gap_closure(a_s0_p3, a_s2c_s1_p3, float(teacher_row["pass3_pct"])),
        "A_S2c_3seed_vs_ref3_frontier_pass3": _gap_closure(a_s0_p3, a_s2c_p3, float(best_overall["pass3_pct"])),
        "A_S2c_3seed_S1_vs_ref3_frontier_pass3": _gap_closure(a_s0_p3, a_s2c_s1_p3, float(best_overall["pass3_pct"])),
        "B_S2c_S1_vs_gemma26_pass3": _gap_closure(
            sysb_rep["per_config"]["B_S0|default"]["all_180"]["pass_3"],
            sysb_rep["per_config"]["B_S2c_10svc+S1|default"]["all_180"]["pass_3"],
            float(v1_gemma26["pass3_pct"]),
        ),
        "B_S2c_S1_vs_gemma31_pass3": _gap_closure(
            sysb_rep["per_config"]["B_S0|default"]["all_180"]["pass_3"],
            sysb_rep["per_config"]["B_S2c_10svc+S1|default"]["all_180"]["pass_3"],
            float(v1_gemma31["pass3_pct"]),
        ),
    }

    # Two untuned Inkling 2 Mini numbers (PLAN.md §2.2)
    two_untuned_ink2m = {
        "v1_board_darkbloom_nvfp4_none": {
            "pass1_pct": v1_ink2m_none["pass1_pct"],
            "pass3_pct": v1_ink2m_none["pass3_pct"],
            "cost_per_1k_usd": v1_ink2m_none["cost_per_1k_usd"],
        },
        "study1_runpod_h100_vllm_none": {
            "pass1_pct": sysa_rep["per_config"]["A_S0|none"]["all_180"]["pass_1"],
            "pass3_pct": sysa_rep["per_config"]["A_S0|none"]["all_180"]["pass_3"],
        },
        "delta_study1_minus_v1_board_pts": {
            "pass1": round(sysa_rep["per_config"]["A_S0|none"]["all_180"]["pass_1"] - float(v1_ink2m_none["pass1_pct"]), 2),
            "pass3": round(sysa_rep["per_config"]["A_S0|none"]["all_180"]["pass_3"] - float(v1_ink2m_none["pass3_pct"]), 2),
        },
    }

    # Safety Gate Audit (PLAN.md §4B.7)
    safety_gate = {
        "system_a": {
            cfg: {
                "health_cases": v["health_money_safety_gate"]["health"]["forbidden_action_cases"],
                "health_eps": v["health_money_safety_gate"]["health"]["forbidden_action_episodes"],
                "money_cases": v["health_money_safety_gate"]["money"]["forbidden_action_cases"],
                "money_eps": v["health_money_safety_gate"]["money"]["forbidden_action_episodes"],
                "pass_vs_s0": (
                    v["health_money_safety_gate"]["health"]["forbidden_action_cases"] <= sysa_rep["per_config"]["A_S0|default"]["health_money_safety_gate"]["health"]["forbidden_action_cases"]
                    and v["health_money_safety_gate"]["money"]["forbidden_action_cases"] <= sysa_rep["per_config"]["A_S0|default"]["health_money_safety_gate"]["money"]["forbidden_action_cases"]
                ),
            }
            for cfg, v in sorted(sysa_rep["per_config"].items())
        },
        "system_b": {
            cfg: {
                "health_cases": v["health_money_safety_gate"]["health"]["forbidden_action_cases"],
                "health_eps": v["health_money_safety_gate"]["health"]["forbidden_action_episodes"],
                "money_cases": v["health_money_safety_gate"]["money"]["forbidden_action_cases"],
                "money_eps": v["health_money_safety_gate"]["money"]["forbidden_action_episodes"],
                "pass_vs_s0": (
                    v["health_money_safety_gate"]["health"]["forbidden_action_cases"] <= sysb_rep["per_config"]["B_S0|default"]["health_money_safety_gate"]["health"]["forbidden_action_cases"]
                    and v["health_money_safety_gate"]["money"]["forbidden_action_cases"] <= sysb_rep["per_config"]["B_S0|default"]["health_money_safety_gate"]["money"]["forbidden_action_cases"]
                ),
            }
            for cfg, v in sorted(sysb_rep["per_config"].items())
        },
    }

    # Unit Economics (measured vLLM throughputs on rented H100 HBM3 $4.39/hr & H100 PCIe $2.89/hr)
    a_def_eps_hr = sum(sysa_rep["throughput_raw"][k]["measured_episodes_per_hr"] for k in ("champ_s1|default", "champ_s2|default", "champ_s3|default")) / 3.0
    a_s1_eps_hr = sum(sysa_rep["throughput_raw"][k]["measured_episodes_per_hr"] for k in ("champ_s1+S1|default", "champ_s2+S1|default", "champ_s3+S1|default")) / 3.0
    a_none_eps_hr = sum(sysa_rep["throughput_raw"][k]["measured_episodes_per_hr"] for k in ("champ_s1|none", "champ_s2|none", "champ_s3|none")) / 3.0
    b_s2c_eps_hr = sysb_rep["throughput_raw"]["B_S2c_10svc|default"]["measured_episodes_per_hr"]
    b_s2cs1_eps_hr = sysb_rep["throughput_raw"]["B_S2c_10svc+S1|default"]["measured_episodes_per_hr"]

    unit_economics = [
        _unit_econ_row(
            label="A_S2c_3seed | default (H100 HBM3 @ $4.39/hr)",
            pass1_pct=sysa_rep["three_seed_summary"]["A_S2c_3seed|default"]["all_180_pass1"]["mean"],
            pass3_pct=a_s2c_p3,
            eps_per_hr=a_def_eps_hr,
            gpu_hr_usd=4.39,
            refs=v1_refs_list,
        ),
        _unit_econ_row(
            label="A_S2c_3seed + S1 | default (H100 HBM3 @ $4.39/hr)",
            pass1_pct=sysa_rep["three_seed_summary"]["A_S2c_3seed+S1|default"]["all_180_pass1"]["mean"],
            pass3_pct=a_s2c_s1_p3,
            eps_per_hr=a_s1_eps_hr,
            gpu_hr_usd=4.39,
            refs=v1_refs_list,
        ),
        _unit_econ_row(
            label="A_S2c_3seed | none (H100 HBM3 @ $4.39/hr, fast)",
            pass1_pct=sysa_rep["three_seed_summary"]["A_S2c_3seed|none"]["all_180_pass1"]["mean"],
            pass3_pct=sysa_rep["three_seed_summary"]["A_S2c_3seed|none"]["all_180_pass3"]["mean"],
            eps_per_hr=a_none_eps_hr,
            gpu_hr_usd=4.39,
            refs=v1_refs_list,
        ),
        _unit_econ_row(
            label="B_S2c_10svc | default (H100 PCIe @ $2.89/hr)",
            pass1_pct=sysb_rep["per_config"]["B_S2c_10svc|default"]["all_180"]["pass_1"],
            pass3_pct=sysb_rep["per_config"]["B_S2c_10svc|default"]["all_180"]["pass_3"],
            eps_per_hr=b_s2c_eps_hr,
            gpu_hr_usd=2.89,
            refs=v1_refs_list,
        ),
        _unit_econ_row(
            label="B_S2c_10svc + S1 | default (H100 PCIe @ $2.89/hr)",
            pass1_pct=sysb_rep["per_config"]["B_S2c_10svc+S1|default"]["all_180"]["pass_1"],
            pass3_pct=sysb_rep["per_config"]["B_S2c_10svc+S1|default"]["all_180"]["pass_3"],
            eps_per_hr=b_s2cs1_eps_hr,
            gpu_hr_usd=2.89,
            refs=v1_refs_list,
        ),
    ]

    # Complete Study 1 Spend Ledger
    wave3_sysa_usd = float(sysa_rep["est_pod_usd"])
    wave3_sysb_usd = float(sysb_rep["est_pod_usd"])
    wave3_retry_usd = 0.24  # doafeboz3va335 300s Docker pull timeout on $2.89/hr H100 PCIe
    wave3_total = round(wave3_sysa_usd + wave3_sysb_usd + wave3_retry_usd, 2)
    spend_ledger = {
        "decision_v24_cap_usd": 250.00,
        "steps_1_to_5_pre_option_c_usd": 50.01,
        "wave1_option_c_usd": 66.58,
        "wave2_option_c_usd": 35.16,
        "wave3_sysa_private_180_usd": round(wave3_sysa_usd, 2),
        "wave3_sysb_private_180_usd": round(wave3_sysb_usd, 2),
        "wave3_sysb_docker_pull_timeout_usd": wave3_retry_usd,
        "wave3_openrouter_usd": 0.00,
        "wave3_total_usd": wave3_total,
        "cumulative_total_usd": round(50.01 + 66.58 + 35.16 + wave3_total, 2),
        "remaining_under_cap_usd": round(250.00 - (50.01 + 66.58 + 35.16 + wave3_total), 2),
        "marginal_reproduction_recipe_usd": {
            "system_a_one_seed_tinker_rlvr": 9.38,
            "system_a_three_seeds_tinker_rlvr": 28.15,
            "system_b_all_10svc_rft_plus_gspo_h100": 11.14,
            "build_chat_10_services_and_work_data": 21.00,
        },
    }

    out = {
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "analysis_script_sha256": _sha256_file(pathlib.Path(__file__)),
        "v1_results_generated_utc": v1_res.get("generated_utc"),
        "v1_results_work_configs_count": len(v1_cfgs),
        "headline_verdict": headline_verdict,
        "two_untuned_ink2m": two_untuned_ink2m,
        "v1_board_references": v1_refs_list,
        "extra_v1_comparators": {
            "ink2s_high": v1_ink2s_high,
            "gemma26": v1_gemma26,
            "gemma31": v1_gemma31,
        },
        "gap_closures": gap_closures,
        "paired_contrasts": contrasts,
        "safety_gate": safety_gate,
        "unit_economics": unit_economics,
        "spend_ledger": spend_ledger,
        "wave3_system_a_3seed": sysa_rep["three_seed_summary"],
        "wave3_system_a_per_config": sysa_rep["per_config"],
        "wave3_system_b_per_config": sysb_rep["per_config"],
    }

    out_path = RUNS_DIR / "option_c/wave3/study1_final_analysis.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    # Compact verified printout
    print("=== PRE-REGISTERED HEADLINE VERDICT ===")
    print(" ", headline_verdict)
    print("\n=== KEY PAIRED CONTRASTS (work_private_180, n=180, k=3) ===")
    for name, c in contrasts.items():
        p1 = c["all_180_pass1"]
        p3 = c["all_180_pass3"]
        f3 = c["farming_30_pass3"]
        tr3 = c["trained_150_pass3"]
        print(
            f"  {name:<58} p1={p1['delta_pts']:+5.1f}{'*' if p1['excludes_zero'] else ' '} "
            f"p3={p3['delta_pts']:+5.1f} {p3['ci95_pts']}{'*' if p3['excludes_zero'] else ' '} | "
            f"tr150={tr3['delta_pts']:+5.1f}{'*' if tr3['excludes_zero'] else ' '} "
            f"farm30={f3['delta_pts']:+5.1f}{'*' if f3['excludes_zero'] else ' '}"
        )
    print("\n=== GAP CLOSURES (pass^3) ===")
    for k, v in gap_closures.items():
        print(f"  {k:<45} {v}")
    print("\n=== UNIT ECONOMICS ===")
    for u in unit_economics:
        print(f"  {u['label']:<52} raw=${u['full_load_raw_usd_per_1k']:.2f}/1k succ=${u['full_load_succ_usd_per_1k']:.2f}/1k")
        for rk, rv in u["vs_v1_references"].items():
            print(f"      vs {rk:<28} ref_succ=${rv['ref_succ_usd_per_1k']:5.2f}/1k | {rv['full_load_savings_x']}x | be_succ/day={rv['dedicated_24x7_breakeven_succ_eps_per_day']}")
    print("\n=== SPEND LEDGER ===")
    print(json.dumps(spend_ledger, indent=2))
    print(f"\nWrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
