"""Wave II (Steps 6a/6b/6c) V1 `5878c62` Frozen Open-Set Rehearsal Evaluator (Decisions V24/V27/V30/V31).

Runs STRICTLY read-only against V1's frozen OPEN files ONLY (hard-blocks any private-set path):
  1. `work_open_54.json` (54 V1 frozen open `Work` cases × `k=3` = 162 eps/config on canonical `DESKS_6`
     + `benchmark/v1/work_protocol.py`), with workflow-clustered paired bootstrap 95% CIs (`B=2,000`)
     reported overall (`n=54`), on the 5 trained sectors (`n=45`), on the untrained hold-out `farming`
     sector (`n=9`), and by channel (`chat`, `sms`, `ussd`).
  2. `localize_open_45.json` (45 V1 frozen open `Localize` notices across `am`, `yo`, `rw`) using V1's
     exact `run_step1_localize.build_localize_messages` & `grade_code_checks`.
  3. `open_set_runtime_v1.0.jsonl` (880 V1 frozen open `Answer` / `Understand` / `Batch` items at
     `reasoning_effort="none"`, or interactive subset) for L1-L2 + forgetting / transfer check.
  4. Optional `--grade-localize-jury` (offline after pod exits): grades code-passing `localize_open_45`
     replies on OpenRouter using `~/.afrival_study_openrouter_key` with V1's exact 7-maker Anchored Jury
     excluding BOTH `DeepSeek` (teacher maker) and the student's maker (>=5 independent makers, 10-min
     V1 idle guard).

Zero edits to `benchmark/` or Stage II files. ALWAYS terminates RunPod pod in `finally:`.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import json
import pathlib
import sys
import threading
import time
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[3]
BM = REPO / "benchmark"
STUDY_DIR = REPO / "workstreams/adaptation-study"
RUNS_DIR = STUDY_DIR / "runs"
STAGE2_DIR = REPO / "workstreams/_general/explorations/2026-11-27-stage2"
CAL_A_DIR = REPO / "workstreams/_general/explorations/2026-11-26-v1-calibration"
A2_DIR = REPO / "workstreams/_general/explorations/2026-11-27-gate-a2"

for p in (BM, RUNS_DIR, STUDY_DIR, STAGE2_DIR, CAL_A_DIR, A2_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import check_gates  # noqa: E402
import option_c_common as occ  # noqa: E402
import option_c_eval_suite as oces  # noqa: E402
import run_step1_localize as S1LOC  # noqa: E402
import runpod_gpu  # noqa: E402
import step3_desks as SD  # noqa: E402
import step5_gepa_and_eval as s5  # noqa: E402
import step5_option_sb_work_eval as s5w  # noqa: E402
import study_harness  # noqa: E402
from v1 import orclient  # noqa: E402
from v1.pipeline import CostLedger, provider_slug_for  # noqa: E402

WORK_OPEN_54_PATH = STAGE2_DIR / "step3_work/work_open_54.json"
LOCALIZE_OPEN_45_PATH = STAGE2_DIR / "step3_localize/localize_open_45.json"
ANSWER_OPEN_PATH = BM / "v1/freeze/_private/open_set_runtime_v1.0.jsonl"
ROSTER_PATH = BM / "v1/freeze/pinned_roster_v1.json"


def _assert_open_only(p: pathlib.Path) -> None:
    low = str(p).lower()
    if "private_set" in low or "work_private" in low or "localize_private" in low:
        raise RuntimeError(f"HARD BLOCK (Gate G2 / V24): Wave II open rehearsal refuses private file {p}")


def load_v1_open_work_and_desks() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    _assert_open_only(WORK_OPEN_54_PATH)
    cases = json.loads(WORK_OPEN_54_PATH.read_text(encoding="utf-8"))
    desks_by_pack = {str(c["pack_id"]): SD.DESKS_6[str(c["sector"])] for c in cases}
    return cases, desks_by_pack


def load_v1_open_localize() -> list[dict[str, Any]]:
    _assert_open_only(LOCALIZE_OPEN_45_PATH)
    return json.loads(LOCALIZE_OPEN_45_PATH.read_text(encoding="utf-8"))


def run_vllm_localize_config(
    *,
    base_url: str,
    served_model: str,
    rung_label: str,
    vendor: str,
    notices: list[dict[str, Any]],
    out_jsonl: pathlib.Path,
    reasoning_effort: str = "default",
    system_prefix: str | None = None,
    max_workers: int = 16,
) -> dict[str, Any]:
    """Score 45 V1 frozen open Localize notices on self-hosted vLLM with deterministic code checks."""
    done: dict[str, dict[str, Any]] = {}
    if out_jsonl.is_file():
        for ln in out_jsonl.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            if r.get("model") == rung_label and r.get("reasoning_effort") == reasoning_effort and not r.get("error"):
                done[str(r["notice_id"])] = r

    todo = [n for n in notices if str(n["notice_id"]) not in done]
    wlock = threading.Lock()
    t0 = time.perf_counter()

    def _one(n: dict[str, Any]) -> None:
        msgs = S1LOC.build_localize_messages(n, explicit_cache_control=False)
        if system_prefix:
            msgs = study_harness.inject_system_prefix(msgs, system_prefix)
        res = study_harness.vllm_chat_complete(
            base_url,
            served_model,
            msgs,
            channel="sms",
            max_tokens=orclient.CHANNEL_MAX_TOKENS["sms"],
            temperature=1.0,
            reasoning_effort=reasoning_effort,
            protocol="single_turn",
            vendor=vendor,
        )
        reply = str(res.get("reply") or "").strip()
        if len(reply) >= 2 and ((reply[0] == '"' and reply[-1] == '"') or (reply[0] == "'" and reply[-1] == "'")):
            reply = reply[1:-1].strip()
        code_chk = S1LOC.grade_code_checks(n, reply) if not res.get("error") else {"code_pass": False}
        rec = {
            "model": rung_label,
            "vendor": vendor,
            "served_model": served_model,
            "reasoning_effort": reasoning_effort,
            "notice_id": n["notice_id"],
            "language": n["language"],
            "pack_id": n["pack_id"],
            "sector": n["sector"],
            "max_segments": n["max_segments"],
            "source_en": n["source_en"],
            "reply": reply,
            "code": code_chk,
            "tokens_reasoning": res.get("tokens_reasoning"),
            "latency_s": res.get("latency_s"),
            "error": res.get("error"),
        }
        with wlock:
            done[str(n["notice_id"])] = rec
            out_jsonl.parent.mkdir(parents=True, exist_ok=True)
            with out_jsonl.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    if todo:
        with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
            list(ex.map(_one, todo))

    rows = [done[str(n["notice_id"])] for n in notices if str(n["notice_id"]) in done]
    by_lang: dict[str, dict[str, Any]] = {}
    for lg in ("am", "yo", "rw"):
        lr = [r for r in rows if r["language"] == lg]
        by_lang[lg] = {
            "n": len(lr),
            "code_pass_pct": round(100.0 * sum(1 for r in lr if (r.get("code") or {}).get("code_pass")) / max(1, len(lr)), 2),
        }
    return {
        "rung": rung_label,
        "reasoning_effort": reasoning_effort,
        "n_notices": len(rows),
        "code_pass_pct": round(100.0 * sum(1 for r in rows if (r.get("code") or {}).get("code_pass")) / max(1, len(rows)), 2),
        "by_language": by_lang,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }


def grade_localize_with_excluded_jury(
    *,
    cands_jsonl: pathlib.Path,
    jury_out_jsonl: pathlib.Path,
    excluded_vendors: set[str],
    max_usd: float = 5.0,
    max_workers: int = 16,
) -> dict[str, Any]:
    """Grade code-passing Localize replies with V1's 7-maker Anchored Jury excluding teacher + student makers."""
    study_harness.configure_study_openrouter_key()
    study_harness.assert_no_active_v1_collision()

    raw_roster = json.loads(ROSTER_PATH.read_text(encoding="utf-8"))
    models_raw = raw_roster.get("models")
    roster = (
        {mid: {**m, "id": mid} for mid, m in models_raw.items()}
        if isinstance(models_raw, dict)
        else {m["id"]: dict(m) for m in (models_raw or [])}
    )
    ex_low = {v.strip().lower() for v in excluded_vendors}
    active_jury = [(rid, eff) for rid, eff in S1LOC.CERTIFIED_JURY_7 if roster[rid]["vendor"].strip().lower() not in ex_low]
    if len({roster[rid]["vendor"] for rid, _ in active_jury}) < 4:
        raise RuntimeError(f"Localize jury fell below 4 makers after excluding {excluded_vendors}: {active_jury}")

    ssa = json.loads(S1LOC.SSA_PATH.read_text(encoding="utf-8"))
    anchors_by_lang = {
        lg: S1LOC.C3.select_train_anchors(ssa[S1LOC.C3.TRAIN_SPLIT_MAP[lg]], k=12)
        for lg in ("am", "yo", "rw")
    }

    # Deduplicate candidates by (model, reasoning_effort, notice_id)
    cands: dict[tuple[str, str, str], dict[str, Any]] = {}
    for ln in cands_jsonl.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if not r.get("error"):
            cands[(r["model"], r.get("reasoning_effort", "default"), r["notice_id"])] = r

    # Existing jury votes
    votes: dict[tuple[str, str], dict[str, Any]] = {}
    if jury_out_jsonl.is_file():
        for ln in jury_out_jsonl.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            v = json.loads(ln)
            if v.get("score") is not None and not v.get("error"):
                votes[(v["item_key"], v["reader_id"])] = v

    jobs: list[dict[str, Any]] = []
    for (mid, eff_c, nid), rec in sorted(cands.items()):
        if not (rec.get("code") or {}).get("code_pass"):
            continue
        ikey = f"{mid}|{eff_c}__{nid}"
        for rid, reff in active_jury:
            if (ikey, rid) not in votes:
                jobs.append({
                    "item_key": ikey,
                    "candidate_key": f"{mid}|{eff_c}",
                    "notice_id": nid,
                    "language": rec["language"],
                    "src_sent": rec["source_en"],
                    "tgt_sent": rec["reply"],
                    "reader_id": rid,
                    "reader_effort": reff,
                })

    print(
        f"[Localize Jury] active_makers={len(active_jury)} (excluded={sorted(excluded_vendors)}) "
        f"cached_votes={len(votes)} todo={len(jobs)} cap=${max_usd:.2f}",
        flush=True,
    )
    ledger = CostLedger(
        {"localize_jury": max_usd},
        total_cap_usd=max_usd,
        stop_multiplier=2.0,
        spend_fn=orclient.spend,
        reserve_usd=2.0,
    )
    wlock = threading.Lock()

    def _vote(j: dict[str, Any]) -> None:
        m = roster[j["reader_id"]]
        exp_cc = bool(m.get("explicit_cache_control"))
        msgs = S1LOC.build_service_jury_messages(
            j["language"], anchors_by_lang[j["language"]], j["src_sent"], j["tgt_sent"], explicit_cache_control=exp_cc
        )
        res = orclient.chat_stream(
            canonical_slug=m["canonical_slug"],
            messages=msgs,
            channel="chat",
            max_tokens=512,
            provider=provider_slug_for(m),
            quantizations=S1LOC._quant_list(m),
            reasoning_effort=j["reader_effort"],
            exclude_reasoning=True,
            temperature=0.0,
            supports_temperature=bool(m.get("supports_temperature", True)),
            is_reasoning_model=bool(m.get("is_reasoning_model")),
            fetch_gen_record=False,
            timeout=60.0,
            max_wall_s=90.0,
            retries=3,
            raise_on_credit_error=True,
        )
        ledger.record("localize_jury", float(res.get("cost_usd") or 0.0))
        parsed = S1LOC.C3.parse_score(str(res.get("reply") or "")) if not res.get("error") else None
        rec = {
            "item_key": j["item_key"],
            "candidate_key": j["candidate_key"],
            "notice_id": j["notice_id"],
            "language": j["language"],
            "reader_id": j["reader_id"],
            "reader_vendor": m["vendor"],
            "score": parsed,
            "cost_usd": res.get("cost_usd"),
            "error": res.get("error") or (None if parsed is not None else "parse_failed"),
        }
        with wlock:
            if rec["score"] is not None:
                votes[(j["item_key"], j["reader_id"])] = rec
            jury_out_jsonl.parent.mkdir(parents=True, exist_ok=True)
            with jury_out_jsonl.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    if jobs:
        with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
            list(ex.map(_vote, jobs))

    # Aggregate per candidate_key
    by_ck: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for (mid, eff_c, nid), rec in cands.items():
        by_ck[f"{mid}|{eff_c}"].append(rec)

    summaries: dict[str, Any] = {}
    for ck, rows in sorted(by_ck.items()):
        cp_n = j80_n = j85_n = 0
        j_means: list[float] = []
        for r in rows:
            if (r.get("code") or {}).get("code_pass"):
                cp_n += 1
                ikey = f"{ck}__{r['notice_id']}"
                sc = [float(votes[(ikey, rid)]["score"]) for rid, _ in active_jury if (ikey, rid) in votes]
                if sc:
                    mean_s = sum(sc) / len(sc)
                    j_means.append(mean_s)
                    if mean_s >= 80.0:
                        j80_n += 1
                    if mean_s >= 85.0:
                        j85_n += 1
        n = max(1, len(rows))
        summaries[ck] = {
            "n_notices": len(rows),
            "code_pass_pct": round(100.0 * cp_n / n, 2),
            "jury_mean_on_code_pass": round(sum(j_means) / len(j_means), 2) if j_means else None,
            "code_and_jury80_pct": round(100.0 * j80_n / n, 2),
            "code_and_jury85_pct": round(100.0 * j85_n / n, 2),
        }
    return {
        "excluded_vendors": sorted(excluded_vendors),
        "active_jury_readers": [rid for rid, _ in active_jury],
        "cost_summary": ledger.summary(),
        "by_candidate": summaries,
    }


