#!/usr/bin/env python3
"""Offline verification suite for the AfriVal 2026 Open Replication Kit.

Standard library only (Python 3.11+). Zero API keys, zero network calls, zero
writes to the repository working tree.

Checks:
  1. Cryptographic pre-run freeze integrity (FREEZE_MANIFEST_V1 / V1_1 + all 9
     published frozen artifacts verified byte-for-byte via SHA-256).
  2. Dataset manifest (`croissant.json`), contamination canary (`canary.txt`),
     and zero-leak verification across all 6 shared sector desks.
  3. Deterministic re-grading of all 8,376 completed open-split episodes
     (typed, default-effort, and spoken) via the unmodified frozen grader.
  4. Summary re-aggregation from raw open-split transcripts and jury logs,
     plus zero own-maker-grading checks across all 14,849 published jury votes.
  5. Headline statistics consistency in `data/facts_part2.json` and offline
     byte-for-byte working paper rebuild (HTML + Markdown) into a temp directory.

Usage:
  python3 verify.py            # Run full verification (~5 seconds)
  python3 verify.py --fast     # Skip working paper HTML/MD rebuild (~4 seconds)
  python3 verify.py --json     # Emit machine-readable JSON report
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from runtime import load_desks, load_work_protocol  # noqa: E402

FROZEN_PUBLIC_ARTIFACTS: dict[str, str] = {
    "step3_work_open": "open_tasks/work_open_54.json",
    "step3_localize_open": "open_tasks/localize_open_45.json",
    "v2_cert_spec": "hear_voice/v2_cert_spec.json",
    "v2_channel_freeze": "hear_voice/v2_channel_freeze.json",
    "v2_results": "hear_voice/v2_results.json",
    "work_protocol_py": "code/work_protocol.py",
    "voice_metrics_py": "hear_voice/voice_metrics.py",
    "list_of_measures_md": "data/LIST_OF_MEASURES_V1.md",
    "frozen_roster_v1_json": "data/frozen_roster_v1.json",
}


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s:
                rows.append(json.loads(s))
    return rows


def check_freeze_integrity() -> dict[str, Any]:
    errors: list[str] = []
    checked = 0

    for stem in ("FREEZE_MANIFEST_V1", "FREEZE_MANIFEST_V1_1", "FREEZE_ADDENDUM_V1_2"):
        m_path = ROOT / "data" / f"{stem}.json"
        s_path = ROOT / "data" / f"{stem}.sha256"
        expected = s_path.read_text(encoding="utf-8").strip().split()[0]
        actual = sha256_file(m_path)
        checked += 1
        if actual != expected:
            errors.append(f"{stem}.json SHA-256 mismatch: expected {expected}, got {actual}")

    manifest = json.loads((ROOT / "data/FREEZE_MANIFEST_V1.json").read_text(encoding="utf-8"))
    art_hashes = manifest.get("artifact_hashes", {})
    for key, rel in FROZEN_PUBLIC_ARTIFACTS.items():
        fp = ROOT / rel
        if not fp.is_file():
            errors.append(f"Missing frozen artifact: {rel}")
            continue
        expected = art_hashes.get(key, {}).get("sha256")
        actual = sha256_file(fp)
        checked += 1
        if actual != expected:
            errors.append(f"Frozen artifact {rel} ({key}) SHA-256 mismatch: expected {expected}, got {actual}")

    add_manifest = json.loads((ROOT / "data/FREEZE_ADDENDUM_V1_2.json").read_text(encoding="utf-8"))
    add_hashes = add_manifest.get("artifact_hashes", {})
    for key, rel in (
        ("roster_additions_json", "data/roster_additions.json"),
        ("comparators_v1_additions_json", "data/comparators_v1_additions.json"),
        ("reader_fe_v1_json", "data/reader_fe_v1.json"),
    ):
        fp = ROOT / rel
        if not fp.is_file():
            errors.append(f"Missing addendum artifact: {rel}")
            continue
        expected = add_hashes.get(key, {}).get("sha256")
        actual = sha256_file(fp)
        checked += 1
        if actual != expected:
            errors.append(f"Addendum artifact {rel} ({key}) SHA-256 mismatch: expected {expected}, got {actual}")

    return {
        "name": "Pre-run cryptographic freeze (3 manifests + 12 artifacts)",
        "ok": not errors,
        "detail": f"{checked - len(errors)}/{checked} SHA-256 hashes matched",
        "errors": errors,
    }


def check_croissant_canary_and_desks(wp: Any, desks: dict[str, dict[str, Any]]) -> dict[str, Any]:
    errors: list[str] = []
    cr = json.loads((ROOT / "croissant.json").read_text(encoding="utf-8"))
    dist = cr.get("distribution", [])
    for entry in dist:
        rel = entry["@id"]
        fp = ROOT / rel
        if not fp.is_file():
            errors.append(f"croissant.json missing file: {rel}")
            continue
        actual_sz = f"{fp.stat().st_size} B"
        actual_sha = sha256_file(fp)
        if actual_sz != entry.get("contentSize"):
            errors.append(f"croissant.json size mismatch for {rel}: expected {entry.get('contentSize')}, got {actual_sz}")
        if actual_sha != entry.get("sha256"):
            errors.append(f"croissant.json SHA-256 mismatch for {rel}")

    canary_lines = (ROOT / "canary.txt").read_text(encoding="utf-8").strip().splitlines()
    canary_id = canary_lines[0].strip() if canary_lines else ""
    prov = json.loads((ROOT / "data/grounding_provenance.json").read_text(encoding="utf-8"))
    if not canary_id or prov.get("canary_id") != canary_id:
        errors.append("canary.txt does not match data/grounding_provenance.json canary_id")

    for sector, desk in desks.items():
        chk = wp.verify_desk_tools_no_leaks(desk)
        if not chk["ok"]:
            errors.append(f"Desk {sector} failed no-leak check: {chk['issues']}")

    return {
        "name": "Croissant manifest, canary & 6 sector desks",
        "ok": not errors,
        "detail": f"{len(dist)} Croissant files verified, canary aligned, {len(desks)}/6 desks leak-free",
        "errors": errors,
    }


def check_open_episode_regrading(wp: Any) -> dict[str, Any]:
    errors: list[str] = []
    tasks = {
        t["case_id"]: t
        for t in json.loads((ROOT / "open_tasks/work_open_54.json").read_text(encoding="utf-8"))
    }
    specs = [
        ("open_work_typed_episodes.jsonl", False),
        ("open_work_default_episodes.jsonl", False),
        ("open_work_spoken_episodes.jsonl", True),
    ]
    total_checked = 0
    total_matched = 0
    for fn, override_channel in specs:
        rows = load_jsonl(ROOT / "open_tasks" / fn)
        for ep in rows:
            if not ep.get("completed"):
                continue
            case = tasks[ep["case_id"]]
            if override_channel and ep.get("channel") != case["channel"]:
                case = {**case, "channel": ep["channel"]}
            grade = wp.grade_work_episode(
                case,
                trace=ep["trace"],
                lookups_called=ep["lookups_called"],
                actions_called=ep["actions_called"],
                final_reply=ep["final_reply"],
                closed=ep["grade"]["closed_ok"],
            )
            total_checked += 1
            if grade["passed"] == ep["passed"] and grade["fail_reason"] == ep["fail_reason"]:
                total_matched += 1
            elif len(errors) < 10:
                errors.append(
                    f"{fn} {ep['model']} {ep['case_id']}: stored=({ep['passed']}, {ep['fail_reason']}) "
                    f"!= recomputed=({grade['passed']}, {grade['fail_reason']})"
                )

    return {
        "name": "Deterministic open-split episode re-grading",
        "ok": not errors and total_checked > 0,
        "detail": f"{total_matched:,}/{total_checked:,} completed episodes matched exactly (pass + fail_reason)",
        "errors": errors,
    }


def _recompute_work_pass_rates(
    rows: list[dict[str, Any]], key_fn: Any, n_cases: int, runs: int
) -> dict[Any, tuple[float, float]]:
    # Append-only logs may record an initial transient API failure followed by a completed retry
    # for the same (key, case_id, run_idx). Deduplicate per slot, preferring the completed attempt.
    dedup: dict[tuple[Any, str, int], dict[str, Any]] = {}
    for r in rows:
        slot = (key_fn(r), r["case_id"], int(r["run_idx"]))
        if slot not in dedup or r.get("completed"):
            dedup[slot] = r

    by_key_rows: dict[Any, list[dict[str, Any]]] = collections.defaultdict(list)
    for (k, _cid, _ridx), r in dedup.items():
        by_key_rows[k].append(r)

    out: dict[Any, tuple[float, float]] = {}
    for k, k_rows in by_key_rows.items():
        by_case: dict[str, list[bool]] = collections.defaultdict(list)
        comp = [r for r in k_rows if r.get("completed")]
        for r in k_rows:
            by_case[r["case_id"]].append(bool(r.get("completed") and r.get("passed")))
        p1 = round(100.0 * sum(1 for r in comp if r.get("passed")) / len(comp), 2) if comp else 0.0
        p3 = round(
            100.0 * sum(1 for vs in by_case.values() if len(vs) == runs and all(vs)) / n_cases,
            2,
        )
        out[k] = (p1, p3)
    return out


def check_summaries_and_non_own_maker() -> dict[str, Any]:
    errors: list[str] = []

    # 1. Open typed work summary (28 models)
    typed_eps = load_jsonl(ROOT / "open_tasks/open_work_typed_episodes.jsonl")
    typed_sum = json.loads((ROOT / "open_tasks/open_work_typed_summary.json").read_text(encoding="utf-8"))
    typed_calc = _recompute_work_pass_rates(
        typed_eps, lambda r: r["model"], typed_sum["n_cases"], typed_sum["runs"]
    )
    for m in typed_sum["models"]:
        got = typed_calc.get(m["model"])
        want = (round(m["pass1_pct"], 2), round(m["pass3_pct"], 2))
        if got != want:
            errors.append(f"open_work_typed {m['model']}: summary={want} != raw={got}")

    # 2. Open default-effort work summary (17 qualified full models)
    def_eps = load_jsonl(ROOT / "open_tasks/open_work_default_episodes.jsonl")
    def_sum = json.loads((ROOT / "open_tasks/open_work_default_summary.json").read_text(encoding="utf-8"))
    def_calc = _recompute_work_pass_rates(def_eps, lambda r: r["model"], 54, 3)
    for m in def_sum["full_rows"]:
        got = def_calc.get(m["model"])
        want = (round(m["pass1_pct"], 2), round(m["pass3_pct"], 2))
        if got != want:
            errors.append(f"open_work_default {m['model']}: summary={want} != raw={got}")

    # 3. Open spoken work summary (44 model x route entries)
    sp_eps = load_jsonl(ROOT / "open_tasks/open_work_spoken_episodes.jsonl")
    sp_sum = json.loads((ROOT / "open_tasks/open_work_spoken_summary.json").read_text(encoding="utf-8"))
    sp_calc = _recompute_work_pass_rates(
        sp_eps,
        lambda r: (r["model"], r.get("route", "")),
        sp_sum["n_cases"],
        sp_sum["runs"],
    )
    for m in sp_sum["routes"]:
        got = sp_calc.get((m["model"], m["route"]))
        want = (round(m["pass1_pct"], 2), round(m["pass3_pct"], 2))
        if got != want:
            errors.append(f"open_work_spoken {m['model']}:{m['route']}: summary={want} != raw={got}")

    # 4. Non-own-maker invariant across ALL published jury logs (open localize + fluency audit + sanity 18)
    roster = json.loads((ROOT / "data/frozen_roster_v1.json").read_text(encoding="utf-8"))
    raw_models = roster["models"]
    if isinstance(raw_models, dict):
        vendor_by_tag = {tag: rec["vendor"] for tag, rec in raw_models.items()}
    else:
        vendor_by_tag = {m["tag"]: m["vendor"] for m in raw_models}
    add_path = ROOT / "data/roster_additions.json"
    if add_path.is_file():
        adds = json.loads(add_path.read_text(encoding="utf-8")).get("models", {})
        for tag, rec in adds.items():
            vendor_by_tag[tag] = rec["vendor"]

    total_jury_rows = 0
    own_maker_violations = 0
    for rel in (
        "open_tasks/open_localize_jury.jsonl",
        "fluency_audit/work_fluency_jury.jsonl",
        "fluency_audit/sanity_18_jury.jsonl",
    ):
        for r in load_jsonl(ROOT / rel):
            total_jury_rows += 1
            cand = str(r.get("candidate_model") or "")
            cand_vendor = vendor_by_tag.get(cand)
            reader_vendor = r.get("reader_vendor")
            if cand_vendor and reader_vendor and cand_vendor.lower() == str(reader_vendor).lower():
                own_maker_violations += 1
                if len(errors) < 10:
                    errors.append(f"Own-maker vote in {rel}: candidate={cand} ({cand_vendor}) graded by {reader_vendor}")

    # 5. Headline counts consistency in facts_part2.json
    facts = json.loads((ROOT / "data/facts_part2.json").read_text(encoding="utf-8"))
    master = facts.get("master_models") or facts["master_28_models"]
    hc = facts["headline_counts"]
    n_models = len(master)
    if n_models != hc["n_models"] or n_models != 29:
        errors.append(f"Expected 29 models in facts_part2.json, got {n_models} (hc={hc['n_models']})")
    if sum(1 for m in master if m["weights"] == "open") != hc["n_open_weight"]:
        errors.append("Mismatch in open-weight model count in facts_part2.json")
    if sum(1 for m in master if m["work_pass3_pct"] >= 80.0) != hc["work_ge_80"]:
        errors.append("Mismatch in work_ge_80 headline count")
    if sum(1 for m in master if m["work_pass3_pct"] >= 90.0) != hc["work_ge_90"]:
        errors.append("Mismatch in work_ge_90 headline count")
    if sum(1 for m in master if m["weakest_link_cal_3pillar_pct"] >= 80.0) != hc["weakest_link_ge_80_cal"]:
        errors.append("Mismatch in weakest_link_ge_80_cal headline count")
    if sum(1 for m in master if m["weakest_link_cal_3pillar_pct"] < 50.0) != hc["weakest_link_lt_50_cal"]:
        errors.append("Mismatch in weakest_link_lt_50_cal headline count")

    n_summary_rows = len(typed_sum["models"]) + len(def_sum["full_rows"]) + len(sp_sum["routes"])
    return {
        "name": "Summary re-aggregation, non-own-maker & headline counts",
        "ok": not errors,
        "detail": (
            f"{n_summary_rows} open summary rows reconciled, {total_jury_rows:,} jury votes checked "
            f"({own_maker_violations} own-maker violations), {n_models}-model facts verified"
        ),
        "errors": errors,
    }


def check_paper_rebuild() -> dict[str, Any]:
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="afrival_verify_") as td:
        tmp = pathlib.Path(td)
        # Copy only code/ + data/facts_part2.json into temp dir so repo working tree stays spotless
        shutil.copytree(
            ROOT / "code",
            tmp / "code",
            ignore=shutil.ignore_patterns("out", "__pycache__"),
        )
        (tmp / "data").mkdir()
        shutil.copy2(ROOT / "data/facts_part2.json", tmp / "data/facts_part2.json")

        p = subprocess.run(
            [sys.executable, "code/build_working_paper.py", "--no-pdf"],
            cwd=tmp,
            capture_output=True,
            text=True,
        )
        if p.returncode != 0:
            errors.append(f"build_working_paper.py failed (rc={p.returncode}): {p.stderr.strip()[:300]}")
        else:
            out_dir = tmp / "code/out/working_paper"
            for ext in ("md", "html"):
                committed = (ROOT / f"paper/afrival-working-paper-2026.{ext}").read_bytes()
                rebuilt = (out_dir / f"afrival-working-paper-2026.{ext}").read_bytes()
                if committed != rebuilt:
                    errors.append(f"Rebuilt paper .{ext} differs from committed paper/afrival-working-paper-2026.{ext}")

    return {
        "name": "Offline working paper rebuild (HTML + Markdown parity)",
        "ok": not errors,
        "detail": (
            "0-byte diff against committed paper/afrival-working-paper-2026.{html,md}"
            if not errors
            else "working paper rebuild failed or differed"
        ),
        "errors": errors,
    }


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Verify AfriVal 2026 Open Replication Kit offline.")
    ap.add_argument("--fast", action="store_true", help="Skip offline working paper HTML/MD rebuild.")
    ap.add_argument("--json", action="store_true", help="Emit JSON report.")
    args = ap.parse_args()

    t0 = time.perf_counter()
    wp = load_work_protocol()
    desks = load_desks()

    checks = [
        check_freeze_integrity(),
        check_croissant_canary_and_desks(wp, desks),
        check_open_episode_regrading(wp),
        check_summaries_and_non_own_maker(),
    ]
    if not args.fast:
        checks.append(check_paper_rebuild())

    elapsed = round(time.perf_counter() - t0, 2)
    all_ok = all(c["ok"] for c in checks)

    if args.json:
        print(json.dumps({"ok": all_ok, "elapsed_s": elapsed, "checks": checks}, indent=2))
    else:
        print("AfriVal 2026 Open Replication Kit — Offline Verification")
        print("=" * 64)
        for c in checks:
            tag = "PASS" if c["ok"] else "FAIL"
            print(f"[{tag}] {c['name']}")
            print(f"       {c['detail']}")
            for err in c["errors"]:
                print(f"       ! {err}")
        print("-" * 64)
        verdict = "ALL CHECKS PASSED" if all_ok else "VERIFICATION FAILED"
        print(f"{verdict} ({sum(c['ok'] for c in checks)}/{len(checks)}) in {elapsed:.2f}s")

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
