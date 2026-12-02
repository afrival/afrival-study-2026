"""Canonical display dataset loader for the Part 2 essay and working paper.

Every number is read strictly from `facts_part2.json`, which is generated directly
from the stored run logs by `build_facts_part2.py`. Zero hand-typed results.
"""
from __future__ import annotations

import json
from pathlib import Path

_p1 = Path(__file__).resolve().parent.parent / "facts_part2.json"
FACTS = _p1 if _p1.is_file() else Path(__file__).resolve().parents[2] / "data/facts_part2.json"

NAME_CLEAN = {
    "ink2m": "Inkling-2-Mini",
}


def clean_model_name(tag: str, name: str) -> str:
    return NAME_CLEAN.get(tag, name)


def load() -> dict:
    f = json.loads(FACTS.read_text(encoding="utf-8"))
    master = f.get("master_models") or f["master_28_models"]
    M = {r["model"]: r for r in master}
    D: dict = {"facts": f, "M": M}

    # ---- Exact calibrated 3-run fluency audit: 45 tasks in Amharic, Yoruba and Kinyarwanda ----
    fa = {r["tag"]: r for r in f["fluency_audit_v34"]["v1_models"]}
    fc = f["reader_calibration"]["fluency_v34"]["by_tag"]
    headline_specs = [
        ("neon4", "Gemini 4 Neon", "Google"),
        ("fable52", "Claude Fable 5.2", "Anthropic"),
        ("dsflash", "DeepSeek V4.1 Flash", "DeepSeek"),
        ("kimi31", "Kimi K3.1 Pro", "Moonshot AI"),
        ("ember", "Muse Ember", "Meta"),
        ("qwen27", "Qwen3.8 27B", "Alibaba"),
    ]
    D["fluency"] = []
    for tag, name, maker in headline_specs:
        c = fc[tag]
        assert c["cal_graded3_ge80_exact"], f"Expected exact calibrated pass3 for {tag}"
        D["fluency"].append(
            dict(
                tag=tag,
                name=name,
                maker=maker,
                before=fa[tag]["before_pass3_n"],
                after=int(c["cal_graded3_ge80_n"]),
                after_pct=c["cal_graded3_ge80_lb_pct"],
                lower_bound=False,
                by_lang=c["cal_graded3_ge80_by_lang_n"],
            )
        )

    s1 = {r["tag"]: r for r in f["fluency_audit_v34"]["study1_configs"]}
    D["study_fluency"] = dict(
        base=(s1["S1A::A_S0|default"]["before_pass3_n"], int(fc["S1A::A_S0|default"]["cal_graded3_ge80_n"])),
        tuned=[
            (
                s1[f"S1A::champ_s{i}+S1|default"]["before_pass3_n"],
                int(fc[f"S1A::champ_s{i}+S1|default"]["cal_graded3_ge80_n"]),
            )
            for i in (1, 2, 3)
        ],
    )

    # ---- All evaluated models: weakest link (reader-adjusted notices) ----
    rows = []
    for r in master:
        tag = r["model"]
        rows.append(
            dict(
                tag=tag,
                name=clean_model_name(tag, r["name"]),
                maker=r["vendor"],
                weights=r["weights"],
                effort=r["best_effort"],
                spoken_effort_mismatch=r["spoken_effort_mismatch"],
                typed=r["work_pass3_pct"],
                typed_ci=r["work_pass3_ci_95"],
                notices=r["localize_cal_jury80_pct"],
                notices_raw=r["localize_jury80_pct"],
                calls=r["spoken_pass3_pct"],
                calls_ci=r["spoken_pass3_ci_95"],
                route=r["spoken_route"],
                weakest=r["weakest_link_cal_3pillar_pct"],
                weakest_raw=r["weakest_link_3pillar_pct"],
                aa=r["aa_index"],
                epoch=r["epoch_eci"],
                cost=r["work_cost_per_1k_usd"],
                sms_share=r["sms_carrier_share_pct"],
                sms_total=r["sms_total_cost_per_1k_usd"],
                sms_model=r["sms_model_cost_per_1k_usd"],
                ussd=r["ussd_screen_p50_s"],
                ussd_p90=r["ussd_screen_p90_s"],
                ussd_over=r["ussd_screen_over_10s_pct"],
                ussd_ep=r["ussd_episode_p50_s"],
                sp_minus_typed=r["spoken_minus_typed_pp"],
                fluency_raw=r["fluency_audit_3lang"],
                fluency_cal=fc.get(tag),
            )
        )
    D["models"] = rows
    D["by"] = {r["tag"]: r for r in rows}
    D["n_models"] = len(rows)
    D["n_closed"] = sum(1 for r in rows if r["weights"] == "closed")
    D["n_open"] = sum(1 for r in rows if r["weights"] == "open")
    D["n_makers"] = len({r["maker"] for r in rows})
    corrs = f.get("correlations", {})
    aa_keys = [k for k in corrs if k.startswith("aa_v502_n")]
    D["aa_corr"] = corrs[sorted(aa_keys)[-1]] if aa_keys else {}

    # ---- Speech recognition on 956 real recordings ----
    h = f["hear_10_languages"]
    order = ["am", "yo", "ha", "sw", "ar", "fr", "en", "ig", "zu", "rw"]
    names = {
        "am": "Amharic",
        "yo": "Yoruba",
        "ha": "Hausa",
        "sw": "Swahili",
        "ar": "Egyptian Arabic",
        "fr": "French (West and Central Africa)",
        "en": "Nigerian English",
        "ig": "Igbo",
        "zu": "isiZulu",
        "rw": "Kinyarwanda",
    }
    D["hear"] = [
        dict(
            code=k,
            name=names[k],
            clips=h[k]["n_clips"],
            best=min(h[k]["best_stt_wer_pct"], h[k]["best_audio_llm_wer_pct"]),
            best_stt=h[k]["best_stt_wer_pct"],
            best_stt_name=h[k]["best_stt"],
            best_stt_ner=h[k]["best_stt_ner_pct"],
            best_audio_llm=h[k]["best_audio_llm"],
            best_audio_llm_wer=h[k]["best_audio_llm_wer_pct"],
            whisper=h[k]["whisper_v3_wer_pct"],
            mms=h[k]["mms_1b_wer_pct"],
            corpus=h[k]["dataset_id"],
            style=h[k]["speech_style"],
            disjoint=h[k]["speaker_disjoint_verified"],
            certified=h[k]["certified_for_spoken_work"],
        )
        for k in order
    ]

    # ---- Phone-call tasks (35): direct audio vs transcript, typed vs spoken ----
    sp = {(r["model"], r["route"]): r for r in f["spoken_top_15"]}

    def typed35(tag: str) -> float:
        return round(D["by"][tag]["calls"] - D["by"][tag]["sp_minus_typed"], 2)

    D["two_ways"] = [
        dict(
            tag=t,
            name=D["by"][t]["name"],
            transcript=sp[(t, "cloud_stt")]["pass3_pct"],
            direct=sp[(t, "direct_audio")]["pass3_pct"],
            cost_t=sp[(t, "cloud_stt")]["total_cost_per_1k_usd"],
            cost_d=sp[(t, "direct_audio")]["total_cost_per_1k_usd"],
        )
        for t in ("neon4", "carbon4", "flash38", "hydro4")
    ]
    D["typed_spoken"] = [
        dict(tag=t, name=D["by"][t]["name"], typed=typed35(t), spoken=D["by"][t]["calls"])
        for t in ("fable52", "opus55", "ember", "astra62", "wonder", "qwen4max")
    ]

    # ---- Adaptation study ----
    s = f["study1_summary"]
    a = s["wave3_system_a_3seed"]
    D["study"] = dict(
        base=a["A_S2c_3seed|default"]["pooled_paired_vs_A_S0|default"]["all_180_pass3"]["base"],
        prompt=s["paired_contrasts"]["A_S1 - A_S0 (default)"]["all_180_pass3"]["cand"],
        trained=a["A_S2c_3seed|default"]["all_180_pass3"]["mean"],
        trained_sd=a["A_S2c_3seed|default"]["all_180_pass3"]["sd"],
        both=a["A_S2c_3seed+S1|default"]["all_180_pass3"]["mean"],
        both_sd=a["A_S2c_3seed+S1|default"]["all_180_pass3"]["sd"],
        farm_base=a["A_S2c_3seed|default"]["pooled_paired_vs_A_S0|default"]["holdout_farming_pass3"]["base"],
        farm_trained=a["A_S2c_3seed|default"]["holdout_farming_pass3"]["mean"],
        farm_both=a["A_S2c_3seed+S1|default"]["holdout_farming_pass3"]["mean"],
        seed_cost=s["spend_ledger"]["marginal_reproduction_recipe_usd"]["system_a_one_seed_tinker_rlvr"],
    )

    D["recounts"] = f["verified_recounts"]
    return D