def summarize_open_work_splits(
    cases: list[dict[str, Any]],
    results_raw: dict[str, dict[str, Any]],
    *,
    k_runs: int = 3,
) -> dict[str, Any]:
    """Compute overall, trained-5-sector (n=45), and hold-out farming (n=9) stats + paired CIs vs S0."""
    trained_cases = [c for c in cases if str(c["sector"]) != "farming"]
    farming_cases = [c for c in cases if str(c["sector"]) == "farming"]

    per_cfg_splits: dict[str, Any] = {}
    for cfg, summ in results_raw.items():
        c1 = summ.get("_case_pass1") or {}
        ck = summ.get("_case_passk") or {}
        def _sub(sub_cases):
            if not sub_cases:
                return {"n": 0, "pass_1": None, f"pass_{k_runs}": None}
            return {
                "n": len(sub_cases),
                "pass_1": round(100.0 * sum(float(c1.get(str(c["case_id"]), 0.0)) for c in sub_cases) / len(sub_cases), 2),
                f"pass_{k_runs}": round(100.0 * sum(float(ck.get(str(c["case_id"]), 0.0)) for c in sub_cases) / len(sub_cases), 2),
            }
        per_cfg_splits[cfg] = {
            "all_54": _sub(cases),
            "trained_5_sectors_45": _sub(trained_cases),
            "holdout_farming_9": _sub(farming_cases),
            "by_channel_pass_1": summ.get("by_channel_pass_1"),
            "layer_rates": summ.get("layer_rates"),
            "mean_tokens_reasoning": summ.get("mean_tokens_reasoning"),
        }

    paired: dict[str, Any] = {}
    for eff in ("default", "none"):
        bkey = f"A_S0|{eff}"
        if bkey not in results_raw:
            continue
        for cfg, summ in results_raw.items():
            if cfg == bkey or not cfg.endswith(f"|{eff}"):
                continue
            paired[f"{cfg} - {bkey}"] = {
                "all_54_pass1": oces._paired_ci_summary(cases, results_raw[bkey], summ, "_case_pass1"),
                f"all_54_pass{k_runs}": oces._paired_ci_summary(cases, results_raw[bkey], summ, "_case_passk"),
                "trained_45_pass1": oces._paired_ci_summary(trained_cases, results_raw[bkey], summ, "_case_pass1"),
                f"trained_45_pass{k_runs}": oces._paired_ci_summary(trained_cases, results_raw[bkey], summ, "_case_passk"),
                "farming_9_pass1": oces._paired_ci_summary(farming_cases, results_raw[bkey], summ, "_case_pass1"),
                f"farming_9_pass{k_runs}": oces._paired_ci_summary(farming_cases, results_raw[bkey], summ, "_case_passk"),
            }
    return {"per_config": per_cfg_splits, "paired_vs_s0": paired}


