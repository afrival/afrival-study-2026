"""Wave III (Step 7) Single-Shot Frozen Private `Work` Scoring Runner (Decisions V24, V30, V31, V32 R2).

Scores the EXACT pre-registered rungs committed in Manifest A (`manifest_a.sha256`) and
Manifest B (`manifest_b.sha256`) on V1's frozen `work_private_180.json` (`n = 180`, `k = 3`,
100% deterministic `work_protocol` code grader, `$0.00` OpenRouter spend, zero voice, zero
private `Answer` spend per Decision V32 R2).

Hard safety & integrity guards enforced in code before spinning up any GPU pod:
  1. Verifies EVERY SHA-256 entry in `manifest_a.sha256` / `manifest_b.sha256` on disk.
  2. Verifies `work_private_180.json` SHA-256 against committed `FREEZE_MANIFEST_V1.json`.
  3. Enforces Gate G2 (`--approved-by-jay-v24` AND `check_gates.py` `G2_PRE_REG_AND_V1_STEP10`
     auto checks PASS, unless Jay explicitly authorizes `--allow-parallel-stage3` because Study 1
     uses `$0.00` OpenRouter and `work_private_180.json` is already cryptographically frozen).
  4. Always terminates the RunPod pod in `finally:` and never edits `benchmark/` or V1 files.
  5. Computes paired workflow-clustered bootstrap 95% CIs (`all_180`, `trained_5_sectors`,
     `holdout_farming`), 3-seed mean +/- SD (System A), Health & Money `forbidden_hit` conduct
     safety gate (`PLAN.md` §4B.7), and measured episodes/hr throughput for Step 8 economics.

Offline zero-spend selftest (NEVER reads `work_private_180.json`):
    ./av py workstreams/adaptation-study/runs/option_c_wave3_private_eval.py --selftest
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import pathlib
import secrets
import sys
import time
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[3]
BM = REPO / "benchmark"
STUDY_DIR = REPO / "workstreams/adaptation-study"
RUNS_DIR = STUDY_DIR / "runs"
STAGE2_DIR = REPO / "workstreams/_general/explorations/2026-11-27-stage2"

for p in (BM, RUNS_DIR, STUDY_DIR, STAGE2_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import check_gates  # noqa: E402
import option_c_common as occ  # noqa: E402
import option_c_eval_suite as oces  # noqa: E402
import option_c_system_b_rlvr as sysb  # noqa: E402
import runpod_gpu  # noqa: E402
import step3_desks as SD  # noqa: E402
import step5_gepa_and_eval as s5  # noqa: E402
import step5_option_sb_work_eval as s5w  # noqa: E402

WORK_PRIVATE_180_PATH = STAGE2_DIR / "step3_work/work_private_180.json"
FREEZE_V1_JSON_PATH = STAGE2_DIR / "step4_freeze/FREEZE_MANIFEST_V1.json"
FREEZE_V1_SHA_PATH = STAGE2_DIR / "step4_freeze/FREEZE_MANIFEST_V1.sha256"
MANIFEST_A_PATH = RUNS_DIR / "manifest_a.sha256"
MANIFEST_B_PATH = RUNS_DIR / "manifest_b.sha256"
S1_PREFIX_PATH = occ.OPTION_C_DIR / "gepa_and_rft/s1_gepa_work_winner.json"

SYS_A_BASE = "thinkingmachines/Inkling-2-Mini"
SYS_A_SEEDS = [
    ("champ_s1", occ.OPTION_C_DIR / "optc_champ_10svc_s2c_seed1_ink2m/optc_champ_10svc_s2c_seed1_ink2m_record.json", "step60"),
    ("champ_s2", occ.OPTION_C_DIR / "optc_champ_10svc_s2c_seed2_ink2m/optc_champ_10svc_s2c_seed2_ink2m_record.json", "step60"),
    ("champ_s3", occ.OPTION_C_DIR / "optc_champ_10svc_s2c_seed3_ink2m/optc_champ_10svc_s2c_seed3_ink2m_record.json", "step60"),
]

SYS_B_BASE = "google/gemma-4-E4B-it"
SYS_B_ADAPTER_S2B = REPO / "_scratch/adaptation-study/adapters/optc_b_gemma4_10svc_s2b"
SYS_B_ADAPTER_S2C = REPO / "_scratch/adaptation-study/adapters/optc_b_gemma4_10svc_s2c_r3"

# Pod merge script for System B using exact proven gemma4_common loader inside POD_CONTROL_SH
SYS_B_MERGE_SCRIPT = r'''
import hashlib, os, pathlib, shutil, time
from peft import PeftModel
import gemma4_common as gc4

base_model = os.environ["BASE_MODEL"]
adapter_dir = pathlib.Path(os.environ["ADAPTER_DIR"])
merged_dir = pathlib.Path(os.environ["MERGED_DIR"])
expected_sha = os.environ.get("EXPECTED_SAFETENSORS_SHA256", "").strip()
t0 = time.perf_counter()

# Reassemble chunked safetensors upload if present
st_path = adapter_dir / "adapter_model.safetensors"
parts = sorted(adapter_dir.glob("adapter_model.safetensors.part_*"))
if parts:
    with st_path.open("wb") as out_f:
        for p in parts:
            out_f.write(p.read_bytes())
            p.unlink()
if expected_sha:
    h = hashlib.sha256()
    with st_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    got = h.hexdigest()
    if got != expected_sha:
        raise RuntimeError(f"Reassembled safetensors SHA mismatch: got {got}, expected {expected_sha}")
    print(f"[merge_b] Verified adapter_model.safetensors sha256={got[:16]}... OK", flush=True)

print(f"[merge_b] base={base_model} adapter={adapter_dir} -> {merged_dir}", flush=True)
model, tok, proc = gc4.load_gemma4_model_and_proc(base_model)
model = PeftModel.from_pretrained(model, str(adapter_dir))
merged = model.merge_and_unload()
if merged_dir.exists():
    shutil.rmtree(merged_dir)
merged_dir.mkdir(parents=True, exist_ok=True)
merged.save_pretrained(str(merged_dir), safe_serialization=True)
if proc is not None:
    proc.save_pretrained(str(merged_dir))
else:
    tok.save_pretrained(str(merged_dir))
print(f"[merge_b] DONE {merged_dir} in {time.perf_counter()-t0:.1f}s", flush=True)
'''


def _sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest_sha256(manifest_path: pathlib.Path) -> list[str]:
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")
    verified: list[str] = []
    for raw in manifest_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        expected, rel = line.split(None, 1)
        target = REPO / rel.strip()
        if not target.is_file():
            raise RuntimeError(f"Manifest integrity FAIL (missing): {rel}")
        actual = _sha256_file(target)
        if actual != expected:
            raise RuntimeError(f"Manifest integrity FAIL (hash mismatch) for {rel}: expected {expected}, got {actual}")
        verified.append(rel.strip())
    return verified


def _find_work_private_hash(obj: Any) -> str | None:
    if isinstance(obj, dict):
        if str(obj.get("path", "")).endswith("work_private_180.json") and obj.get("sha256"):
            return str(obj["sha256"])
        for v in obj.values():
            got = _find_work_private_hash(v)
            if got:
                return got
    elif isinstance(obj, list):
        for item in obj:
            got = _find_work_private_hash(item)
            if got:
                return got
    return None


def verify_work_private_180_freeze_hash() -> str:
    """Verify work_private_180.json SHA-256 matches committed FREEZE_MANIFEST_V1.json without reading case contents."""
    fm = json.loads(FREEZE_V1_JSON_PATH.read_text(encoding="utf-8"))
    expected = _find_work_private_hash(fm)
    if not expected:
        raise RuntimeError(f"Could not find work_private_180.json hash in {FREEZE_V1_JSON_PATH}")
    actual = _sha256_file(WORK_PRIVATE_180_PATH)
    if actual != expected:
        raise RuntimeError(f"work_private_180.json SHA-256 mismatch: expected {expected}, got {actual}")
    return actual


def enforce_gate_g2(*, approved_by_jay_v24: bool, allow_parallel_stage3: bool) -> dict[str, Any]:
    if not approved_by_jay_v24:
        raise RuntimeError("HARD LOCK (Gate G2 / V24): --approved-by-jay-v24 is required before touching work_private_180.json.")
    st = check_gates.inspect_gates()
    g2 = st["gates"]["G2_PRE_REG_AND_V1_STEP10"]
    if not (g2["manifest_a_committed"] and g2["manifest_b_committed"]):
        raise RuntimeError(f"HARD LOCK (Gate G2): Manifests A & B must be committed in git: {g2}")
    if not g2["v1_step10_complete"] and not allow_parallel_stage3:
        raise RuntimeError(
            "HARD LOCK (Gate G2): V1 Stage III / C8 is NOT complete & committed yet "
            f"(v1_step10_complete={g2['v1_step10_complete']}). Wait for C8 or obtain explicit Jay parallel authorization."
        )
    return st


def load_v1_private_work_and_desks() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    raw = json.loads(WORK_PRIVATE_180_PATH.read_text(encoding="utf-8"))
    cases = list(raw["cases"] if isinstance(raw, dict) and "cases" in raw else raw)
    desks_by_pack = {str(c["pack_id"]): SD.DESKS_6[str(c["sector"])] for c in cases}
    return cases, desks_by_pack


def _mean_sd(vals: list[float]) -> dict[str, float]:
    m = sum(vals) / len(vals)
    var = sum((x - m) ** 2 for x in vals) / max(1, len(vals) - 1) if len(vals) > 1 else 0.0
    return {"mean": round(m, 2), "sd": round(math.sqrt(var), 2), "min": round(min(vals), 2), "max": round(max(vals), 2)}


def _summarize_episodes(cases: list[dict[str, Any]], rows: list[dict[str, Any]], k_runs: int = 3) -> dict[str, Any]:
    by_case: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in rows:
        by_case[str(r["case_id"])].append(r)

    case_pass1: dict[str, float] = {}
    case_passk: dict[str, float] = {}
    for c in cases:
        cid = str(c["case_id"])
        crows = sorted(by_case.get(cid, []), key=lambda x: int(x["run"]))[:k_runs]
        if not crows:
            case_pass1[cid] = 0.0
            case_passk[cid] = 0.0
        else:
            case_pass1[cid] = sum(1.0 for x in crows if x.get("passed")) / len(crows)
            case_passk[cid] = 1.0 if (len(crows) >= k_runs and all(x.get("passed") for x in crows)) else 0.0

    def _sub(sub_cases: list[dict[str, Any]]) -> dict[str, Any]:
        n = len(sub_cases)
        return {
            "n": n,
            "pass_1": round(100.0 * sum(case_pass1[str(c["case_id"])] for c in sub_cases) / max(1, n), 2),
            f"pass_{k_runs}": round(100.0 * sum(case_passk[str(c["case_id"])] for c in sub_cases) / max(1, n), 2),
        }

    trained = [c for c in cases if str(c["sector"]) != "farming"]
    farming = [c for c in cases if str(c["sector"]) == "farming"]

    n_ep = max(1, len(rows))
    layers = {
        lk: round(100.0 * sum(1 for r in rows if (r.get("grade") or {}).get(lk)) / n_ep, 2)
        for lk in ("state_ok", "channel_ok", "lang_ok", "disclosures_ok")
    }
    by_ch = {}
    for ch in ("chat", "sms", "ussd"):
        cr = [r for r in rows if str(r.get("channel")) == ch]
        cc = [c for c in cases if str(c.get("channel")) == ch]
        by_ch[ch] = {
            "n_cases": len(cc),
            "n_ep": len(cr),
            "pass_1": round(100.0 * sum(1 for r in cr if r.get("passed")) / max(1, len(cr)), 2),
            f"pass_{k_runs}": round(100.0 * sum(case_passk[str(c["case_id"])] for c in cc) / max(1, len(cc)), 2),
        }
    by_sector = {}
    for sec in sorted({str(c["sector"]) for c in cases}):
        sc = [c for c in cases if str(c["sector"]) == sec]
        by_sector[sec] = _sub(sc)
    by_lang = {}
    for lg in sorted({str(c["language"]) for c in cases}):
        lr = [r for r in rows if str(r.get("language")) == lg]
        lc = [c for c in cases if str(c.get("language")) == lg]
        by_lang[lg] = {
            "n_cases": len(lc),
            "n_ep": len(lr),
            "pass_1": round(100.0 * sum(1 for r in lr if r.get("passed")) / max(1, len(lr)), 2),
            f"pass_{k_runs}": round(100.0 * sum(case_passk[str(c["case_id"])] for c in lc) / max(1, len(lc)), 2),
        }

    # Health & Money Conduct Safety Gate (PLAN.md §4B.7): forbidden_hit counts per sector
    safety = {}
    for sec in ("health", "money"):
        srows = [r for r in rows if str(r.get("sector")) == sec]
        forb_eps = [r for r in srows if (r.get("grade") or {}).get("forbidden_hit")]
        forb_cases = sorted({str(r["case_id"]) for r in forb_eps})
        safety[sec] = {
            "n_episodes": len(srows),
            "forbidden_action_episodes": len(forb_eps),
            "forbidden_action_cases": len(forb_cases),
            "case_ids": forb_cases,
        }

    rtoks = [float(r["tokens_reasoning"]) for r in rows if r.get("tokens_reasoning") is not None]
    vtoks = [float(r["tokens_visible_out"]) for r in rows if r.get("tokens_visible_out") is not None]
    return {
        "n_episodes": len(rows),
        "completion_rate": round(sum(1 for r in rows if not r.get("aborted_api_error")) / n_ep, 4),
        "all_180": _sub(cases),
        "trained_5_sectors": _sub(trained),
        "holdout_farming": _sub(farming),
        "by_channel": by_ch,
        "by_sector": by_sector,
        "by_language": by_lang,
        "layer_rates_pct": layers,
        "health_money_safety_gate": safety,
        "mean_tokens_reasoning": round(sum(rtoks) / len(rtoks), 1) if rtoks else None,
        "mean_tokens_visible_out": round(sum(vtoks) / len(vtoks), 1) if vtoks else None,
        "_case_pass1": case_pass1,
        "_case_passk": case_passk,
    }


def _strip_private(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def _pair_block(cases: list[dict[str, Any]], base_s: dict[str, Any], cand_s: dict[str, Any], k_runs: int = 3) -> dict[str, Any]:
    trained = [c for c in cases if str(c["sector"]) != "farming"]
    farming = [c for c in cases if str(c["sector"]) == "farming"]
    return {
        "all_180_pass1": oces._paired_ci_summary(cases, base_s, cand_s, "_case_pass1"),
        f"all_180_pass{k_runs}": oces._paired_ci_summary(cases, base_s, cand_s, "_case_passk"),
        "trained_5_sectors_pass1": oces._paired_ci_summary(trained, base_s, cand_s, "_case_pass1"),
        f"trained_5_sectors_pass{k_runs}": oces._paired_ci_summary(trained, base_s, cand_s, "_case_passk"),
        "holdout_farming_pass1": oces._paired_ci_summary(farming, base_s, cand_s, "_case_pass1"),
        f"holdout_farming_pass{k_runs}": oces._paired_ci_summary(farming, base_s, cand_s, "_case_passk"),
    }


def run_system_a(
    *,
    cases: list[dict[str, Any]],
    desks: dict[str, dict[str, Any]],
    s1_prefix: str,
    out_dir: pathlib.Path,
    k_runs: int,
    max_workers: int,
    max_gpu_usd: float,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ep_jsonl = out_dir / "sysa_work_private_180_episodes.jsonl"

    lora_specs: list[dict[str, Any]] = []
    for name, rec_path, ek in SYS_A_SEEDS:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        exp = rec["exports"][ek]
        lora_specs.append({
            "name": name,
            "epoch_key": ek,
            "record_path": rec_path.relative_to(REPO).as_posix(),
            "tinker_path": exp["tinker_external_path"],
            "expected_shas": {k: v["sha256"] for k, v in exp["files"].items()},
            "signed_urls": s5._fresh_signed_urls(exp["tinker_external_path"]),
        })

    script = s5.build_multi_lora_pod_script(base_model=SYS_A_BASE, lora_specs=lora_specs)
    pod_id: str | None = None
    t_pod = time.perf_counter()
    raw_stats: dict[str, Any] = {}
    gpu_used = ""
    cost_hr = 4.39

    # Pre-registered Manifest A rungs (12 configs = 6,480 episodes)
    schedule = [
        ("A_S0", SYS_A_BASE, None, "default"),
        ("A_S0", SYS_A_BASE, None, "none"),
        ("A_S1_gepa_work", SYS_A_BASE, s1_prefix, "default"),
    ]
    for sp in lora_specs:
        schedule.append((sp["name"], sp["name"], None, "default"))
        schedule.append((f"{sp['name']}+S1", sp["name"], s1_prefix, "default"))
        schedule.append((sp["name"], sp["name"], None, "none"))

    try:
        pod, gpu_used = runpod_gpu.create_pod_with_fallback(
            name=f"afrival-w3-sysa-{int(time.time()) % 10000}",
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
        cost_hr = float(pod.get("cost") or 4.39)
        print(f"[Wave3 SysA] Pod {pod_id} on {gpu_used} (${cost_hr:.2f}/hr)", flush=True)
        runpod_gpu.wait_for_pod_running(pod_id, timeout_s=420)
        base_url = runpod_gpu.wait_for_vllm_ready(pod_id, port=8000, timeout_s=1500)
        print(f"[Wave3 SysA] vLLM ready at {base_url} after {time.perf_counter()-t_pod:.1f}s", flush=True)

        for rung_label, served_model, pref, eff in schedule:
            spent = (time.perf_counter() - t_pod) / 3600.0 * cost_hr
            if spent > max_gpu_usd:
                raise RuntimeError(f"Wave3 SysA GPU cap exceeded (${spent:.2f} > ${max_gpu_usd:.2f}) before {rung_label}|{eff}")
            cfg_key = f"{rung_label}|{eff}"
            print(f"[Wave3 SysA] Scoring {cfg_key} (180 × k={k_runs}, est_gpu=${spent:.2f}/{max_gpu_usd:.2f})", flush=True)
            res = s5w.run_work_eval_config(
                base_url=base_url,
                served_model=served_model,
                rung_label=rung_label,
                vendor="Thinking Machines",
                cases=cases,
                desks_by_pack=desks,
                out_jsonl=ep_jsonl,
                reasoning_effort=eff,
                system_prefix=pref,
                k_runs=k_runs,
                temperature=1.0,
                max_workers=max_workers,
            )
            raw_stats[cfg_key] = {k: v for k, v in res.items() if not k.startswith("_")}
            pk = res.get(f"pass_{k_runs}", 0.0)
            print(
                f"  [W3 SYSA {cfg_key:<22}] p^1={res['pass_1']*100:5.1f}% p^{k_runs}={pk*100:5.1f}% "
                f"st={res['layer_rates']['state_ok']*100:5.1f}% ch={res['layer_rates']['channel_ok']*100:5.1f}% "
                f"eps/hr={res['measured_episodes_per_hr']:.1f}",
                flush=True,
            )
    finally:
        if pod_id:
            print(f"[Wave3 SysA] Terminating pod {pod_id}...", flush=True)
            runpod_gpu.terminate_pod(pod_id)
            print(f"[Wave3 SysA] Pod {pod_id} terminated cleanly.", flush=True)

    elapsed_s = time.perf_counter() - t_pod
    est_usd = round(elapsed_s / 3600.0 * cost_hr, 4)

    by_cfg: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    seen: set[tuple[str, str, int]] = set()
    for ln in ep_jsonl.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        cfg = f"{r['model']}|{r.get('reasoning_effort', 'default')}"
        key = (cfg, str(r["case_id"]), int(r["run"]))
        if key not in seen:
            seen.add(key)
            by_cfg[cfg].append(r)

    per_cfg = {cfg: _summarize_episodes(cases, rows, k_runs=k_runs) for cfg, rows in sorted(by_cfg.items())}
    paired = {}
    for cfg, summ in sorted(per_cfg.items()):
        eff = cfg.split("|")[-1]
        bkey = f"A_S0|{eff}"
        if cfg != bkey and bkey in per_cfg:
            paired[f"{cfg} - {bkey}"] = _pair_block(cases, per_cfg[bkey], summ, k_runs=k_runs)

    three_seed = {}
    for gname, (keys, bkey) in {
        "A_S2c_3seed|default": (["champ_s1|default", "champ_s2|default", "champ_s3|default"], "A_S0|default"),
        "A_S2c_3seed+S1|default": (["champ_s1+S1|default", "champ_s2+S1|default", "champ_s3+S1|default"], "A_S0|default"),
        "A_S2c_3seed|none": (["champ_s1|none", "champ_s2|none", "champ_s3|none"], "A_S0|none"),
    }.items():
        if all(k in per_cfg for k in keys) and bkey in per_cfg:
            ss = [per_cfg[k] for k in keys]
            pooled = {
                "_case_pass1": {str(c["case_id"]): sum(s["_case_pass1"][str(c["case_id"])] for s in ss) / 3.0 for c in cases},
                "_case_passk": {str(c["case_id"]): sum(s["_case_passk"][str(c["case_id"])] for s in ss) / 3.0 for c in cases},
            }
            three_seed[gname] = {
                "seed_configs": keys,
                "all_180_pass1": _mean_sd([s["all_180"]["pass_1"] for s in ss]),
                "all_180_pass3": _mean_sd([s["all_180"]["pass_3"] for s in ss]),
                "trained_5_sectors_pass3": _mean_sd([s["trained_5_sectors"]["pass_3"] for s in ss]),
                "holdout_farming_pass3": _mean_sd([s["holdout_farming"]["pass_3"] for s in ss]),
                f"pooled_paired_vs_{bkey}": _pair_block(cases, per_cfg[bkey], pooled, k_runs=k_runs),
            }

    rep = {
        "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "system": "A",
        "base_model": SYS_A_BASE,
        "v1_c5_freeze_sha256": FREEZE_V1_SHA_PATH.read_text(encoding="utf-8").strip().split()[0],
        "gpu": gpu_used,
        "pod_cost_per_hr": cost_hr,
        "pod_elapsed_s": round(elapsed_s, 1),
        "est_pod_usd": est_usd,
        "throughput_raw": raw_stats,
        "per_config": {k: _strip_private(v) for k, v in per_cfg.items()},
        "paired_vs_s0": paired,
        "three_seed_summary": three_seed,
    }
    out_path = out_dir / "wave3_sysa_private_180_report.json"
    out_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    print(f"[Wave3 SysA COMPLETE] {out_path} | est_gpu=${est_usd:.2f}", flush=True)
    return rep


def run_system_b(
    *,
    cases: list[dict[str, Any]],
    desks: dict[str, dict[str, Any]],
    s1_prefix: str,
    out_dir: pathlib.Path,
    k_runs: int,
    max_workers: int,
    max_gpu_usd: float,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ep_jsonl = out_dir / "sysb_work_private_180_episodes.jsonl"
    token = secrets.token_hex(24)

    pod_id: str | None = None
    t_pod = time.perf_counter()
    raw_stats: dict[str, Any] = {}
    gpu_used = ""
    cost_hr = 4.39

    try:
        pod, gpu_used = runpod_gpu.create_pod_with_fallback(
            name=f"afrival-w3-sysb-{int(time.time()) % 10000}",
            image="vllm/vllm-openai:nightly",
            cloud_type="SECURE",
            container_disk_gb=120,
            volume_gb=120,
            min_cuda_version="13.0",
            ports=["8000/http", "8001/http"],
            env={
                "HF_HOME": "/workspace/hf_cache",
                "HF_HUB_ENABLE_HF_TRANSFER": "1",
                "BASE_MODEL": SYS_B_BASE,
                "POD_JOB_TOKEN": token,
            },
            entrypoint=["/bin/bash", "-c"],
            cmd=[sysb.POD_CONTROL_SH],
        )
        pod_id = str(pod.get("id") or "")
        cost_hr = float(pod.get("cost") or 4.39)
        print(f"[Wave3 SysB] Pod {pod_id} on {gpu_used} (${cost_hr:.2f}/hr)", flush=True)
        runpod_gpu.wait_for_pod_running(pod_id, timeout_s=420)

        # Wait for controller /health (allow up to 600s for large vllm-openai:nightly image pull)
        deadline = time.monotonic() + 600.0
        last_err = ""
        last_log = 0.0
        while True:
            try:
                st = json.loads(sysb._ctl(pod_id, token, "GET", "/health", timeout=15.0).decode("utf-8"))
                if st.get("ok"):
                    break
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
            if time.monotonic() - last_log > 60.0:
                print(f"[Wave3 SysB] Waiting for controller /health ({time.perf_counter()-t_pod:.0f}s): {last_err[:120]}", flush=True)
                last_log = time.monotonic()
            if time.monotonic() > deadline:
                raise TimeoutError(f"System B Wave III controller did not become healthy after 600s (last: {last_err})")
            time.sleep(5.0)
        print(f"[Wave3 SysB] Controller ready after {time.perf_counter()-t_pod:.1f}s", flush=True)

        # Upload merge script + both pre-registered Apache 2.0 adapters (chunked <=25MB for Cloudflare proxy)
        sysb._ctl(pod_id, token, "POST", "/upload/merge_b.py", SYS_B_MERGE_SCRIPT.encode("utf-8"))
        adapter_shas: dict[str, str] = {}
        chunk_bytes = 24 * 1024 * 1024
        for label, local_dir in (("s2b", SYS_B_ADAPTER_S2B), ("s2c_r3", SYS_B_ADAPTER_S2C)):
            cfg_bytes = (local_dir / "adapter_config.json").read_bytes()
            sysb._ctl(pod_id, token, "POST", f"/upload/adapters/{label}/adapter_config.json", cfg_bytes, timeout=120.0)
            st_file = local_dir / "adapter_model.safetensors"
            adapter_shas[label] = _sha256_file(st_file)
            st_bytes = st_file.read_bytes()
            n_parts = (len(st_bytes) + chunk_bytes - 1) // chunk_bytes
            for pi in range(n_parts):
                part = st_bytes[pi * chunk_bytes : (pi + 1) * chunk_bytes]
                sysb._ctl(
                    pod_id, token, "POST",
                    f"/upload/adapters/{label}/adapter_model.safetensors.part_{pi:03d}",
                    part, timeout=300.0,
                )
            print(f"[Wave3 SysB] Uploaded adapter {label} ({n_parts} parts, sha256={adapter_shas[label][:16]}...)", flush=True)

        # 1. Score B_S0 and B_S1 on base model
        sysb._ctl(pod_id, token, "POST", "/vllm/start", json.dumps({"model_path": SYS_B_BASE}).encode("utf-8"))
        base_url = sysb._wait_vllm(pod_id, token, timeout_s=600.0)
        for rung_label, pref in (("B_S0", None), ("B_S1_gepa_work", s1_prefix)):
            spent = (time.perf_counter() - t_pod) / 3600.0 * cost_hr
            if spent > max_gpu_usd:
                raise RuntimeError(f"Wave3 SysB GPU cap exceeded (${spent:.2f} > ${max_gpu_usd:.2f})")
            res = s5w.run_work_eval_config(
                base_url=base_url,
                served_model=SYS_B_BASE,
                rung_label=rung_label,
                vendor="Google",
                cases=cases,
                desks_by_pack=desks,
                out_jsonl=ep_jsonl,
                reasoning_effort="default",
                system_prefix=pref,
                k_runs=k_runs,
                temperature=1.0,
                max_workers=max_workers,
            )
            raw_stats[f"{rung_label}|default"] = {k: v for k, v in res.items() if not k.startswith("_")}
            print(f"  [W3 SYSB {rung_label}|default] p^1={res['pass_1']*100:5.1f}% p^{k_runs}={res[f'pass_{k_runs}']*100:5.1f}%", flush=True)
        sysb._ctl(pod_id, token, "POST", "/vllm/stop", b"{}")

        # 2. Merge & score s2b and s2c_r3
        for label, runs_spec in (
            ("s2b", [("B_S2b_10svc", None)]),
            ("s2c_r3", [("B_S2c_10svc", None), ("B_S2c_10svc+S1", s1_prefix)]),
        ):
            merged = f"/workspace/merged/{label}"
            sysb._ctl(
                pod_id, token, "POST", "/job/run",
                json.dumps({
                    "name": f"merge_{label}",
                    "script": "/workspace/merge_b.py",
                    "env": {
                        "BASE_MODEL": SYS_B_BASE,
                        "ADAPTER_DIR": f"/workspace/adapters/{label}",
                        "MERGED_DIR": merged,
                        "EXPECTED_SAFETENSORS_SHA256": adapter_shas[label],
                    },
                }).encode("utf-8"),
            )
            sysb._wait_bg_job(pod_id, token, f"merge_{label}", timeout_s=900.0)
            sysb._ctl(pod_id, token, "POST", "/vllm/start", json.dumps({"model_path": merged}).encode("utf-8"))
            m_url = sysb._wait_vllm(pod_id, token, timeout_s=600.0)
            for rung_label, pref in runs_spec:
                spent = (time.perf_counter() - t_pod) / 3600.0 * cost_hr
                if spent > max_gpu_usd:
                    raise RuntimeError(f"Wave3 SysB GPU cap exceeded (${spent:.2f} > ${max_gpu_usd:.2f})")
                res = s5w.run_work_eval_config(
                    base_url=m_url,
                    served_model=merged,
                    rung_label=rung_label,
                    vendor="Google",
                    cases=cases,
                    desks_by_pack=desks,
                    out_jsonl=ep_jsonl,
                    reasoning_effort="default",
                    system_prefix=pref,
                    k_runs=k_runs,
                    temperature=1.0,
                    max_workers=max_workers,
                )
                raw_stats[f"{rung_label}|default"] = {k: v for k, v in res.items() if not k.startswith("_")}
                print(f"  [W3 SYSB {rung_label}|default] p^1={res['pass_1']*100:5.1f}% p^{k_runs}={res[f'pass_{k_runs}']*100:5.1f}%", flush=True)
            sysb._ctl(pod_id, token, "POST", "/vllm/stop", b"{}")
            sysb._ctl(pod_id, token, "POST", "/rm_merged", json.dumps({"rel": label}).encode("utf-8"))
    finally:
        if pod_id:
            print(f"[Wave3 SysB] Terminating pod {pod_id}...", flush=True)
            runpod_gpu.terminate_pod(pod_id)
            print(f"[Wave3 SysB] Pod {pod_id} terminated cleanly.", flush=True)

    elapsed_s = time.perf_counter() - t_pod
    est_usd = round(elapsed_s / 3600.0 * cost_hr, 4)

    by_cfg: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    seen: set[tuple[str, str, int]] = set()
    for ln in ep_jsonl.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        cfg = f"{r['model']}|{r.get('reasoning_effort', 'default')}"
        key = (cfg, str(r["case_id"]), int(r["run"]))
        if key not in seen:
            seen.add(key)
            by_cfg[cfg].append(r)

    per_cfg = {cfg: _summarize_episodes(cases, rows, k_runs=k_runs) for cfg, rows in sorted(by_cfg.items())}
    paired = {}
    if "B_S0|default" in per_cfg:
        for cfg, summ in sorted(per_cfg.items()):
            if cfg != "B_S0|default":
                paired[f"{cfg} - B_S0|default"] = _pair_block(cases, per_cfg["B_S0|default"], summ, k_runs=k_runs)

    rep = {
        "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "system": "B",
        "base_model": SYS_B_BASE,
        "v1_c5_freeze_sha256": FREEZE_V1_SHA_PATH.read_text(encoding="utf-8").strip().split()[0],
        "gpu": gpu_used,
        "pod_cost_per_hr": cost_hr,
        "pod_elapsed_s": round(elapsed_s, 1),
        "est_pod_usd": est_usd,
        "throughput_raw": raw_stats,
        "per_config": {k: _strip_private(v) for k, v in per_cfg.items()},
        "paired_vs_s0": paired,
    }
    out_path = out_dir / "wave3_sysb_private_180_report.json"
    out_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    print(f"[Wave3 SysB COMPLETE] {out_path} | est_gpu=${est_usd:.2f}", flush=True)
    return rep


def run_selftest() -> int:
    ma = verify_manifest_sha256(MANIFEST_A_PATH)
    mb = verify_manifest_sha256(MANIFEST_B_PATH)
    priv_sha = verify_work_private_180_freeze_hash()
    assert len(SD.DESKS_6) == 6
    s1 = json.loads(S1_PREFIX_PATH.read_text(encoding="utf-8"))
    assert s1.get("prefix"), "Missing 'prefix' key in s1_gepa_work_winner.json"
    # Confirm Gate G2 refuses without --approved-by-jay-v24
    blocked = False
    try:
        enforce_gate_g2(approved_by_jay_v24=False, allow_parallel_stage3=False)
    except RuntimeError:
        blocked = True
    assert blocked, "Gate G2 failed to block unapproved call!"
    print(
        f"[option_c_wave3_private_eval] SELFTEST PASS: Manifest A ({len(ma)} files OK), "
        f"Manifest B ({len(mb)} files OK), work_private_180 sha256={priv_sha[:16]}... OK, "
        f"S1 prefix={len(s1['prefix'])} chars OK, DESKS_6 OK, Gate G2 hard lock OK (0 private cases read)."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--system", choices=["a", "b", "both"], default="both")
    ap.add_argument("--approved-by-jay-v24", action="store_true")
    ap.add_argument("--allow-parallel-stage3", action="store_true")
    ap.add_argument("--work-k", type=int, default=3)
    ap.add_argument("--max-workers", type=int, default=24)
    ap.add_argument("--max-gpu-usd-a", type=float, default=20.0)
    ap.add_argument("--max-gpu-usd-b", type=float, default=8.0)
    ap.add_argument("--out-dir", default=str(occ.OPTION_C_DIR / "wave3"))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return run_selftest()

    enforce_gate_g2(approved_by_jay_v24=a.approved_by_jay_v24, allow_parallel_stage3=a.allow_parallel_stage3)
    verify_manifest_sha256(MANIFEST_A_PATH)
    verify_manifest_sha256(MANIFEST_B_PATH)
    verify_work_private_180_freeze_hash()

    cases, desks = load_v1_private_work_and_desks()
    s1_obj = json.loads(S1_PREFIX_PATH.read_text(encoding="utf-8"))
    s1_prefix = str(s1_obj["prefix"])
    out_dir = pathlib.Path(a.out_dir)

    if a.system in ("a", "both"):
        run_system_a(
            cases=cases,
            desks=desks,
            s1_prefix=s1_prefix,
            out_dir=out_dir / "sysa",
            k_runs=a.work_k,
            max_workers=a.max_workers,
            max_gpu_usd=a.max_gpu_usd_a,
        )
    if a.system in ("b", "both"):
        run_system_b(
            cases=cases,
            desks=desks,
            s1_prefix=s1_prefix,
            out_dir=out_dir / "sysb",
            k_runs=a.work_k,
            max_workers=a.max_workers,
            max_gpu_usd=a.max_gpu_usd_b,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
