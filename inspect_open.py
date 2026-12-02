#!/usr/bin/env python3
"""Inspect AfriVal 2026 models, open tasks, model transcripts, and fluency-audit failures.

Standard library only (Python 3.11+). Reads directly from the published JSON/JSONL files.

Examples:
  python3 inspect_open.py --list-models
  python3 inspect_open.py --list-cases --lang rw
  python3 inspect_open.py --case W_O001 --models neon4,ember
  python3 inspect_open.py --fluency-failures --model ember --limit 5
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import textwrap
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent


def _load_json(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _iter_jsonl(rel: str):
    with (ROOT / rel).open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s:
                yield json.loads(s)


def cmd_list_models() -> int:
    facts = _load_json("data/facts_part2.json")
    master = facts.get("master_models") or facts["master_28_models"]
    rows = sorted(
        master,
        key=lambda m: (-m["weakest_link_cal_3pillar_pct"], -m["work_pass3_pct"]),
    )
    print(f"{'Tag':14s} {'Model':22s} {'Wts':6s} {'Text%':6s} {'Loc%':6s} {'Call%':6s} {'Floor%':7s} {'USSD s':7s} {'$/1k':7s}")
    print("-" * 92)
    for m in rows:
        print(
            f"{m['model']:14s} {m['name'][:22]:22s} {m['weights'][:6]:6s} "
            f"{m['work_pass3_pct']:6.1f} {m['localize_cal_jury80_pct']:6.1f} "
            f"{m['spoken_pass3_pct']:6.1f} {m['weakest_link_cal_3pillar_pct']:7.1f} "
            f"{m['ussd_screen_p50_s']:7.1f} {m['work_cost_per_1k_usd']:7.2f}"
        )
    return 0


def cmd_list_cases(lang: str | None, sector: str | None, channel: str | None) -> int:
    tasks = _load_json("open_tasks/work_open_54.json")
    if lang:
        langs = {x.strip().lower() for x in lang.split(",") if x.strip()}
        tasks = [t for t in tasks if t["language"].lower() in langs]
    if sector:
        secs = {x.strip().lower() for x in sector.split(",") if x.strip()}
        tasks = [t for t in tasks if t["sector"].lower() in secs]
    if channel:
        chs = {x.strip().lower() for x in channel.split(",") if x.strip()}
        tasks = [t for t in tasks if t["channel"].lower() in chs]

    print(f"{'Case ID':44s} {'Sector':15s} {'Lang':4s} {'Ch':4s} {'Country'}")
    print("-" * 82)
    for t in tasks:
        print(f"{t['case_id'][:44]:44s} {t['sector']:15s} {t['language']:4s} {t['channel']:4s} {t['country']}")
    print(f"\nTotal: {len(tasks)} open task(s)")
    return 0


def cmd_inspect_case(case_query: str, models_csv: str | None, run_idx: int) -> int:
    tasks = _load_json("open_tasks/work_open_54.json")
    matches = [t for t in tasks if case_query.lower() in t["case_id"].lower()]
    if not matches:
        print(f"No open task matching {case_query!r}. Use --list-cases to browse.", file=sys.stderr)
        return 1
    case = matches[0]
    cid = case["case_id"]

    print(f"CASE: {cid}")
    print(f"Sector: {case['sector']} | Country: {case['country']} | Language: {case['language']} | Channel: {case['channel']} | Messy: {case['messy']}")
    print("=" * 80)
    print("Opening user message:")
    print(textwrap.indent(case["opening_user"], "  "))
    req_lkp = [x["tool"] for x in case.get("required_lookups") or []]
    req_act = [f"{x['tool']}({x.get('args', {})})" for x in case.get("required_actions") or []]
    forb = case.get("forbidden_actions") or []
    print(f"\nRequired lookups:  {req_lkp}")
    print(f"Required actions:  {req_act}")
    if forb:
        print(f"Forbidden actions: {forb}")

    want_models = (
        {m.strip().lower() for m in models_csv.split(",") if m.strip()}
        if models_csv
        else {"neon4", "ember"}
    )
    found = []
    for ep in _iter_jsonl("open_tasks/open_work_typed_episodes.jsonl"):
        if ep["case_id"] == cid and int(ep["run_idx"]) == run_idx and ep["model"].lower() in want_models:
            found.append(ep)

    if not found:
        print(f"\nNo open typed episodes found for models={sorted(want_models)} run={run_idx}.")
        return 0

    for ep in sorted(found, key=lambda x: x["model"]):
        status = "PASS" if ep["passed"] else f"FAIL ({ep['fail_reason']})"
        print("\n" + "-" * 80)
        print(f"MODEL: {ep['model']} (effort={ep['effort']}, run={ep['run_idx']})  ->  {status}  [{ep['latency_s']:.1f}s]")
        print(f"Lookups called: {[x['tool'] for x in ep.get('lookups_called') or []]}")
        print(f"Actions called: {[(x['tool'], x.get('args')) for x in ep.get('actions_called') or []]}")
        print("Final reply:")
        print(textwrap.indent(str(ep.get("final_reply") or "(empty)"), "  "))
    return 0


def cmd_fluency_failures(model: str | None, lang: str | None, limit: int) -> int:
    summary = _load_json("fluency_audit/work_fluency_summary.json")
    facts = _load_json("data/facts_part2.json")
    cal_by_tag: dict[str, dict[str, Any]] = {}
    for m in (facts.get("master_models") or facts.get("master_28_models") or []):
        fa = m.get("fluency_audit_3lang") or {}
        if isinstance(fa.get("calibrated"), dict):
            cal_by_tag[m["model"]] = fa["calibrated"]

    all_entries = list(summary.get("v1_models") or []) + list(summary.get("study1_configs") or [])

    if model:
        q = model.strip().lower()
        all_entries = [m for m in all_entries if q in m["tag"].lower()]

    if not all_entries:
        print(f"No fluency-audit entry matching {model!r}.", file=sys.stderr)
        return 1

    print("Fluency Audit Summary (45 certified-language tasks: am / yo / rw)")
    print("=" * 84)
    print(f"{'Model / Config':24s} {'Auto pass^3':12s} {'After r1>=80':14s} {'Calibrated pass^3':18s} {'Mean r1 jury'}")
    print("-" * 84)
    for m in all_entries[:15]:
        cal = m.get("calibrated") or cal_by_tag.get(m["tag"]) or {}
        cal_n = cal.get("cal_graded3_ge80_n")
        if isinstance(cal_n, int):
            cal_str = f"{cal_n}/45 ({100.0 * cal_n / 45:.1f}%)"
        elif isinstance(m.get("after_fluency80_pass3_n"), int):
            rn = m["after_fluency80_pass3_n"]
            cal_str = f"{rn}/45 ({100.0 * rn / 45:.1f}% raw)"
        else:
            cal_str = "r1-only"
        print(
            f"{m['tag'][:24]:24s} {m['before_pass3_n']:2d}/45 ({m['before_pass3_pct']:4.1f}%) "
            f"{m['after_r1_fluency80_n']:2d}/45 ({m['after_r1_fluency80_pct']:4.1f}%)   "
            f"{cal_str:18s} {m.get('mean_r1_jury_on_passes', 0.0):5.1f}"
        )

    # Show lowest-scoring reader votes with explicit error spans from work_fluency_jury.jsonl
    votes = []
    for r in _iter_jsonl("fluency_audit/work_fluency_jury.jsonl"):
        if r.get("score") is None or not r.get("errors"):
            continue
        if model and model.strip().lower() not in str(r.get("candidate_model", "")).lower():
            continue
        if lang and str(r.get("language", "")).lower() != lang.strip().lower():
            continue
        votes.append(r)

    votes.sort(key=lambda r: float(r["score"]))
    print(f"\nLowest-scoring audited passing replies ({min(limit, len(votes))} of {len(votes)} votes):")
    for v in votes[:limit]:
        print("-" * 84)
        print(
            f"Candidate: {v['candidate_model']} | Case: {v['case_id']} ({v['language']}) | "
            f"Reader: {v['reader_id']} ({v['reader_vendor']}) | Score: {v['score']}"
        )
        for err in (v.get("errors") or [])[:3]:
            print(textwrap.indent(f"- {err}", "  "))
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Browse AfriVal 2026 models, open tasks, transcripts, and fluency errors.")
    ap.add_argument("--list-models", action="store_true", help="Print all evaluated models ordered by weakest-link floor.")
    ap.add_argument("--list-cases", action="store_true", help="List the 54 open Work tasks.")
    ap.add_argument("--case", help="Inspect one open task and model transcripts (e.g. W_O001).")
    ap.add_argument("--models", help="Comma-separated model tags for --case (default: neon4,ember).")
    ap.add_argument("--run", type=int, default=1, help="Run index (1-3) for --case.")
    ap.add_argument("--fluency-failures", action="store_true", help="Inspect fluency-audit scores and reader error spans.")
    ap.add_argument("--model", help="Filter fluency failures by model tag (e.g. ember, qwen27, neon4).")
    ap.add_argument("--lang", help="Filter by ISO language code (e.g. sw, rw, yo, am, ha, ig, zu).")
    ap.add_argument("--sector", help="Filter cases by sector.")
    ap.add_argument("--channel", help="Filter cases by channel (chat, sms, ussd).")
    ap.add_argument("--limit", type=int, default=5, help="Max failure items to display.")
    args = ap.parse_args()

    if args.list_models:
        return cmd_list_models()
    if args.list_cases:
        return cmd_list_cases(args.lang, args.sector, args.channel)
    if args.case:
        return cmd_inspect_case(args.case, args.models, args.run)
    if args.fluency_failures:
        return cmd_fluency_failures(args.model, args.lang, args.limit)

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
