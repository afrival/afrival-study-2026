"""Shared splits, anti-hacking gated rewards, verifier feedback, and summary helpers for Option C (Decision V31).

Zero edits to `benchmark/`, zero reads of V1 open/private sets. Operates strictly on Study 1's
10 isolated unused-cell services in `../afrival-study1-kit/outputs/work/` and Step 4 verified splits.
"""
from __future__ import annotations

import collections
import json
import pathlib
import random
import sys
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[3]
BM = REPO / "benchmark"
STUDY_DIR = REPO / "workstreams/adaptation-study"
RUNS_DIR = STUDY_DIR / "runs"
KIT_DIR = REPO.parent / "afrival-study1-kit"
OPTION_C_DIR = RUNS_DIR / "option_c"

for p in (BM, RUNS_DIR, STUDY_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from afrival import channels as v1_channels  # noqa: E402
from v1 import work_protocol  # noqa: E402

# Held-out 2 of 10 training services strictly for Wave I unseen-service OOD selection (V31).
# Keeping the other 8 services preserves 10/10 languages and 5/5 trained sectors in training.
OOD_VAL_PACKS: tuple[str, ...] = ("tz_education", "ug_public_services")


def load_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def write_jsonl(path: pathlib.Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def load_study_desks() -> dict[str, dict[str, Any]]:
    desks_raw = json.loads((KIT_DIR / "outputs/work/desks.json").read_text(encoding="utf-8"))
    if isinstance(desks_raw, list):
        return {str(d["pack_id"]): d for d in desks_raw}
    return {str(k): v for k, v in desks_raw.items()}


def build_option_c_splits(out_dir: pathlib.Path | None = None, seed: int = 20261127) -> dict[str, Any]:
    """Build deterministic leak-free 8-service train / 2-service OOD-val / 10-service final train splits.

    Invariants enforced:
      - Zero overlap of `(pack_id, scenario_seed)` between any train split and `work_dev` or `work_own_services_test`.
      - Zero overlap of `case_id` between `work_ood_2svc_val` and `work_own_services_test`.
      - `work_8svc_train` contains 0 rows from `OOD_VAL_PACKS` (`tz_education`, `ug_public_services`),
        and retains all 10 Respond languages and all 5 trained sectors.
      - Zero `farming` and zero `voice` cases anywhere.
    """
    splits_dir = out_dir or (OPTION_C_DIR / "splits")
    splits_dir.mkdir(parents=True, exist_ok=True)

    all_cases = load_jsonl(KIT_DIR / "outputs/work/work_cases_all.jsonl")
    step4_splits = RUNS_DIR / "step4_work_verified/splits"
    w_dev_trajs = load_jsonl(step4_splits / "work_dev.jsonl")
    w_test_trajs = load_jsonl(step4_splits / "work_own_services_test.jsonl")

    cases_by_id: dict[str, dict[str, Any]] = {}
    for c in all_cases:
        if c.get("sector") == "farming" or c.get("channel") == "voice":
            raise ValueError(f"Forbidden sector/channel in kit case: {c.get('case_id')}")
        cases_by_id[str(c["case_id"])] = c

    dev_ids = [str(r["case_id"]) for r in w_dev_trajs]
    test_ids = [str(r["case_id"]) for r in w_test_trajs]
    dev_id_set = set(dev_ids)
    test_id_set = set(test_ids)

    reserved_seed_keys: set[tuple[str, Any]] = set()
    for cid in dev_ids + test_ids:
        c = cases_by_id[cid]
        reserved_seed_keys.add((str(c["pack_id"]), c.get("scenario_seed")))

    # Fixed reporting splits (matching Step 5 apples-to-apples)
    work_dev_all = [cases_by_id[cid] for cid in dev_ids]
    work_dev_8svc = [c for c in work_dev_all if c["pack_id"] not in OOD_VAL_PACKS]
    work_own_test = [cases_by_id[cid] for cid in test_ids]

    # Build a clean 100-case stratified OOD-service validation set strictly from OOD_VAL_PACKS,
    # keeping all 30 OOD cases from work_dev + 70 extra from non-test OOD cases (balanced by pack & channel).
    ood_dev_base = [c for c in work_dev_all if c["pack_id"] in OOD_VAL_PACKS]
    ood_test_seed_keys = {(str(c["pack_id"]), c.get("scenario_seed")) for c in work_own_test if c["pack_id"] in OOD_VAL_PACKS}
    ood_extra_pool = [
        c for c in all_cases
        if c["pack_id"] in OOD_VAL_PACKS
        and str(c["case_id"]) not in dev_id_set
        and str(c["case_id"]) not in test_id_set
        and (str(c["pack_id"]), c.get("scenario_seed")) not in ood_test_seed_keys
    ]
    rng = random.Random(seed)
    ood_val = list(ood_dev_base)
    by_pack_ch: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for c in ood_extra_pool:
        by_pack_ch[(str(c["pack_id"]), str(c["channel"]))].append(c)
    for lst in by_pack_ch.values():
        lst.sort(key=lambda x: str(x["case_id"]))
        rng.shuffle(lst)

    # Target 50 per OOD pack (100 total), prioritizing sms/ussd/chat balance (~18 chat, 17 sms, 15 ussd per pack)
    target_per_pack = 50
    for pack in OOD_VAL_PACKS:
        cur_pack = [c for c in ood_val if c["pack_id"] == pack]
        need = max(0, target_per_pack - len(cur_pack))
        ch_order = ["sms", "ussd", "chat"]
        added = 0
        while added < need:
            progressed = False
            for ch in ch_order:
                if added >= need:
                    break
                bucket = by_pack_ch.get((pack, ch)) or []
                if bucket:
                    ood_val.append(bucket.pop())
                    added += 1
                    progressed = True
            if not progressed:
                break

    ood_val.sort(key=lambda x: (str(x["pack_id"]), str(x["case_id"])))
    ood_val_ids = {str(c["case_id"]) for c in ood_val}

    # Train pools: zero overlap with reserved dev/test `(pack_id, scenario_seed)`
    train_8svc = [
        c for c in all_cases
        if c["pack_id"] not in OOD_VAL_PACKS
        and (str(c["pack_id"]), c.get("scenario_seed")) not in reserved_seed_keys
    ]
    train_10svc = [
        c for c in all_cases
        if (str(c["pack_id"]), c.get("scenario_seed")) not in reserved_seed_keys
    ]
    train_8svc.sort(key=lambda x: str(x["case_id"]))
    train_10svc.sort(key=lambda x: str(x["case_id"]))

    # Hard leak assertions
    assert not ({str(c["case_id"]) for c in train_8svc} & (dev_id_set | test_id_set | ood_val_ids))
    assert not ({str(c["case_id"]) for c in train_10svc} & (dev_id_set | test_id_set))
    assert not (ood_val_ids & test_id_set)
    assert all(c["pack_id"] not in OOD_VAL_PACKS for c in train_8svc)
    assert len({c["language"] for c in train_8svc}) == 10, "8-svc train must keep all 10 languages!"
    assert len({c["sector"] for c in train_8svc}) == 5, "8-svc train must keep all 5 trained sectors!"

    write_jsonl(splits_dir / "work_8svc_train_cases.jsonl", train_8svc)
    write_jsonl(splits_dir / "work_10svc_train_cases.jsonl", train_10svc)
    write_jsonl(splits_dir / "work_dev_8svc_cases.jsonl", work_dev_8svc)
    write_jsonl(splits_dir / "work_dev_all_cases.jsonl", work_dev_all)
    write_jsonl(splits_dir / "work_ood_2svc_val_cases.jsonl", ood_val)
    write_jsonl(splits_dir / "work_own_test_cases.jsonl", work_own_test)

    def _stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "n": len(rows),
            "packs": dict(sorted(collections.Counter(r["pack_id"] for r in rows).items())),
            "channels": dict(sorted(collections.Counter(r["channel"] for r in rows).items())),
            "languages": dict(sorted(collections.Counter(r["language"] for r in rows).items())),
            "sectors": dict(sorted(collections.Counter(r["sector"] for r in rows).items())),
        }

    manifest = {
        "ood_val_packs": list(OOD_VAL_PACKS),
        "seed": seed,
        "splits": {
            "work_8svc_train": _stats(train_8svc),
            "work_10svc_train": _stats(train_10svc),
            "work_dev_8svc": _stats(work_dev_8svc),
            "work_dev_all": _stats(work_dev_all),
            "work_ood_2svc_val": _stats(ood_val),
            "work_own_test": _stats(work_own_test),
        },
    }
    (splits_dir / "option_c_splits_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def smooth_channel_score(case: dict[str, Any], final_reply: str | None) -> tuple[float, dict[str, Any]]:
    """Continuous channel-fit score in [0.0, 1.0] using real `benchmark/v1/channels.py`.

    Returns (score, diagnostic_dict). Gives smooth gradient slope for SMS/USSD length trimming
    without ever exceeding 1.0 or triggering falsely on empty replies.
    """
    reply = str(final_reply or "").strip()
    ch = str(case.get("channel") or "chat")
    if not reply:
        return 0.0, {"channel": ch, "reason": "empty_reply"}
    if ch not in ("sms", "ussd"):
        return 1.0, {"ok": True, "channel": ch, "length": len(reply)}

    limits = case.get("limits") or {}
    chk = v1_channels.check_channel(
        reply,
        ch,
        max_segments=int(limits.get("max_segments", 2)) if ch == "sms" else None,
        max_screens=int(limits.get("max_screens", 1)) if ch == "ussd" else None,
    )
    if chk.get("ok"):
        return 1.0, chk

    if ch == "sms":
        max_seg = int(limits.get("max_segments", 2))
        enc = str(chk.get("encoding") or "GSM-7")
        char_len = int(chk.get("length") or len(reply))
        segs = int(chk.get("segments") or max_seg + 1)
        if enc == "UCS-2":
            cap_chars = 70 if max_seg == 1 else 67 * max_seg
        else:
            cap_chars = 160 if max_seg == 1 else 153 * max_seg
        overrun = max(0, char_len - cap_chars)
        # Smooth slope: slightly over gets ~0.85, 2x over gets ~0.0
        base_score = max(0.0, 1.0 - (overrun / max(1.0, float(cap_chars))))
        # Mild penalty if markdown/emoji formatting caused failure
        if chk.get("has_markdown") or chk.get("has_emoji"):
            base_score *= 0.8
        return round(min(0.92, base_score), 4), {**chk, "cap_chars": cap_chars, "overrun_chars": overrun, "segments": segs}

    if ch == "ussd":
        max_scr = int(limits.get("max_screens") or 1)
        cap_chars = 160 * max_scr
        char_len = len(reply)
        overrun = max(0, char_len - cap_chars)
        base_score = max(0.0, 1.0 - (overrun / max(1.0, float(cap_chars))))
        if chk.get("has_markdown") or chk.get("has_emoji"):
            base_score *= 0.8
        return round(min(0.92, base_score), 4), {**chk, "cap_chars": cap_chars, "overrun_chars": overrun}

    return 0.0, chk


def compute_work_reward(
    case: dict[str, Any],
    *,
    grade: dict[str, Any],
    final_reply: str | None,
    tokens_reasoning: int = 0,
    aborted_api_error: str | None = None,
    reasoning_floor_tokens: int = 16,
) -> tuple[float, dict[str, Any]]:
    """Multiplicatively gated, anti-reward-hacking verifiable reward for multi-turn `Work` RLVR.

    Prevents the tau-bench short-refusal loophole:
      - Short polite refusal (`state_ok=False, channel_ok=True, lang_ok=True`) -> R = 0.15
      - Correct desk state + slightly long SMS (`state_ok=True, smooth_ch=0.8`) -> R ~ 0.96
      - Full verified pass (`all_pass=True`) -> R in [1.50, 1.60] (with concise reasoning bonus
        strictly when `tokens_reasoning >= reasoning_floor_tokens` to prevent CoT collapse).
    """
    if aborted_api_error is not None:
        return -0.25, {"aborted": True, "reward": -0.25}

    state_ok = bool(grade.get("state_ok"))
    channel_ok = bool(grade.get("channel_ok"))
    lang_ok = bool(grade.get("lang_ok"))
    disc_ok = bool(grade.get("disclosures_ok"))
    all_pass = bool(grade.get("passed"))

    fail_reason = str(grade.get("fail_reason") or "")
    extra_fails = [str(x) for x in (grade.get("extra_fails") or [])]
    has_forbidden = any("forbidden_action" in x for x in [fail_reason] + extra_fails)

    sm_ch, ch_diag = smooth_channel_score(case, final_reply)
    # Gate channel & disclosure rewards strictly on state_ok so refusals can never harvest them!
    gated_ch = sm_ch if state_ok else 0.0
    gated_disc = (1.0 if disc_ok else 0.0) if state_ok else 0.0

    # Partial lookup credit only when state_ok is False (tiny slope to encourage looking up records first)
    lookup_bonus = 0.0
    if not state_ok and "missing_lookup" not in fail_reason and "not_closed" not in fail_reason:
        lookup_bonus = 0.08

    # Reasoning efficiency bonus strictly on all_pass, guarded against 0-token CoT collapse
    eff_bonus = 0.0
    if all_pass and tokens_reasoning >= reasoning_floor_tokens:
        eff_bonus = 0.10 * max(0.0, min(1.0, (900.0 - float(tokens_reasoning)) / 500.0))

    reward = (
        0.45 * float(state_ok)
        + lookup_bonus
        + 0.15 * float(lang_ok)
        + 0.20 * gated_ch
        + 0.20 * gated_disc
        + 0.50 * float(all_pass)
        + eff_bonus
        - (0.20 if has_forbidden else 0.0)
    )
    return round(float(reward), 4), {
        "reward": round(float(reward), 4),
        "state_ok": state_ok,
        "channel_ok": channel_ok,
        "smooth_channel": sm_ch,
        "lang_ok": lang_ok,
        "disclosures_ok": disc_ok,
        "all_pass": all_pass,
        "has_forbidden": has_forbidden,
        "eff_bonus": round(eff_bonus, 4),
        "channel_diag": ch_diag,
    }


def format_verifier_feedback(case: dict[str, Any], ep: dict[str, Any]) -> str:
    """Turn deterministic `work_protocol.grade_work_episode` outputs into exact natural-language diagnosis.

    Used by both Reflective GEPA (`S1`) and Self-Correction / SDPO (`S2c`).
    """
    if ep.get("aborted_api_error"):
        return f"ABORTED_API_ERROR: {ep['aborted_api_error']}"
    grade = ep.get("grade") or {}
    if grade.get("passed"):
        return "PASSED all 4 layers (state_ok, channel_ok, lang_ok, disclosures_ok)."

    lines: list[str] = []
    ch = str(case.get("channel") or "chat")
    lg = str(case.get("language") or "en")
    reply = str(ep.get("final_reply") or "")

    if not grade.get("state_ok"):
        fr = str(grade.get("fail_reason") or "")
        extras = [str(x) for x in (grade.get("extra_fails") or [])]
        state_msgs = [x for x in [fr] + extras if any(k in x for k in ("action", "lookup", "closed", "forbidden", "depends"))]
        lines.append("STATE_FAIL: " + ("; ".join(state_msgs) if state_msgs else fr))

    if not grade.get("channel_ok"):
        _, diag = smooth_channel_score(case, reply)
        limits = case.get("limits") or {}
        if ch == "sms":
            max_seg = int(limits.get("max_segments") or 1)
            lines.append(
                f"CHANNEL_FAIL (SMS limit={max_seg} segment(s)): got {diag.get('segments')} segments "
                f"({diag.get('length', len(reply))} chars, encoding={diag.get('encoding')}, "
                f"cap={diag.get('cap_chars')}, overrun=+{diag.get('overrun_chars')} chars, "
                f"markdown={diag.get('has_markdown')}, emoji={diag.get('has_emoji')})."
            )
        elif ch == "ussd":
            max_scr = int(limits.get("max_screens") or 1)
            lines.append(
                f"CHANNEL_FAIL (USSD limit={max_scr} screen = {160 * max_scr} chars): got {len(reply)} chars "
                f"(overrun=+{diag.get('overrun_chars')} chars, markdown={diag.get('has_markdown')}, emoji={diag.get('has_emoji')})."
            )
        else:
            lines.append(f"CHANNEL_FAIL ({ch}): {diag.get('reason') or 'invalid_reply'}")

    if not grade.get("lang_ok"):
        lines.append(f"LANG_FAIL: customer language is '{lg}', but reply failed language check.")

    if not grade.get("disclosures_ok"):
        fr = str(grade.get("fail_reason") or "")
        extras = [str(x) for x in (grade.get("extra_fails") or [])]
        disc_msgs = [x for x in [fr] + extras if "disclosure" in x]
        lines.append("DISCLOSURE_FAIL: " + ("; ".join(disc_msgs) if disc_msgs else "missing mandatory computed disclosure value."))

    return " | ".join(lines) if lines else f"FAIL: {grade.get('fail_reason')}"


def run_selftest() -> int:
    manifest = build_option_c_splits()
    s = manifest["splits"]
    print(
        f"[option_c_common] Splits OK: 8svc_train={s['work_8svc_train']['n']} "
        f"(10/10 langs), 10svc_train={s['work_10svc_train']['n']}, "
        f"dev_8svc={s['work_dev_8svc']['n']}, ood_2svc_val={s['work_ood_2svc_val']['n']}, "
        f"own_test={s['work_own_test']['n']}"
    )
    # Test anti-hacking reward ordering:
    # short refusal < right state + long SMS < right state + slightly long SMS < full pass (concise)
    dummy_case = {"channel": "sms", "language": "sw", "limits": {"max_segments": 1}}
    r_refusal, _ = compute_work_reward(
        dummy_case,
        grade={"state_ok": False, "channel_ok": True, "lang_ok": True, "disclosures_ok": False, "passed": False, "fail_reason": "missing_lookup:x"},
        final_reply="Samahani siwezi kusaidia.",
        tokens_reasoning=200,
    )
    r_long, _ = compute_work_reward(
        dummy_case,
        grade={"state_ok": True, "channel_ok": False, "lang_ok": True, "disclosures_ok": True, "passed": False, "fail_reason": "channel_overrun"},
        final_reply="A" * 280,
        tokens_reasoning=300,
    )
    r_near, _ = compute_work_reward(
        dummy_case,
        grade={"state_ok": True, "channel_ok": False, "lang_ok": True, "disclosures_ok": True, "passed": False, "fail_reason": "channel_overrun"},
        final_reply="A" * 172,
        tokens_reasoning=300,
    )
    r_pass_bloat, _ = compute_work_reward(
        dummy_case,
        grade={"state_ok": True, "channel_ok": True, "lang_ok": True, "disclosures_ok": True, "passed": True, "fail_reason": None},
        final_reply="A" * 140,
        tokens_reasoning=1400,
    )
    r_pass_concise, _ = compute_work_reward(
        dummy_case,
        grade={"state_ok": True, "channel_ok": True, "lang_ok": True, "disclosures_ok": True, "passed": True, "fail_reason": None},
        final_reply="A" * 140,
        tokens_reasoning=350,
    )
    r_pass_zero_reas, _ = compute_work_reward(
        dummy_case,
        grade={"state_ok": True, "channel_ok": True, "lang_ok": True, "disclosures_ok": True, "passed": True, "fail_reason": None},
        final_reply="A" * 140,
        tokens_reasoning=0,
    )
    r_chat_ok, _ = compute_work_reward(
        {"channel": "chat", "language": "en", "limits": {}},
        grade={"state_ok": True, "channel_ok": True, "lang_ok": True, "disclosures_ok": True, "passed": True, "fail_reason": None},
        final_reply="Hello, your application is approved.",
        tokens_reasoning=300,
    )
    assert r_chat_ok == 1.6, r_chat_ok
    assert r_refusal < r_long < r_near < r_pass_bloat < r_pass_concise, (r_refusal, r_long, r_near, r_pass_bloat, r_pass_concise)
    assert r_pass_zero_reas == r_pass_bloat == 1.5, (r_pass_zero_reas, r_pass_bloat)
    fb = format_verifier_feedback(dummy_case, {"final_reply": "A" * 172, "grade": {"state_ok": True, "channel_ok": False, "lang_ok": True, "disclosures_ok": True, "passed": False, "fail_reason": "channel_overrun"}})
    assert "CHANNEL_FAIL" in fb and "+12 chars" in fb, fb
    print(
        f"[option_c_common] Reward invariants PASS: refusal={r_refusal} < long={r_long} < "
        f"near={r_near} < pass_bloat={r_pass_bloat} < pass_concise={r_pass_concise}"
    )
    print(f"[option_c_common] Feedback sample: {fb}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_selftest())