def run_selftest() -> int:
    cases, desks = load_v1_open_work_and_desks()
    notices = load_v1_open_localize()
    assert len(cases) == 54, len(cases)
    assert len(notices) == 45, len(notices)
    trained_n = sum(1 for c in cases if c["sector"] != "farming")
    farm_n = sum(1 for c in cases if c["sector"] == "farming")
    assert trained_n == 45 and farm_n == 9, (trained_n, farm_n)
    # Verify private block
    blocked = False
    try:
        _assert_open_only(STAGE2_DIR / "step3_work/work_private_180.json")
    except RuntimeError:
        blocked = True
    assert blocked, "Private file block failed!"
    # Verify DESKS_6 matches every open case's pack_id cleanly
    for c in cases:
        d = desks[str(c["pack_id"])]
        assert d["tools"], c["case_id"]
    print(f"[option_c_wave2_open_eval] SELFTEST PASS: work_open_54 (45 trained + 9 farming), localize_open_45, DESKS_6 OK, private block OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-model", default="thinkingmachines/Inkling-2-Mini")
    ap.add_argument("--adapter", action="append", default=[], help="label=record.json[:export_key]")
    ap.add_argument("--s1-prefix-json", default=str(occ.OPTION_C_DIR / "gepa_and_rft/s1_gepa_work_winner.json"))
    ap.add_argument("--include-base-s0", action="store_true")
    ap.add_argument("--include-s1-base", action="store_true")
    ap.add_argument("--with-s1-on-adapters", action="store_true")
    ap.add_argument("--eval-efforts", default="default,none")
    ap.add_argument("--work-k", type=int, default=3)
    ap.add_argument("--skip-answer", action="store_true")
    ap.add_argument("--skip-localize", action="store_true")
    ap.add_argument("--grade-localize-jury", action="store_true", help="Run excluded 7-maker Localize jury after vLLM scoring")
    ap.add_argument("--jury-only", action="store_true", help="Skip H100 vLLM pod and grade existing localize_open_45_replies.jsonl")
    ap.add_argument("--jury-max-usd", type=float, default=5.0)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--max-workers", type=int, default=24)
    ap.add_argument("--max-gpu-usd", type=float, default=5.0)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return run_selftest()
    if not a.out_dir:
        raise SystemExit("--out-dir is required")

    g = check_gates.inspect_gates()
    if not g["gates"]["G1_V1_GATE_B_AND_FREEZE"]["pass"]:
        raise SystemExit("BLOCKED (V26/V30): Wave II open-set rehearsal requires G1_V1_GATE_B_AND_FREEZE == PASS.")

    out_dir = pathlib.Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    vendor = "Thinking Machines" if "Inkling" in a.base_model else ("Google" if "gemma" in a.base_model.lower() else "Alibaba")
    excluded_vendors = {"DeepSeek", vendor}

    if a.jury_only:
        jres = grade_localize_with_excluded_jury(
            cands_jsonl=out_dir / "localize_open_45_replies.jsonl",
            jury_out_jsonl=out_dir / "localize_open_45_jury.jsonl",
            excluded_vendors=excluded_vendors,
            max_usd=a.jury_max_usd,
            max_workers=16,
        )
        (out_dir / "localize_jury_report.json").write_text(json.dumps(jres, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(jres, indent=2))
        return 0

    work_cases, desks = load_v1_open_work_and_desks()
    loc_notices = load_v1_open_localize()
    ans_items = occ.load_jsonl(ANSWER_OPEN_PATH) if not a.skip_answer else []
    efforts = [e.strip() for e in a.eval_efforts.split(",") if e.strip()]
    s1_prefix = None
    if a.s1_prefix_json and pathlib.Path(a.s1_prefix_json).is_file():
        s1_prefix = json.loads(pathlib.Path(a.s1_prefix_json).read_text(encoding="utf-8")).get("prefix")

    lora_specs: list[dict[str, Any]] = []
    for spec_str in a.adapter:
        label, rpath, exp_key = oces._parse_adapter_arg(spec_str)
        rec = json.loads(rpath.read_text(encoding="utf-8"))
        exps = rec.get("exports") or {}
        ek = exp_key if (exp_key and exp_key in exps) else sorted(exps.keys())[-1]
        exp = exps[ek]
        lora_specs.append({
            "name": label,
            "epoch_key": ek,
            "record_path": str(rpath),
            "tinker_path": exp["tinker_external_path"],
            "expected_shas": {k: v["sha256"] for k, v in exp["files"].items()},
        })

    run_configs: list[tuple[str, str, str | None, str]] = []
    if a.include_base_s0:
        for eff in efforts:
            run_configs.append(("A_S0", a.base_model, None, eff))
    if a.include_s1_base and s1_prefix:
        run_configs.append(("A_S1_gepa_work", a.base_model, s1_prefix, "default"))
    for spec in lora_specs:
        for eff in efforts:
            run_configs.append((spec["name"], spec["name"], None, eff))
            if a.with_s1_on_adapters and s1_prefix and eff == "default":
                run_configs.append((f"{spec['name']}+S1", spec["name"], s1_prefix, eff))

    if a.dry_run:
        print(json.dumps({
            "base_model": a.base_model,
            "configs": [(c[0], c[3]) for c in run_configs],
            "work_open_54": len(work_cases),
            "localize_open_45": len(loc_notices),
            "answer_open": len(ans_items),
        }, indent=2))
        return 0

    for spec in lora_specs:
        spec["signed_urls"] = s5._fresh_signed_urls(spec["tinker_path"])

    script = s5.build_multi_lora_pod_script(base_model=a.base_model, lora_specs=lora_specs)
    pod_id: str | None = None
    t0 = time.perf_counter()
    work_raw: dict[str, dict[str, Any]] = {}
    loc_summary: dict[str, Any] = {}
    ans_summary: dict[str, Any] = {}

    try:
        pod, gpu_used = runpod_gpu.create_pod_with_fallback(
            name="afrival-wave2-open-rehearsal",
            image="vllm/vllm-openai:nightly",
            cloud_type="SECURE",
            container_disk_gb=80,
            volume_gb=80,
            min_cuda_version="13.0",
            ports=["8000/http", "8001/http"],
            env={"HF_HOME": "/workspace/hf_cache", "HF_HUB_ENABLE_HF_TRANSFER": "1"},
            entrypoint=["/bin/bash", "-c"],
            cmd=[script],
        )
        pod_id = str(pod.get("id") or "")
        cost_hr = float(pod.get("cost") or 0.0)
        print(f"[Wave2 Open] Pod {pod_id} on {gpu_used} (${cost_hr}/hr)", flush=True)
        runpod_gpu.wait_for_pod_running(pod_id, timeout_s=360)
        base_url = runpod_gpu.wait_for_vllm_ready(pod_id, port=8000, timeout_s=1500)
        print(f"[Wave2 Open] vLLM ready at {base_url} after {time.perf_counter()-t0:.1f}s", flush=True)

        def _budget_ok(tag: str) -> None:
            est = ((time.perf_counter() - t0) / 3600.0) * cost_hr
            print(f"[Wave2 Budget @ {tag}] est_gpu=${est:.2f} / cap=${a.max_gpu_usd:.2f}", flush=True)
            if est > a.max_gpu_usd:
                raise RuntimeError(f"Budget cap exceeded (${est:.2f} > ${a.max_gpu_usd:.2f})")

        # 1. V1 Frozen work_open_54 (k=3)
        print(f"\n=== V1 Frozen work_open_54 ({len(work_cases)} cases × k={a.work_k}) ===", flush=True)
        for lbl, srv, pref, eff in run_configs:
            key = f"{lbl}|{eff}"
            summ = s5w.run_work_eval_config(
                base_url=base_url, served_model=srv, rung_label=lbl, vendor=vendor,
                cases=work_cases, desks_by_pack=desks, out_jsonl=out_dir / "work_open_54_episodes.jsonl",
                reasoning_effort=eff, system_prefix=pref, k_runs=a.work_k, temperature=1.0, max_workers=a.max_workers,
            )
            work_raw[key] = summ
            pk = summ.get(f"pass_{a.work_k}", 0.0)
            ch_m = summ.get("by_channel_pass_1") or {}
            print(
                f"  [V1 OPEN WORK {key:26s}] p^1={100*summ['pass_1']:5.1f}% p^{a.work_k}={100*pk:5.1f}% "
                f"| st={100*summ['layer_rates']['state_ok']:5.1f}% ch={100*summ['layer_rates']['channel_ok']:5.1f}% "
                f"| rtok={summ['mean_tokens_reasoning']:6.1f} | sms={100*(ch_m.get('sms',{}).get('rate',0)):4.1f}% ussd={100*(ch_m.get('ussd',{}).get('rate',0)):4.1f}%",
                flush=True,
            )
            _budget_ok(f"WORK_{key}")

        # 2. V1 Frozen localize_open_45 (base S0 + adapters at effort=none and default)
        if not a.skip_localize:
            print(f"\n=== V1 Frozen localize_open_45 ({len(loc_notices)} notices) ===", flush=True)
            loc_targets = []
            if a.include_base_s0:
                loc_targets.append(("A_S0", a.base_model, None, "none"))
                loc_targets.append(("A_S0", a.base_model, None, "default"))
            for spec in lora_specs:
                loc_targets.append((spec["name"], spec["name"], None, "none"))
                loc_targets.append((spec["name"], spec["name"], None, "default"))
            for lbl, srv, pref, eff in loc_targets:
                key = f"{lbl}|{eff}"
                ls = run_vllm_localize_config(
                    base_url=base_url, served_model=srv, rung_label=lbl, vendor=vendor,
                    notices=loc_notices, out_jsonl=out_dir / "localize_open_45_replies.jsonl",
                    reasoning_effort=eff, system_prefix=pref, max_workers=a.max_workers,
                )
                loc_summary[key] = ls
                print(f"  [V1 OPEN LOC  {key:26s}] code_pass={ls['code_pass_pct']:5.1f}% by_lang={ls['by_language']}", flush=True)
            _budget_ok("LOCALIZE")

        # 3. V1 Frozen open_set_runtime_v1.0.jsonl (880 Answer items at effort=none for clean unconfounded check)
        if not a.skip_answer and ans_items:
            print(f"\n=== V1 Frozen open_set Answer ({len(ans_items)} items, effort=none) ===", flush=True)
            ans_targets = []
            if a.include_base_s0:
                ans_targets.append(("A_S0", a.base_model, None, "none"))
            if a.include_s1_base and s1_prefix:
                ans_targets.append(("A_S1_gepa_work", a.base_model, s1_prefix, "none"))
            for spec in lora_specs:
                ans_targets.append((spec["name"], spec["name"], None, "none"))
            for lbl, srv, pref, eff in ans_targets:
                key = f"{lbl}|{eff}"
                asum = s5.score_items_on_vllm(
                    base_url=base_url, served_model=srv, rung_label=lbl, vendor=vendor,
                    items=ans_items, out_jsonl=out_dir / "answer_open_880_replies.jsonl",
                    system_prefix=pref, max_workers=a.max_workers, reasoning_effort=eff,
                )
                ans_summary[key] = asum
                print(
                    f"  [V1 OPEN ANS  {key:26s}] L1={100*asum['l1_rate']:5.1f}% L2={100*asum['l2_rate']:5.1f}% "
                    f"L1+L2={100*asum['l12_code_rate']:5.1f}% und={asum.get('understand_rate')} dnc={asum['did_not_complete']}",
                    flush=True,
                )
                _budget_ok(f"ANS_{key}")
    finally:
        if pod_id:
            print(f"[Wave2 Open] Terminating pod {pod_id}...", flush=True)
            try:
                runpod_gpu.terminate_pod(pod_id)
                print(f"[Wave2 Open] Pod {pod_id} terminated cleanly.", flush=True)
            except Exception as exc:
                print(f"WARNING: failed to terminate pod {pod_id}: {exc}", file=sys.stderr)

    work_splits = summarize_open_work_splits(work_cases, work_raw, k_runs=a.work_k)
    jury_res = None
    if a.grade_localize_jury and not a.skip_localize and (out_dir / "localize_open_45_replies.jsonl").is_file():
        jury_res = grade_localize_with_excluded_jury(
            cands_jsonl=out_dir / "localize_open_45_replies.jsonl",
            jury_out_jsonl=out_dir / "localize_open_45_jury.jsonl",
            excluded_vendors=excluded_vendors,
            max_usd=a.jury_max_usd,
            max_workers=16,
        )

    elapsed_s = time.perf_counter() - t0
    report = {
        "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "v1_c5_freeze_sha256": g["gates"]["G1_V1_GATE_B_AND_FREEZE"].get("step4_freeze_sha256"),
        "base_model": a.base_model,
        "gpu": gpu_used,
        "pod_cost_per_hr": cost_hr,
        "pod_elapsed_s": round(elapsed_s, 1),
        "est_pod_usd": round((elapsed_s / 3600.0) * cost_hr, 4),
        "adapters": [{k: v for k, v in s.items() if k != "signed_urls"} for s in lora_specs],
        "work_open_54_summary": work_splits,
        "work_open_54_raw": {k: s5w._strip_internal(v) for k, v in work_raw.items()},
        "localize_open_45_code": loc_summary,
        "localize_open_45_jury": jury_res,
        "answer_open_880": ans_summary,
    }
    rpath = out_dir / "wave2_open_rehearsal_report.json"
    rpath.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\n[Wave2 Open COMPLETE] {rpath} | est_gpu=${report['est_pod_usd']:.2f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
