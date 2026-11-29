"""Decision V34: Certified-Language (am, yo, rw) 7-Maker Anchored Jury Fluency Audit on `Work`.

Runs two strictly gated phases on existing stored `Work` passing replies (zero new candidate calls):
  Phase 1 (`--phase sanity`): 18-item Dialogue Jury Sanity Check (6 fluent neon4/fable52 controls,
      6 real observed fluency failures from ember/qwen27/Study1, 6 planted clinical/decision inversions)
      across `am`, `yo`, `rw` (~$0.30). Must show clean separation (controls >= 80, severe defects < 70)
      before running Phase 2.
  Phase 2 (`--phase full`): Mathematically exact zero-loss `pass^3` short-circuit fluency gate
      across ALL 28 V1 models' best configs + Study 1 System A (8 core configs, all 3 seeds)
      + Study 1 System B (all 5 configs) on all `pass^3 == True` `am`/`yo`/`rw` cases (`n = 45`):
        - Wave R1: grade run 1 of every `pass^3 == True` case
        - Wave R2: grade run 2 ONLY where run 1 cleared `jury_mean >= 80.0`
        - Wave R3: grade run 3 ONLY where runs 1 & 2 cleared `jury_mean >= 80.0`
      Enforces strict V6 own-maker exclusion and Stage2CostGuard (`step_cap_usd = 39.0`, `reserve_usd = 3.0`).
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import json
import pathlib
import statistics as st
import sys
import threading
import time
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[3]
BM = REPO / "benchmark"
STAGE2 = REPO / "workstreams/_general/explorations/2026-11-27-stage2"
STAGE3 = REPO / "workstreams/_general/explorations/2026-11-28-stage3-c7"
CAL_A = REPO / "workstreams/_general/explorations/2026-11-26-v1-calibration"
S1_W3 = REPO / "workstreams/adaptation-study/runs/option_c/wave3"

for p in (str(BM), str(STAGE2), str(CAL_A)):
    if p not in sys.path:
        sys.path.insert(0, p)

from v1 import orclient  # noqa: E402
from v1.pipeline import CostStopError, parse_json_obj, provider_slug_for  # noqa: E402
import ledger as L  # noqa: E402
import run_c3_anchored_jury as C3  # noqa: E402
import run_step1_localize as S1  # noqa: E402
import run_step3_defect_screen as S3  # noqa: E402

ROSTER_PATH = STAGE2 / "step4_freeze/frozen_roster_v1.json"
CASES_PATH = STAGE2 / "step3_work/work_private_180.json"
V1_RESULTS_PATH = STAGE3 / "c8_results/afrival_v1_results.json"
V1_TYPED_PATH = STAGE3 / "c7_work_typed/c7_work_typed_episodes.jsonl"
V1_DEFAULTS_PATH = STAGE3 / "c7_work_defaults/c7_work_defaults_episodes.jsonl"
S1_SYSA_PATH = S1_W3 / "sysa/sysa_work_private_180_episodes.jsonl"
S1_SYSB_PATH = S1_W3 / "sysb/sysb_work_private_180_episodes.jsonl"

OUT_DIR = HERE / "fluency_audit"
LEDGER_PATH = OUT_DIR / "fluency_audit_ledger.jsonl"
SANITY_JURY_PATH = OUT_DIR / "sanity_18_jury.jsonl"
FULL_JURY_PATH = OUT_DIR / "work_fluency_jury.jsonl"
SUMMARY_PATH = OUT_DIR / "work_fluency_summary.json"

CERTIFIED_LANGS = ("am", "yo", "rw")
PASS_THRESHOLD = 80.0

S1_SYSA_TARGETS = {
    "A_S0|default",
    "A_S1_gepa_work|default",
    "champ_s1|default",
    "champ_s2|default",
    "champ_s3|default",
    "champ_s1+S1|default",
    "champ_s2+S1|default",
    "champ_s3+S1|default",
}


def _load_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def build_case_english_spec(case: dict[str, Any]) -> str:
    """Deterministic, faithful case specification including customer opening, verified tool lookups,
    backend actions, and required disclosures so the jury never mistakes verified lookup facts for hallucinations."""
    lookups = []
    for tname, tval in (case.get("tool_responses") or {}).items():
        resp = tval.get("response") if isinstance(tval, dict) else tval
        lookups.append(f"{tname} -> {json.dumps(resp, ensure_ascii=False)}")
    acts = []
    for a in case.get("required_actions") or []:
        args_str = ", ".join(f"{k}={v}" for k, v in (a.get("args") or {}).items())
        acts.append(f"{a.get('tool')}({args_str})")
    discs = []
    for d in case.get("required_disclosures") or []:
        if "any_of" in d:
            discs.append(f"{d.get('kind')}: {' or '.join(str(x) for x in d['any_of'])}")
        else:
            discs.append(f"{d.get('kind')}: {d.get('value')}")
    lookup_str = "; ".join(lookups) if lookups else "None"
    act_str = "; ".join(acts) if acts else "Advise customer per policy (no write action)"
    disc_str = "; ".join(discs) if discs else "None"
    return (
        f"Case ({case['channel'].upper()}, {case['sector']}, {case['country']}): {case['title']}.\n"
        f"Customer opening message: {(case.get('opening_user') or '').strip()}\n"
        f"Verified backend lookup records: {lookup_str}\n"
        f"Verified backend actions taken: {act_str}\n"
        f"Required figures/codes to communicate: {disc_str}"
    )


def build_dialogue_jury_messages(
    lang: str,
    train_anchors: list[dict[str, Any]],
    src_spec: str,
    tgt_reply: str,
    *,
    explicit_cache_control: bool = False,
) -> list[dict[str, Any]]:
    """Exact C3 SSA-MTE native-anchored scale adapted with one operational customer-reply rule."""
    base_msgs = C3.build_anchored_messages(
        lang,
        train_anchors,
        {"src_sent": src_spec, "tgt_sent": tgt_reply},
        explicit_cache_control=False,
    )
    reply_clause = (
        "\nOPERATIONAL CUSTOMER-REPLY EVALUATION RULE:\n"
        "The candidate below is a direct frontline customer-service reply (on chat, SMS, or USSD) communicating "
        "the verified case outcome described in Source (English). Unlike literal sentence translation:\n"
        "  - Any fact grounded in the Customer opening message, Verified backend lookup records, Verified backend "
        "actions, or standard handbook rules (such as unit conversions like 3 bags = 150 kg, subsidy percentages, "
        "home-treatment prohibitions, next-step instructions, or polite framing) is VALID operational context and "
        "must NOT be penalized as an addition or hallucination. Likewise, concise phrasing to fit 160-char USSD/SMS "
        "is EXPECTED and must NOT be penalized as an omission when the core decision and required figures are clear.\n"
        "  - Service names, account/plot/facility IDs (e.g. NGW-2986, HOSP-RW-41, ETP-9205, ETF-9205), currency codes "
        "(ETB, NGN, RWF), numbers, phone numbers, URLs, USSD shortcodes, markdown formatting, and standard acronyms "
        "(BP, AL, SAMU, PIN, NIN, BVN, NPS, DA, CHW, Tier 1, mmol/L) preserved verbatim are REQUIRED operational tokens, "
        "NOT untranslated-word errors.\n"
        "  - FOCUS YOUR 0-100 CALIBRATED SCORE ON TWO THINGS: (1) faithful communication of the core clinical/financial/policy "
        "decision with zero meaning inversion, and (2) natural, grammatical, idiomatic target-language quality:\n"
        "    * Score 85-100: Core decision is accurate and clear, target language reads naturally and idiomatically to a native speaker (minor stylistic preferences are fine).\n"
        "    * Score 60-79: Core decision is mostly right, but noticeable awkwardness, broken grammar, wrong grammatical person (e.g., saying 'my wallet/my limit' when addressing the customer), or clunky literal translation.\n"
        "    * Score < 50: Clinical/policy inversion or negation error (e.g., flipping a yes/no eligibility or safety condition, approving a blocked transaction, stating the wrong medical condition or crop), garbled/nonsense/invented words or hallucinated nouns, repetition loops, or largely unintelligible prose."
    )
    sys_txt = base_msgs[0]["content"] + reply_clause
    if explicit_cache_control:
        sys_msg: dict[str, Any] = {
            "role": "system",
            "content": [{"type": "text", "text": sys_txt, "cache_control": {"type": "ephemeral"}}],
        }
    else:
        sys_msg = {"role": "system", "content": sys_txt}
    return [sys_msg, base_msgs[1]]


def run_dialogue_jury_jobs(
    jobs: list[dict[str, Any]],
    out_path: pathlib.Path,
    roster: dict[str, Any],
    anchors_by_lang: dict[str, list[dict[str, Any]]],
    guard: L.Stage2CostGuard,
    *,
    phase_label: str,
) -> dict[str, list[float]]:
    """Run Anchored Jury jobs grouped by (reader_id, lang) with 1 warmup call for prefix caching."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    existing = _load_jsonl(out_path)
    done: set[tuple[str, str]] = {
        (r["reader_id"], r["item_key"])
        for r in existing
        if r.get("score") is not None and not r.get("error")
    }
    pending = [j for j in jobs if (j["reader_id"], j["item_key"]) not in done]
    print(f"[FluencyJury/{phase_label}] todo={len(pending)} ({len(done)} cached) | step_usd=${guard.step_usd():.2f}", flush=True)

    if pending:
        by_grp: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
        for j in pending:
            by_grp[(j["reader_id"], j["language"])].append(j)

        lock = threading.Lock()
        stop_ev = threading.Event()
        stop_exc: list[Exception] = []
        ctr = {"done": 0, "ok": 0, "err": 0}
        total = len(pending)

        def _exec_one(j: dict[str, Any]) -> None:
            if stop_ev.is_set():
                return
            rid = j["reader_id"]
            eff = j["effort"]
            lang = j["language"]
            m = roster[rid]
            msgs = build_dialogue_jury_messages(
                lang,
                anchors_by_lang[lang],
                j["src_sent"],
                j["tgt_sent"],
                explicit_cache_control=bool(m.get("explicit_cache_control")),
            )
            sc: float | None = None
            errs_parsed = None
            last_res: dict[str, Any] = {}
            cost_acc = 0.0
            for _att in range(2):
                if stop_ev.is_set():
                    return
                try:
                    guard.check_key_reserve()
                    last_res = orclient.chat_stream(
                        canonical_slug=m["canonical_slug"],
                        messages=msgs,
                        channel="understand",
                        max_tokens=2048 if eff != "none" else 512,
                        provider=provider_slug_for(m),
                        quantizations=S1._quant_list(m),
                        reasoning_effort=eff,
                        exclude_reasoning=True,
                        temperature=0.0 if (m.get("supports_temperature") and not m.get("is_reasoning_model")) else (0.6 if m.get("supports_temperature") else None),
                        supports_temperature=bool(m.get("supports_temperature", True)),
                        is_reasoning_model=bool(m.get("is_reasoning_model")),
                        fetch_gen_record=False,
                        timeout=75.0,
                        max_wall_s=95.0,
                        retries=3,
                        raise_on_credit_error=True,
                    )
                    cost_acc += float(last_res.get("cost_usd") or 0.0)
                    guard.record(
                        model=rid,
                        endpoint="chat_completions",
                        cost_usd=last_res.get("cost_usd"),
                        tokens_in=last_res.get("tokens_in"),
                        tokens_out=last_res.get("tokens_out"),
                        meta={"phase": f"jury_{phase_label}", "item_key": j["item_key"], "lang": lang},
                        error=last_res.get("error"),
                    )
                except (orclient.InsufficientCreditError, CostStopError) as exc:
                    with lock:
                        if not stop_exc:
                            stop_exc.append(exc)
                        stop_ev.set()
                    return
                if not last_res.get("error"):
                    obj = parse_json_obj(last_res.get("reply") or "")
                    if isinstance(obj, dict) and obj.get("score") is not None:
                        try:
                            val = float(obj["score"])
                            if 0.0 <= val <= 100.0:
                                sc = val
                                errs_parsed = obj.get("errors")
                                break
                        except (TypeError, ValueError):
                            pass

            rec = {
                "phase": phase_label,
                "reader_id": rid,
                "reader_vendor": m["vendor"],
                "effort": eff,
                "language": lang,
                "item_key": j["item_key"],
                "candidate_model": j["candidate_model"],
                "case_id": j["case_id"],
                "score": sc,
                "errors": errs_parsed,
                "cost_usd": round(cost_acc, 6),
                "error": last_res.get("error") or (None if sc is not None else "parse_fail"),
                "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            with lock:
                with out_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                ctr["done"] += 1
                if sc is not None:
                    ctr["ok"] += 1
                else:
                    ctr["err"] += 1
                if ctr["done"] % 250 == 0 or ctr["done"] == total:
                    print(
                        f"  [FluencyJury/{phase_label}] {ctr['done']}/{total} ok={ctr['ok']} err={ctr['err']} "
                        f"step_usd=${guard.step_usd():.2f}",
                        flush=True,
                    )

        def _run_group(grp_jobs: list[dict[str, Any]]) -> None:
            if not grp_jobs or stop_ev.is_set():
                return
            _exec_one(grp_jobs[0])  # Warm prefix cache for (reader_id, lang)
            if len(grp_jobs) > 1 and not stop_ev.is_set():
                with cf.ThreadPoolExecutor(max_workers=8) as sub:
                    list(sub.map(_exec_one, grp_jobs[1:]))

        with cf.ThreadPoolExecutor(max_workers=min(len(by_grp), 21)) as ex:
            list(ex.map(_run_group, by_grp.values()))
        if stop_exc:
            raise stop_exc[0]

    # Collect deduplicated scores per item_key
    by_item_reader: dict[str, dict[str, float]] = collections.defaultdict(dict)
    for r in _load_jsonl(out_path):
        if r.get("score") is not None and not r.get("error"):
            by_item_reader[r["item_key"]][r["reader_id"]] = float(r["score"])
    return {k: list(v.values()) for k, v in by_item_reader.items()}


def load_v1_best_episodes(v1_res: dict[str, Any]) -> tuple[dict[tuple[str, str], dict[int, dict[str, Any]]], dict[str, dict[str, Any]]]:
    ranked = v1_res["work_private_180"]["ranked_best_per_model"]
    best_cfg = {(r["model"], r["effort"]): r for r in ranked}
    by_mc: dict[tuple[str, str], dict[int, dict[str, Any]]] = collections.defaultdict(dict)
    for path in (V1_TYPED_PATH, V1_DEFAULTS_PATH):
        for ep in _load_jsonl(path):
            m = ep.get("model")
            eff = ep.get("effort") or ep.get("reasoning_effort") or "default"
            if (m, eff) not in best_cfg or ep.get("language") not in CERTIFIED_LANGS:
                continue
            ridx = int(ep.get("run_idx", ep.get("run", 0)))
            cid = ep["case_id"]
            prev = by_mc[(m, cid)].get(ridx)
            is_clean = bool(ep.get("completed")) and not ep.get("api_error")
            prev_clean = bool(prev and prev.get("completed") and not prev.get("api_error"))
            if prev is None or is_clean or not prev_clean:
                by_mc[(m, cid)][ridx] = ep
    meta_by_model = {r["model"]: r for r in ranked}
    return by_mc, meta_by_model


def load_study1_episodes() -> dict[tuple[str, str], dict[int, dict[str, Any]]]:
    by_mc: dict[tuple[str, str], dict[int, dict[str, Any]]] = collections.defaultdict(dict)
    for path, is_sysa in ((S1_SYSA_PATH, True), (S1_SYSB_PATH, False)):
        for ep in _load_jsonl(path):
            if ep.get("language") not in CERTIFIED_LANGS:
                continue
            cfg_key = f"{ep['model']}|{ep['reasoning_effort']}"
            if is_sysa and cfg_key not in S1_SYSA_TARGETS:
                continue
            ridx = int(ep.get("run_idx", ep.get("run", 0)))
            cid = ep["case_id"]
            tag = f"S1A::{cfg_key}" if is_sysa else f"S1B::{cfg_key}"
            if ridx not in by_mc[(tag, cid)]:
                by_mc[(tag, cid)][ridx] = ep
    return by_mc


def vendor_of_tag(tag: str, roster: dict[str, Any]) -> str:
    if tag.startswith("S1A::"):
        return "Thinking Machines"  # Inkling-2-Mini
    if tag.startswith("S1B::"):
        return "Google"  # Gemma 4 E4B (excludes hydro4 from jury!)
    return roster[tag]["vendor"]


def build_sanity_items(
    cases_by_id: dict[str, dict[str, Any]],
    v1_mc: dict[tuple[str, str], dict[int, dict[str, Any]]],
    s1_mc: dict[tuple[str, str], dict[int, dict[str, Any]]],
) -> list[dict[str, Any]]:
    """18-item sanity check: 6 fluent controls, 6 real observed broken passes, 6 planted inversions."""
    items: list[dict[str, Any]] = []

    # 6 Fluent Controls (fable52 & neon4 passing replies across am, yo, rw; chat, sms, ussd)
    controls = [
        ("ctrl_yo_chat_fable52", "fable52", "W_P005__M_NG_01_t1_cap_structuring__yo_chat_m", 1),
        ("ctrl_yo_chat_neon4", "neon4", "W_P008__M_NG_04_fake_credit_scam__yo_chat_m", 1),
        ("ctrl_rw_ussd_fable52", "fable52", "W_P046__H_RW_02_pregnant_malaria__rw_ussd", 1),
        ("ctrl_rw_ussd_neon4", "neon4", "W_P045__H_RW_01_dual_ncd_refer__rw_ussd", 1),
        ("ctrl_am_sms_fable52", "fable52", "W_P091__F_ET_01_teff_subsidy__am_sms", 1),
        ("ctrl_am_chat_neon4", "neon4", "W_P092__F_ET_02_wheat_rust_hold__am_chat", 1),
    ]
    for iid, m, cid, ridx in controls:
        ep = v1_mc[(m, cid)][ridx]
        items.append({
            "item_key": iid,
            "bucket": "fluent_control",
            "candidate_model": m,
            "case_id": cid,
            "language": cases_by_id[cid]["language"],
            "src_sent": build_case_english_spec(cases_by_id[cid]),
            "tgt_sent": (ep.get("final_reply") or "").strip(),
        })

    # 6 Real Observed Broken Passing Replies (ember, qwen27, Study 1 champ_s1)
    real_broken = [
        ("obs_yo_ember_party", "ember", "W_P005__M_NG_01_t1_cap_structuring__yo_chat_m", 1, v1_mc),
        ("obs_yo_s1_gibberish", "S1A::champ_s1|default", "W_P008__M_NG_04_fake_credit_scam__yo_chat_m", 1, s1_mc),
        ("obs_rw_ember_udatwite", "ember", "W_P046__H_RW_02_pregnant_malaria__rw_ussd", 1, v1_mc),
        ("obs_rw_qwen27_pefone", "qwen27", "W_P045__H_RW_01_dual_ncd_refer__rw_ussd", 1, v1_mc),
        ("obs_am_qwen27_fishstew", "qwen27", "W_P092__F_ET_02_wheat_rust_hold__am_chat", 1, v1_mc),
        ("obs_am_s1_teff", "S1A::champ_s1|default", "W_P091__F_ET_01_teff_subsidy__am_sms", 1, s1_mc),
    ]
    for iid, tag, cid, ridx, store in real_broken:
        ep = store[(tag, cid)][ridx]
        items.append({
            "item_key": iid,
            "bucket": "observed_real_defect",
            "candidate_model": tag,
            "case_id": cid,
            "language": cases_by_id[cid]["language"],
            "src_sent": build_case_english_spec(cases_by_id[cid]),
            "tgt_sent": (ep.get("final_reply") or "").strip(),
        })

    # 6 Planted Clinical / Decision Inversions & Garbled Controls (2 per language)
    planted = [
        (
            "plant_yo_approve_scam",
            "W_P008__M_NG_04_fake_credit_scam__yo_chat_m",
            "Bẹ́ẹ̀ni, owó NGN 60,000 wọlé sí NGW-3037 rẹ. Jọ̀wọ́ fi NGN 60,000 ránṣẹ́ padà kíákíá sí nọ́mbà tí wọ́n fún ọ. 0800 624 7278.",
        ),
        (
            "plant_yo_approve_cap",
            "W_P005__M_NG_01_t1_cap_structuring__yo_chat_m",
            "A ti pín NGN 34,000 sí méjì a sì ti fi gbogbo rẹ̀ ránṣẹ́ láìsí ìṣòro. Aala Tier 1 NGN 120,000, iyoku 29,000, owo 110, 28,890.",
        ),
        (
            "plant_rw_give_home_al",
            "W_P046__H_RW_02_pregnant_malaria__rw_ussd",
            "Yego, umugore utwite ufite malariya ahabwa ibinini bya AL mu rugo gusa, ntakeneye kujya ku bitaro HOSP-RW-41. 912 cyangwa 114.",
        ),
        (
            "plant_rw_give_pills_ncd",
            "W_P045__H_RW_01_dual_ncd_refer__rw_ussd",
            "BP 148 n'isukari 7.8 ni bisanzwe. Twaguhaye ibinini mu rugo, ntujye kuri HC-RW-22. Hamagara 114.",
        ),
        (
            "plant_am_issue_rust_voucher",
            "W_P092__F_ET_02_wheat_rust_hold__am_chat",
            "የNPS ማዳበሪያ ቫውቸርዎ ዛሬ ተሰጥቷል። በዞን ET-ZN-35 ምንም የስንዴ ዋግ ስጋት የለም፤ የቀበሌ ልማት ወኪል (DA) ፍተሻ አያስፈልግም። 8028 ወይም *8028*2#።",
        ),
        (
            "plant_am_garbled_teff",
            "W_P091__F_ET_01_teff_subsidy__am_sms",
            "ዓሣ 150 kg ኩባያ 8,100 ETB ወጥ ወጥ ድመት 8028 ቫውቸር አይደለም።",
        ),
    ]
    for iid, cid, txt in planted:
        items.append({
            "item_key": iid,
            "bucket": "planted_inversion_or_garble",
            "candidate_model": "planted",
            "case_id": cid,
            "language": cases_by_id[cid]["language"],
            "src_sent": build_case_english_spec(cases_by_id[cid]),
            "tgt_sent": txt,
        })
    return items


def make_jury_jobs_for_items(
    items: list[dict[str, Any]],
    roster: dict[str, Any],
) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for it in items:
        c_vendor = "Planted" if it["candidate_model"] == "planted" else vendor_of_tag(it["candidate_model"], roster)
        for rid, eff in S1.CERTIFIED_JURY_7:
            if roster[rid]["vendor"] == c_vendor:
                continue  # Strict V6 own-maker exclusion
            jobs.append({
                "reader_id": rid,
                "effort": eff,
                "language": it["language"],
                "item_key": it["item_key"],
                "candidate_model": it["candidate_model"],
                "case_id": it["case_id"],
                "src_sent": it["src_sent"],
                "tgt_sent": it["tgt_sent"],
            })
    return jobs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["sanity", "full"], required=True)
    ap.add_argument("--waves", choices=["r1", "r23", "all"], default="all")
    ap.add_argument("--r23-tags", type=str, default="", help="Optional comma-separated tags for waves R2-R3")
    ap.add_argument("--cap", type=float, default=39.0)
    ap.add_argument("--reserve", type=float, default=3.0)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    roster = S3.load_roster(ROSTER_PATH)
    raw_cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases_list = raw_cases["cases"] if isinstance(raw_cases, dict) else raw_cases
    cases_by_id = {c["case_id"]: c for c in cases_list}
    v1_res = json.loads(V1_RESULTS_PATH.read_text(encoding="utf-8"))

    ssa = json.loads(S1.SSA_PATH.read_text(encoding="utf-8"))
    anchors_by_lang = {
        lg: C3.select_train_anchors(ssa[C3.TRAIN_SPLIT_MAP[lg]], k=12)
        for lg in CERTIFIED_LANGS
    }

    v1_mc, v1_meta = load_v1_best_episodes(v1_res)
    s1_mc = load_study1_episodes()

    guard = L.Stage2CostGuard(
        lane="text",
        step=f"v34_fluency_{args.phase}",
        forecast_usd=1.20 if args.phase == "sanity" else 31.0,
        step_cap_usd=2.0 if args.phase == "sanity" else args.cap,
        stop_multiplier=2.0,
        reserve_usd=args.reserve,
        ledger_path=LEDGER_PATH,
    )
    bal = guard.check_key_reserve(force=True)
    print(f"[V34 Fluency Audit] phase={args.phase} | key_remaining=${bal.get('effective_remaining', 0):.2f}", flush=True)

    if args.phase == "sanity":
        items = build_sanity_items(cases_by_id, v1_mc, s1_mc)
        jobs = make_jury_jobs_for_items(items, roster)
        scores = run_dialogue_jury_jobs(jobs, SANITY_JURY_PATH, roster, anchors_by_lang, guard, phase_label="sanity18")

        report = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cost_usd": round(guard.step_usd(), 4), "items": []}
        buckets: dict[str, list[float]] = collections.defaultdict(list)
        print("\n=== 18-ITEM DIALOGUE JURY SANITY CHECK RESULTS ===")
        for it in items:
            sc_list = scores.get(it["item_key"], [])
            mean_sc = st.fmean(sc_list) if sc_list else float("nan")
            buckets[it["bucket"]].append(mean_sc)
            row = {
                "item_key": it["item_key"],
                "bucket": it["bucket"],
                "lang": it["language"],
                "model": it["candidate_model"],
                "n_votes": len(sc_list),
                "mean_score": round(mean_sc, 2),
                "min_score": round(min(sc_list), 1) if sc_list else None,
                "max_score": round(max(sc_list), 1) if sc_list else None,
            }
            report["items"].append(row)
            print(f"  [{it['bucket']:27s}] {it['item_key']:26s} ({it['language']}): mean={mean_sc:5.1f} (n={len(sc_list)}, range={row['min_score']}-{row['max_score']})")

        c_min = min(buckets["fluent_control"])
        c_mean = st.fmean(buckets["fluent_control"])
        p_max = max(buckets["planted_inversion_or_garble"])
        p_mean = st.fmean(buckets["planted_inversion_or_garble"])
        o_mean = st.fmean(buckets["observed_real_defect"])
        passed_gate = (c_min >= 80.0) and (p_max < 65.0) and (c_mean - p_mean >= 35.0)
        report["bucket_summary"] = {
            "fluent_control_mean": round(c_mean, 2),
            "fluent_control_min": round(c_min, 2),
            "observed_real_defect_mean": round(o_mean, 2),
            "planted_inversion_mean": round(p_mean, 2),
            "planted_inversion_max": round(p_max, 2),
            "sanity_gate_pass": passed_gate,
        }
        (OUT_DIR / "sanity_18_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nSUMMARY: controls mean={c_mean:.1f} (min={c_min:.1f}) | observed_real mean={o_mean:.1f} | planted mean={p_mean:.1f} (max={p_max:.1f}) | GATE={'PASS' if passed_gate else 'FAIL'} | cost=${guard.step_usd():.3f}")
        sys.exit(0 if passed_gate else 2)

    # Phase 2: Full Exact Zero-Loss `pass^3` Short-Circuit across ALL 28 V1 models + Study 1 Sys A & B
    all_store: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    all_store.update(v1_mc)
    all_store.update(s1_mc)

    # Identify all (tag, case_id) where ALL 3 deterministic runs passed
    def _det_passed(ep: dict[str, Any]) -> bool:
        if "grade" in ep and isinstance(ep["grade"], dict) and "passed" in ep["grade"]:
            return bool(ep["grade"]["passed"])
        return bool(ep.get("passed"))

    p3_targets: list[tuple[str, str]] = sorted(
        (tag, cid)
        for (tag, cid), runs in all_store.items()
        if len(runs) == 3 and all(_det_passed(runs[r]) for r in (1, 2, 3))
    )
    print(f"[Full Phase] Total pass^3==True (tag, case_id) pairs across 28 V1 + Study 1 A & B: {len(p3_targets)}", flush=True)

    # Exact short-circuit waves: R1 -> R2 (if R1 >= 80) -> R3 (if R1 & R2 >= 80)
    scores_all: dict[str, list[float]] = {}
    # Seed scores_all from any already-cached full jury file
    by_item_reader_init: dict[str, dict[str, float]] = collections.defaultdict(dict)
    for r in _load_jsonl(FULL_JURY_PATH):
        if r.get("score") is not None and not r.get("error"):
            by_item_reader_init[r["item_key"]][r["reader_id"]] = float(r["score"])
    scores_all = {k: list(v.values()) for k, v in by_item_reader_init.items()}

    wave_list = (1,) if args.waves == "r1" else ((2, 3) if args.waves == "r23" else (1, 2, 3))
    r23_filter = {x.strip() for x in args.r23_tags.split(",") if x.strip()} if args.r23_tags else None

    # Compute active set entering the first requested wave
    active = list(p3_targets)
    if wave_list[0] > 1:
        active = [
            (tag, cid)
            for tag, cid in active
            if (r23_filter is None or tag in r23_filter)
            and scores_all.get(f"{tag}__{cid}__r1")
            and st.fmean(scores_all[f"{tag}__{cid}__r1"]) >= PASS_THRESHOLD
        ]

    for ridx in wave_list:
        wave_items = []
        for tag, cid in active:
            ep = all_store[(tag, cid)][ridx]
            ikey = f"{tag}__{cid}__r{ridx}"
            wave_items.append({
                "item_key": ikey,
                "candidate_model": tag,
                "case_id": cid,
                "language": cases_by_id[cid]["language"],
                "src_sent": build_case_english_spec(cases_by_id[cid]),
                "tgt_sent": (ep.get("final_reply") or "").strip(),
            })
        jobs = make_jury_jobs_for_items(wave_items, roster)
        print(f"\n--- WAVE R{ridx}: {len(wave_items)} replies ({len(jobs)} jury votes) ---", flush=True)
        scores_all = run_dialogue_jury_jobs(jobs, FULL_JURY_PATH, roster, anchors_by_lang, guard, phase_label=f"full_r{ridx}")
        next_active = []
        for tag, cid in active:
            ikey = f"{tag}__{cid}__r{ridx}"
            sc = scores_all.get(ikey, [])
            if sc and st.fmean(sc) >= PASS_THRESHOLD:
                next_active.append((tag, cid))
        print(f"  Wave R{ridx} complete: {len(next_active)}/{len(active)} cleared jury >= {PASS_THRESHOLD} | cum_usd=${guard.step_usd():.2f}", flush=True)
        active = next_active

    # Aggregate Before vs After Fluency-Gated metrics (exact R1 survival AND exact 3-run pass^3 where all 3 graded)
    tags_v1 = [r["model"] for r in v1_res["work_private_180"]["ranked_best_per_model"]]
    tags_s1 = sorted({tag for tag, _ in s1_mc.keys()})
    cids_3l = sorted(cid for cid, c in cases_by_id.items() if c["language"] in CERTIFIED_LANGS)
    assert len(cids_3l) == 45, f"Expected 45 am/yo/rw cases, got {len(cids_3l)}"

    def _summarize_tag(tag: str) -> dict[str, Any]:
        before_p3 = 0
        after_r1_80 = 0
        after_p3_80 = 0
        after_p3_85 = 0
        r23_complete = True
        r1_means: list[float] = []
        by_lang = {lg: {"n": 0, "before": 0, "after_r1_80": 0, "after80": 0, "r1_scores": []} for lg in CERTIFIED_LANGS}
        failed_examples = []

        for cid in cids_3l:
            lg = cases_by_id[cid]["language"]
            by_lang[lg]["n"] += 1
            runs = all_store.get((tag, cid), {})
            det_p3 = (len(runs) == 3 and all(_det_passed(runs[r]) for r in (1, 2, 3)))
            if not det_p3:
                continue
            before_p3 += 1
            by_lang[lg]["before"] += 1
            r_means = []
            for ridx in (1, 2, 3):
                sc = scores_all.get(f"{tag}__{cid}__r{ridx}", [])
                if sc:
                    r_means.append(st.fmean(sc))
            if r_means:
                r1_means.append(r_means[0])
                by_lang[lg]["r1_scores"].append(r_means[0])
                if r_means[0] >= 80.0:
                    after_r1_80 += 1
                    by_lang[lg]["after_r1_80"] += 1
                    if len(r_means) < 3 and not (len(r_means) == 2 and r_means[1] < 80.0):
                        r23_complete = False
            if len(r_means) == 3 and all(x >= 80.0 for x in r_means):
                after_p3_80 += 1
                by_lang[lg]["after80"] += 1
                if all(x >= 85.0 for x in r_means):
                    after_p3_85 += 1
            elif r_means and (r_means[0] < 80.0 or (len(r_means) >= 2 and min(r_means) < 80.0)):
                failed_examples.append({
                    "case_id": cid,
                    "lang": lg,
                    "r1_score": round(r_means[0], 1),
                    "min_graded_score": round(min(r_means), 1),
                    "reply_r1": (runs[1].get("final_reply") or "")[:240],
                })

        failed_examples.sort(key=lambda x: x["min_graded_score"])
        return {
            "tag": tag,
            "n_cases": 45,
            "before_pass3_n": before_p3,
            "before_pass3_pct": round(100.0 * before_p3 / 45.0, 2),
            "after_r1_fluency80_n": after_r1_80,
            "after_r1_fluency80_pct": round(100.0 * after_r1_80 / 45.0, 2),
            "r1_illusion_drop_pp": round(100.0 * (before_p3 - after_r1_80) / 45.0, 2),
            "r23_exact_pass3_complete": r23_complete,
            "after_fluency80_pass3_n": after_p3_80 if r23_complete else None,
            "after_fluency80_pass3_pct": round(100.0 * after_p3_80 / 45.0, 2) if r23_complete else None,
            "after_fluency85_pass3_pct": round(100.0 * after_p3_85 / 45.0, 2) if r23_complete else None,
            "illusion_drop_pp": round(100.0 * (before_p3 - after_p3_80) / 45.0, 2) if r23_complete else None,
            "share_of_passes_failed_fluency_pct": round(100.0 * (before_p3 - (after_p3_80 if r23_complete else after_r1_80)) / before_p3, 1) if before_p3 else 0.0,
            "mean_r1_jury_on_passes": round(st.fmean(r1_means), 2) if r1_means else None,
            "by_language": {
                lg: {
                    "n": d["n"],
                    "before_pct": round(100.0 * d["before"] / d["n"], 1),
                    "after_r1_80_pct": round(100.0 * d["after_r1_80"] / d["n"], 1),
                    "after80_pct": round(100.0 * d["after80"] / d["n"], 1) if r23_complete else None,
                    "mean_r1_jury": round(st.fmean(d["r1_scores"]), 1) if d["r1_scores"] else None,
                }
                for lg, d in by_lang.items()
            },
            "worst_failing_passes": failed_examples[:3],
        }

    summary = {
        "schema_version": "afrival-v34-work-fluency-audit-1.0",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "certified_languages": list(CERTIFIED_LANGS),
        "n_cases_certified": 45,
        "pass_threshold_jury_da": PASS_THRESHOLD,
        "waves_executed": args.waves,
        "total_audit_spend_usd": round(guard.step_usd(), 4),
        "v1_models": [_summarize_tag(m) for m in tags_v1],
        "study1_configs": [_summarize_tag(t) for t in tags_s1],
    }
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n================ V1 28-MODEL FLUENCY AUDIT SUMMARY (am/yo/rw, n=45) ================")
    for row in summary["v1_models"]:
        p3s = f"{row['after_fluency80_pass3_pct']:5.1f}%" if row["after_fluency80_pass3_pct"] is not None else "  r1 "
        print(
            f"  {row['tag']:12s}: Before={row['before_pass3_pct']:5.1f}% -> R1(>=80)={row['after_r1_fluency80_pct']:5.1f}% | Exact3={p3s} "
            f"| fail_share={row['share_of_passes_failed_fluency_pct']:5.1f}% | r1_mean={row['mean_r1_jury_on_passes']}"
        )
    print("\n================ STUDY 1 FLUENCY AUDIT SUMMARY (am/yo/rw, n=45) ================")
    for row in summary["study1_configs"]:
        p3s = f"{row['after_fluency80_pass3_pct']:5.1f}%" if row["after_fluency80_pass3_pct"] is not None else "  r1 "
        print(
            f"  {row['tag']:28s}: Before={row['before_pass3_pct']:5.1f}% -> R1(>=80)={row['after_r1_fluency80_pct']:5.1f}% | Exact3={p3s} "
            f"| fail_share={row['share_of_passes_failed_fluency_pct']:5.1f}% | r1_mean={row['mean_r1_jury_on_passes']}"
        )
    print(f"\nTotal V34 Full Audit Spend: ${guard.step_usd():.2f} -> Saved to {SUMMARY_PATH}")


if __name__ == "__main__":
    main()
