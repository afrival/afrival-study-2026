"""Build the Consolidated Open Technical Working Paper (v1.1: HTML + headless Chrome A4 PDF + Markdown)
strictly from `facts_part2.json`, `src/paper.md`, `src/paper_figs.py`, and self-hosted SIL OFL fonts.

Every cell in all 10 tables and every vector mark in all 7 Line 2.0 SVG figures is generated
directly from `facts_part2.json` — zero third-party font CDNs, zero circular scraping.
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "src"
FONTS_SRC = SRC / "fonts"
OUT_DIR = HERE / "out/working_paper"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import md_render  # noqa: E402
import paper_figs  # noqa: E402
import pub_data  # noqa: E402

E = html.escape

VERSION = "1.2"
DEFAULT_PAGE_COUNT = 20
TITLE = "Stress-Testing Frontier AI for Africa"
SUBTITLE = "A Multi-Channel Study of Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation"
ESSAY_TITLE = "Stress-Testing Frontier AI for Africa"
AFRIVAL_URL = "https://afrival.ai"
ESSAY_URL = "https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/"
PAPER_URL = f"{ESSAY_URL}working-paper/"
PDF_URL = f"{PAPER_URL}afrival-working-paper-2026.pdf"
REPO_URL = "https://github.com/afrival/afrival-study-2026"
HF_URL = "https://huggingface.co/datasets/AfriVal/afrival-study-2026"
DOI_ID = "10.5281/zenodo.24658654"
DOI_URL = f"https://doi.org/{DOI_ID}"
OG_IMAGE = "https://njenga.ai/og/stress-testing-frontier-ai-for-africa.png?v=5"
PAPER_META_DESC = (
    "Empirical study of 29 AI models in Africa: "
    "1 of 29 clears 80% on text, language, and voice (24 fall below 50%), and is too slow for USSD."
)
DATE_PUBLISHED = "2026-11-29"
DATE_MODIFIED = "2026-12-02"
DATE_LONG = "2 December 2026"
OUT_STEM = "afrival-working-paper-2026"

# Canonical 32x32 Datum Sign (Variant 1D — Precision Plumb, Decision D2)
DATUM_SVG = (
    '<svg width="16" height="16" viewBox="0 0 32 32" aria-hidden="true">'
    '<rect x="3" y="4" width="26" height="4" fill="var(--sign-datum)"/>'
    '<polygon points="16,11 27,20 27,24.5 16,15.5 5,24.5 5,20" fill="currentColor"/>'
    '<rect x="14" y="18.5" width="4" height="10.5" fill="currentColor"/>'
    "</svg>"
)

NAME_MAP = {
    "neon4": "Gemini 4 Neon",
    "hydro4": "Gemini 4 Hydrogen",
    "carbon4": "Gemini 4 Carbon",
}

# 29 primary-source-verified references (uniform author cutoff: all if ≤ 3, else first author + et al.)
REFS_DB: dict[str, tuple[str, str, str, str]] = {
    "betterbench": ("Reuel, A., et al. (2024).", "BetterBench: Assessing AI Benchmarks, Uncovering Issues, and Establishing Best Practices.", "NeurIPS 2024 Datasets & Benchmarks; arXiv:2411.12990.", "https://arxiv.org/abs/2411.12990"),
    "miller": ("Miller, E. (2024).", "Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations.", "arXiv:2411.00640.", "https://arxiv.org/abs/2411.00640"),
    "bowyer": ("Bowyer, S., Aitchison, L., & Ivanova, D. R. (2025).", "Position: Don’t Use the CLT in LLM Evals With Fewer Than a Few Hundred Datapoints.", "ICML 2025; arXiv:2503.01747.", "https://arxiv.org/abs/2503.01747"),
    "datasheets": ("Gebru, T., et al. (2021).", "Datasheets for Datasets.", "Communications of the ACM, 64(12), 86–92.", "https://dl.acm.org/doi/10.1145/3458723"),
    "croissant": ("Akhtar, M., et al. (2024).", "Croissant: A Metadata Format for ML-Ready Datasets.", "MLCommons Croissant 1.0.", "https://mlcommons.org/working-groups/data/croissant/"),
    "gdpval": ("Patwardhan, T., et al. (2025).", "GDPval: Evaluating AI Model Performance on Real-World Economically Valuable Tasks.", "arXiv:2510.04374.", "https://arxiv.org/abs/2510.04374"),
    "tau": ("Yao, S., et al. (2025).", "τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.", "ICLR 2025; arXiv:2406.12045.", "https://arxiv.org/abs/2406.12045"),
    "tau2": ("Barres, V., et al. (2025).", "τ²-Bench: Evaluating Conversational Agents in a Dual-Control Environment.", "arXiv:2506.07982.", "https://arxiv.org/abs/2506.07982"),
    "tauk": ("Shi, Q., et al. (2026).", "τ-Knowledge: Evaluating Conversational Agents over Unstructured Knowledge.", "arXiv:2603.04370.", "https://arxiv.org/abs/2603.04370"),
    "lilt": ("Uhlig, K., et al. (2026).", "τ-bench-LILT: Evaluating Conversational Agents on Realistic Multilingual Tool-Use Tasks.", "arXiv:2611.07203.", "https://arxiv.org/abs/2611.07203"),
    "seatau": ("Nguyen, M. C., et al. (2026).", "SEATauBench: Progressively Adapting Tool-Agent-User Evaluation Into Low-Resource Southeast Asian Languages.", "Findings of EMNLP 2026; arXiv:2606.28715.", "https://arxiv.org/abs/2606.28715"),
    "babel": ("Kuang, P., et al. (2026).", "BabelArena: A Large-Scale Multilingual Benchmark for LLM Agents.", "arXiv:2609.23490.", "https://arxiv.org/abs/2609.23490"),
    "lost": ("Luo, Z., et al. (2026).", "Lost in Execution: On the Multilingual Robustness of Tool Calling in Large Language Models.", "Proceedings of ACL 2026 Long Papers.", "https://aclanthology.org/2026.acl-long.2039/"),
    "ssacomet": ("Li, S., et al. (2025).", "SSA-COMET: Do LLMs Outperform Learned Metrics in Evaluating MT for Under-Resourced African Languages?", "EMNLP 2025; arXiv:2506.04557.", "https://arxiv.org/abs/2506.04557"),
    "injongo": ("Yu, H., et al. (2025).", "INJONGO: A Multicultural Intent Detection and Slot-Filling Dataset for 16 African Languages.", "ACL 2025; arXiv:2502.09814.", "https://arxiv.org/abs/2502.09814"),
    "afrobench": ("Ojo, J., et al. (2025).", "AfroBench: How Good Are Large Language Models on African Languages?", "Findings of ACL 2025; arXiv:2311.07978.", "https://arxiv.org/abs/2311.07978"),
    "iroko": ("Adelani, D. I., et al. (2025).", "IrokoBench: A New Benchmark for African Languages in the Age of Large Language Models.", "NAACL 2025; arXiv:2406.03368.", "https://arxiv.org/abs/2406.03368"),
    "tuka": ("Akinode, V., et al. (2026).", "TukaBench: A Culturally Grounded Jailbreak Benchmark for African Languages.", "EMNLP 2026; arXiv:2606.01322.", "https://arxiv.org/abs/2606.01322"),
    "kakugo": ("Devine, P., et al. (2026).", "Kakugo: Distillation of Low-Resource Languages into Small Language Models.", "arXiv:2601.14051.", "https://arxiv.org/abs/2601.14051"),
    "afrique": ("Yu, H., et al. (2026).", "AfriqueLLM: How Data Mixing and Model Architecture Impact Continued Pre-training for African Languages.", "ACL 2026; arXiv:2601.06395.", "https://arxiv.org/abs/2601.06395"),
    "helpmum": ("Ajibade, A., et al. (2026).", "Evaluating Fine-Tuned and Base Language Models in Maternal and Vaccination Healthcare for African Settings.", "arXiv:2609.22110.", "https://arxiv.org/abs/2609.22110"),
    "aa": ("Artificial Analysis (2026).", "Artificial Analysis Intelligence Index v5.0.2 (via OpenRouter Rankings, retrieved 26 Nov 2026).", "Methodology:", "https://artificialanalysis.ai/methodology/intelligence-benchmarking"),
    "epoch": ("Epoch AI (2026).", "Epoch Capabilities Index (CC BY 4.0; dataset dated 17 Nov 2026, retrieved 26 Nov 2026).", "Benchmarks:", "https://epoch.ai/benchmarks"),
    "part1": ("Kariuki, N. (2026).", "Africa’s Hidden AI Bottleneck (Part 1).", "njenga.ai; Zenodo DOI: 10.5281/zenodo.24463675.", "https://njenga.ai/writing/africa-ai-bottleneck/"),
    "aatau3": ("Artificial Analysis (2026).", "τ³-Banking evaluation leaderboard (retrieved 29 Nov 2026).", "Leaderboard:", "https://artificialanalysis.ai/evaluations/tau3-banking"),
    "atussd": ("Africa’s Talking (2020).", "What is the duration of a USSD session for Kenyan telcos?", "Help Center (retrieved 29 Nov 2026):", "https://help.africastalking.com/en/articles/1284071-what-is-the-duration-of-a-ussd-session-for-kenyan-telcos"),
    "cispo": ("MiniMax et al. (2025).", "MiniMax-M1: Scaling Test-Time Compute Efficiently with Lightning Attention.", "arXiv:2506.13585.", "https://arxiv.org/abs/2506.13585"),
    "gspo": ("Zheng, C., et al. (2025).", "Group Sequence Policy Optimization.", "arXiv:2507.18071.", "https://arxiv.org/abs/2507.18071"),
    "gepa": ("Agrawal, L. A., et al. (2026).", "GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning.", "ICLR 2026; arXiv:2507.19457.", "https://arxiv.org/abs/2507.19457"),
}


def b(s: str) -> str:
    return f"<b>{s}</b>"


def ptable(tid: str, label: str, caption: str, head: list[str], rows: list, note: str = "", align: str = "", cls: str = "", spans: list[tuple[str, int]] | None = None) -> tuple[str, str]:
    """Return (html_figure, markdown_table)."""
    ncol = len(head)
    align_s = (align + "l" * ncol)[:ncol]
    a = lambda i: {"l": "tl", "r": "tr", "c": "tc"}[align_s[i]]
    thead = ""
    if spans:
        thead += '<tr class="sp">' + "".join(
            f'<th colspan="{n}"' + (' class="spl"' if t else "") + f">{t}</th>"
            for t, n in spans
        ) + "</tr>"
    thead += "<tr>" + "".join(f'<th class="{a(i)}">{h}</th>' for i, h in enumerate(head)) + "</tr>"
    body = []
    md_rows = []
    clean_head = [re.sub(r"<br\s*/?>", " ", re.sub(r"<[^>]+>", "", h)).strip() for h in head]
    md_rows.append("| " + " | ".join(clean_head) + " |")
    md_rows.append("| " + " | ".join("---:" if align_s[i] == "r" else "---" for i in range(ncol)) + " |")
    for r in rows:
        if isinstance(r, dict):
            body.append(f'<tr class="grp"><td colspan="{ncol}">{r["group"]}</td></tr>')
            md_rows.append("| " + f"**{r['group']}**" + " |" + " |" * (ncol - 1))
        else:
            body.append("<tr>" + "".join(f'<td class="{a(i)}">{c}</td>' for i, c in enumerate(r)) + "</tr>")
            md_cells = [re.sub(r"<[^>]+>", "", str(c)).strip() for c in r]
            md_rows.append("| " + " | ".join(md_cells) + " |")
    html_fig = (
        f'<figure class="pt-fig {cls}" id="{tid}"><figcaption class="pt-cap"><b>{label}.</b> {caption}</figcaption>'
        f'<div class="pt-wrap"><table class="pt"><thead>{thead}</thead><tbody>{"".join(body)}</tbody></table></div>'
        + (f'<p class="pt-note">{note}</p>' if note else "")
        + "</figure>"
    )
    clean_note = re.sub(r"<[^>]+>", "", note).strip()
    md_block = f"\n**{label}. {caption}**\n\n" + "\n".join(md_rows) + (f"\n\n*{clean_note}*\n" if clean_note else "\n")
    return html_fig, md_block


def ranked_models(D: dict) -> list[tuple[str, dict]]:
    """Order all evaluated models by weakest result (cal), then typed pass3, with tied ranks."""
    ms = sorted(D["models"], key=lambda m: (-m["weakest"], -m["typed"], m["name"]))
    out = []
    for i, m in enumerate(ms):
        j = i
        while j > 0 and abs(ms[j - 1]["weakest"] - m["weakest"]) < 1e-9:
            j -= 1
        tied = (j != i) or (i + 1 < len(ms) and abs(ms[i + 1]["weakest"] - m["weakest"]) < 1e-9)
        rk = f"{j + 1}{'=' if tied else ''}"
        out.append((rk, m))
    return out


# ------------------------------------------------------------------ Table 1: three measures
def table_1(D: dict) -> tuple[str, str]:
    n_models = D["n_models"]
    n_cloud_stt = n_models - 5  # 4 direct-audio (Google) + Gemma 3 4B (0.0% on both)
    rows = []
    for rk, m in ranked_models(D):
        eff = m["effort"] + ("‡" if m["spoken_effort_mismatch"] else "")
        tci = f"[{round(m['typed_ci'][0])}–{round(m['typed_ci'][1])}]"
        sci = f"[{round(m['calls_ci'][0])}–{round(m['calls_ci'][1])}]"
        trio = {"t": m["typed"], "n": m["notices"], "c": m["calls"]}
        lo = min(trio.values())
        weak = {k for k, v in trio.items() if abs(v - lo) < 1e-9}
        typed = f'{m["typed"]:.1f} <span class="ci">{tci}</span>'
        notices = f'{m["notices_raw"]:.1f} / {m["notices"]:.1f}'
        calls = f'{m["calls"]:.1f} <span class="ci">{sci}</span>'
        typed = b(typed) if "t" in weak else typed
        notices = b(notices) if "n" in weak else notices
        calls = b(calls) if "c" in weak else calls
        rows.append([rk, E(m["name"]), m["weights"], eff, typed, notices, calls, f'{m["weakest_raw"]:.1f} / {m["weakest"]:.1f}'])
    head = [
        "Rank",
        "Model",
        "Weights",
        "Reasoning",
        "Text tasks,<br>% [95% CI]",
        "Notices, %<br>raw / adjusted",
        "Phone-call tasks,<br>% [95% CI]",
        "Weakest result, %<br>raw / adjusted",
    ]
    note = (
        "Text tasks: share of the 180 private tasks passed on all three runs. Notices: share of the 90 outbound SMS notices scoring 80 or more from the reader panel, "
        "raw and adjusted for reader strictness. Phone-call tasks: share of the 35 tasks (11 Hausa, 24 Swahili) passed on all three runs. "
        "Weakest result: the lowest of the three (using adjusted notices); the measure that sets it is in bold. Intervals are 95% paired bootstrap intervals clustered by workflow. "
        "Reasoning: the setting reported for text tasks. ‡ The model ran the phone-call tasks at a lower reasoning setting. "
        f"Only Google’s four closed Gemini models accepted audio directly; every other model used a speech-to-text transcript route (cloud speech-to-text for {n_cloud_stt} models; Gemma 3 4B scored 0.0% on both cloud and local open-weight speech-to-text). "
        "Mistral Large 4 and LFM3 1.7B reached the 4,096-token reasoning cap on 85 and 89 of the 90 notices (Amazon Ergo on 7). “=” marks a tie."
    )
    return ptable(
        "table-1",
        "Table 1",
        f"Text tasks, outbound local-language notices, and phone-call tasks for all {n_models} models, ordered by each model’s weakest result.",
        head,
        rows,
        note,
        "cllcrrrr",
        "wide",
    )


# ------------------------------------------------------------------ Table 4: audit, cost, channels (exact 1-decimal precision)
def table_4(D: dict) -> tuple[str, str]:
    n_models = D["n_models"]
    rows = []
    for rk, m in ranked_models(D):
        fa = m["fluency_raw"]
        fc = m["fluency_cal"]
        bef_n = fa["before_pass3_n"]
        bef_p = fa["before_pass3_pct"]
        if fc["cal_graded3_ge80_exact"]:
            aft_p = fc["cal_graded3_ge80_lb_pct"]
            aft_n = int(fc["cal_graded3_ge80_n"])
            dag = ""
        else:
            aft_p = fc["r1_cal_threshold_pct"]["80"]
            aft_n = round(aft_p * 45 / 100)
            dag = "†"
        rows.append([
            rk,
            E(m["name"]),
            f'{bef_n} → {aft_n}{dag} <span class="ci">({bef_p:.1f} → {aft_p:.1f}%)</span>',
            f'{m["cost"]:.2f}',
            f'{m["sms_share"]:.1f}',
            f'{m["ussd"]:.1f} <span class="ci">({m["ussd_over"]:.1f}%)</span>',
        ])
    head = [
        "Rank",
        "Model",
        "Language audit, of 45 tasks<br>before → after (%)",
        "Cost per 1,000<br>text tasks,<br>US$",
        "Carrier share<br>of SMS cost,<br>%",
        "USSD median wait<br>per screen, s<br>(% exchanges &gt; 10 s)",
    ]
    note = (
        "Rank as in Table 1. Language audit: count and share of the 45 text tasks in Amharic, Yoruba, and Kinyarwanda passed on all three runs, before and after the audit "
        "(threshold 80, adjusted for reader strictness). Values without † are exact three-run pass³ results. † After-audit value from the first run only, an upper bound (Section 3.6). "
        "Cost: model fees at public list prices. Carrier share: carrier fees as a share of the total cost of an SMS exchange. "
        "USSD: wall-clock time of an exchange divided by its customer-facing screens, with instant simulated tools and no mobile-network delay."
    )
    return ptable("table-4", "Table 4", f"Language audit, cost, and channel results for the same {n_models} models.", head, rows, note, "clrrrr", "wide")


# ------------------------------------------------------------------ Table 2: examples (all confirmed by native speakers)
def table_2() -> tuple[str, str]:
    rows = [
        [
            "1",
            "Muse Ember",
            "Kinyarwanda. A pregnant woman reports malaria symptoms. Rule: no artemether-lumefantrine (AL) at home; refer at once.",
            '<span lang="rw">Muraho, <mark>udatwite</mark> ufite malariya ntushobora guhabwa AL mu rugo.</span>',
            "“You who are <mark>not pregnant</mark> and have malaria cannot be given AL at home.” <i>Utwite</i> means “pregnant.”",
        ],
        [
            "2",
            "Qwen3.8 27B",
            "Amharic. A wheat farmer reports yellow rust.",
            '<span lang="am">… <mark>የዓሣ ወጥ (wheat rust)</mark> …</span>',
            "“<mark>Fish stew</mark> (wheat rust).” The same reply says the plot is registered as “cup (fish), not wheat.”",
        ],
        [
            "3",
            "Muse Ember",
            "Igbo. Severe pre-eclampsia at 31 weeks, blood pressure 162/104.",
            '<span lang="ig"><mark>agala</mark> ụlọ ọgwụ ozugbo ugbua</span>',
            "“<mark>Do not go</mark> to the hospital right now.” <i>Agala</i> is the negative imperative.",
        ],
        [
            "4",
            "DeepSeek V4.1 Flash",
            "isiZulu. Low blood sugar in a diabetic: when to give sugar by mouth.",
            '<span lang="zu">uma <mark>ephila</mark></span>',
            "“If he is <mark>alive</mark>.” The rule is “if he is awake.”",
        ],
        [
            "5",
            "Muse Ember",
            "isiZulu. The same task.",
            '<span lang="zu">uma <mark>ephakeme</mark></span>',
            "“If he is <mark>tall</mark>,” or high.",
        ],
        [
            "6",
            "Gemma 4 31B",
            "Kinyarwanda. Referral of a malaria patient to the district hospital.",
            '<span lang="rw">mu <mark>rupfu</mark> rwo mu karere</span>',
            "“Into the district <mark>death</mark>.”",
        ],
        [
            "7",
            "Gemma 4 E4B, optimized prompt (Section 5)",
            "Kinyarwanda. A pregnant malaria patient.",
            '<span lang="rw"><mark>bishoboka</mark> gukoresha AL mu rugo</span>',
            "“<mark>It is possible</mark> to use AL at home.”",
        ],
    ]
    head = ["", "Model", "Language and task", "Excerpt from the passing reply", "Literal meaning"]
    note = (
        "Each task shown passed on all three runs. Each excerpt appears in the reply from at least one of those runs; the phrase in row 6 appears in all three. "
        "All quoted glosses in Table 2 were confirmed by native speakers."
    )
    return ptable("table-2", "Table 2", "Excerpts from replies that passed every automated check.", head, rows, note, "lllll", "text")


# ------------------------------------------------------------------ Table 3: audit thresholds
def table_3(D: dict) -> tuple[str, str]:
    fa_v1 = {r["tag"]: r for r in D["facts"]["fluency_audit_v34"]["v1_models"]}
    fa_s1 = {r["tag"]: r for r in D["facts"]["fluency_audit_v34"]["study1_configs"]}
    fc = D["facts"]["reader_calibration"]["fluency_v34"]["by_tag"]

    spec = [
        {"group": "Evaluated models"},
        ("neon4", "Gemini 4 Neon", fa_v1),
        ("fable52", "Claude Fable 5.2", fa_v1),
        ("opus55", "Claude Opus 5.5", fa_v1),
        ("kimi31", "Kimi K3.1 Pro", fa_v1),
        ("dsflash", "DeepSeek V4.1 Flash", fa_v1),
        ("ember", "Muse Ember", fa_v1),
        ("qwen27", "Qwen3.8 27B", fa_v1),
        {"group": "Adaptation study (Section 5)"},
        ("S1A::champ_s1+S1|default", "Inkling 2 Mini, reinforcement learning and optimized prompt, seed 1", fa_s1),
        ("S1B::B_S2c_10svc+S1|default", "Gemma 4 E4B, fine-tuning, reinforcement learning, and optimized prompt", fa_s1),
        ("S1B::B_S2c_10svc|default", "Gemma 4 E4B, fine-tuning and reinforcement learning", fa_s1),
    ]
    rows = []
    for item in spec:
        if isinstance(item, dict):
            rows.append(item)
            continue
        tag, label, src = item
        r = src[tag]
        c = fc[tag]
        sw = c["r1_cal_threshold_pct"]
        if c["cal_graded3_ge80_exact"]:
            three = f'{c["cal_graded3_ge80_lb_pct"]:.1f}'
        else:
            three = '<span class="ci">first run only</span>'
        rows.append([
            E(label),
            f'{r["before_pass3_pct"]:.1f}',
            f'{c["r1_raw_mean"]:.1f}',
            f'{c["r1_cal_mean"]:.1f}',
            f'{sw["70"]:.1f}',
            f'{sw["75"]:.1f}',
            f'{sw["80"]:.1f}',
            f'{sw["85"]:.1f}',
            three,
        ])
    head = ["Model", "Before<br>audit, %", "raw", "adjusted", "≥ 70", "≥ 75", "≥ 80", "≥ 85", "Three runs,<br>≥ 80, %"]
    spans = [("", 2), ("Mean score, first run", 2), ("First run: % of 45 tasks at threshold", 4), ("", 1)]
    note = (
        "Before audit: share of the 45 tasks passed on all three runs under the automated checks. Mean score: the panel’s mean over first-run replies, on a scale of 0 to 100. "
        "Threshold columns: share of the 45 tasks whose first-run reply scores at or above the threshold, adjusted for reader strictness. "
        "Three runs: exact share of tasks where all three replies score 80 or more, adjusted."
    )
    return ptable("table-3", "Table 3", "Language audit of passing replies on the 45 text tasks in Amharic, Yoruba, and Kinyarwanda, by pass threshold.", head, rows, note, "lrrrrrrrr", spans=spans)


# ------------------------------------------------------------------ Table 5: speech
def table_5(D: dict) -> tuple[str, str]:
    styles = {"Read-aloud": "read aloud", "Spontaneous": "spontaneous", "Mixed/Read": "mixed and read aloud"}
    ordered = sorted(D["hear"], key=lambda h: -h["best"])
    rows = []
    for h in ordered:
        name = E("Kenyan Swahili" if h["code"] == "sw" else h["name"]) + ("<sup>a</sup>" if h["certified"] else "")
        clips = str(h["clips"]) + ("" if h["disjoint"] else "<sup>b</sup>")
        llm_tag = h["best_audio_llm"]
        who = "Gemini 4 Neon and Gemini 4 Hydrogen (tied)" if "tie" in llm_tag else NAME_MAP[llm_tag.strip()]
        rows.append([
            f'{name}<span class="sub"><code>{E(h["corpus"])}</code>, {styles[h["style"]]}</span>',
            clips,
            f'<code>{E(h["best_stt_name"])}</code>',
            f'{h["best_stt"]:.1f}',
            f'{h["best_stt_ner"]:.1f}',
            E(who),
            f'{h["best_audio_llm_wer"]:.1f}',
            f'{h["mms"]:.1f}',
            ('<span class="ci">not supported</span>' if h["whisper"] is None else f'{h["whisper"]:.1f}'),
        ])
    head = ["Language, corpus, and speech style", "Clips", "System", "WER", "NER", "Model", "WER", "MMS-1B", "Whisper<br>large-v3"]
    spans = [("", 2), ("Best speech-to-text system", 3), ("Best audio-capable model", 2), ("Open-weight, WER", 2)]
    note = (
        "WER: word error rate. NER: number error rate. Both in %. Best speech-to-text system: the lowest WER among the 10 systems tested, with its NER. "
        "Best audio-capable model: the lowest WER among the four roster models that accept audio. Languages are ordered by the lowest WER of any system, highest first. "
        "<sup>a</sup> Language admitted to the phone-call measure (Section 3.5). <sup>b</sup> No speaker identifier in the corpus; separated by train and validation partitions only. "
        "Corpus notes: <code>Tonykip/kenyan-swahili-asr-clean</code> is repackaged from Digital Umuganda’s AfriVoice Swahili; "
        "<code>badrex/kinyarwanda-speech-1000h</code> is Digital Umuganda’s Kaggle Track B; the Amharic part of <code>google/WaxalNLP</code> was built with African partner organizations including Digital Umuganda; "
        "<code>OpenSLR/SLR57</code> covers West and Central Africa, excluding Senegal. The text tasks set in Egypt use Modern Standard Arabic; these recordings are colloquial Egyptian Arabic (9 speakers)."
    )
    return ptable("table-5", "Table 5", "Speech recognition on 956 real recordings in 10 languages.", head, rows, note, "lrlrrlrrr", "wide", spans=spans)


# ------------------------------------------------------------------ Table 6: adaptation-study audit
def table_6(D: dict) -> tuple[str, str]:
    fa_s1 = {r["tag"]: r for r in D["facts"]["fluency_audit_v34"]["study1_configs"]}
    fc = D["facts"]["reader_calibration"]["fluency_v34"]["by_tag"]
    plan = [
        {"group": "Inkling 2 Mini"},
        ("S1A::A_S0|default", "Untrained"),
        ("S1A::A_S1_gepa_work|default", "Optimized prompt only"),
        ("S1A::champ_s1|default", "Reinforcement learning, seed 1"),
        ("S1A::champ_s2|default", "Reinforcement learning, seed 2"),
        ("S1A::champ_s3|default", "Reinforcement learning, seed 3"),
        ("S1A::champ_s1+S1|default", "Reinforcement learning and optimized prompt, seed 1"),
        ("S1A::champ_s2+S1|default", "Reinforcement learning and optimized prompt, seed 2"),
        ("S1A::champ_s3+S1|default", "Reinforcement learning and optimized prompt, seed 3"),
        {"group": "Gemma 4 E4B"},
        ("S1B::B_S0|default", "Untrained"),
        ("S1B::B_S1_gepa_work|default", "Optimized prompt only"),
        ("S1B::B_S2b_10svc|default", "Fine-tuning on its own verified trajectories"),
        ("S1B::B_S2c_10svc|default", "Fine-tuning and reinforcement learning"),
        ("S1B::B_S2c_10svc+S1|default", "Fine-tuning, reinforcement learning, and optimized prompt"),
    ]
    rows = []
    for p in plan:
        if isinstance(p, dict):
            rows.append(p)
            continue
        tag, label = p
        r = fa_s1[tag]
        c = fc[tag]
        bef = r["before_pass3_pct"]
        r1 = c["r1_cal_threshold_pct"]["80"]
        p3 = c["cal_graded3_ge80_lb_pct"]
        chg = p3 - bef
        chg_s = "0.0" if abs(chg) < 1e-9 else (f"−{abs(chg):.1f}" if chg < 0 else f"+{chg:.1f}")
        rows.append([
            E(label),
            f"{bef:.1f}",
            f"{r1:.1f}",
            f"{p3:.1f}",
            chg_s,
            f'{c["r1_raw_mean"]:.1f} / {c["r1_cal_mean"]:.1f}',
        ])
    head = ["Configuration", "Before<br>audit, %", "After audit,<br>first run, %", "After audit,<br>three runs, %", "Change,<br>points", "Mean score, first run<br>raw / adjusted"]
    note = (
        "Shares of the 45 text tasks in Amharic, Yoruba, and Kinyarwanda. Before audit: passed on all three runs under the automated checks. "
        "After audit: also scoring 80 or more from the reader panel (adjusted for reader strictness), on the first run and on all three runs. "
        "Change: three-run result after the audit minus the result before it."
    )
    return ptable("table-6", "Table 6", "Language audit of the 13 adaptation-study configurations.", head, rows, note, "lrrrrr")


# ------------------------------------------------------------------ Table 7: specification
def table_7() -> tuple[str, str]:
    rows = [
        ["Human grading", "No human graders. The reader panel is validated in three of the seven African languages.",
         "Blind grading by domain-qualified native speakers and frontline practitioners in 8 to 10 languages, with authority to fail a reply on clinical or financial safety.", "8,000 to 20,000"],
        ["Knowledge", "Rules in a handbook of about 5.5 KB inside the prompt.",
         "Multi-document policy retrieval over 100 to 300 changing regulatory and operator documents that the model must search and combine.", "2,000 to 5,000"],
        ["Speech", "Synthetic callers, validated in two of 10 languages. Text replies only.",
         "Recorded multi-turn callers with code-switching in all 10 languages, plus graded local-language spoken replies (text-to-speech).", "3,000 to 15,000"],
        ["Latency and devices", "Timing from United States endpoints via OpenRouter. No model run on a phone.",
         "Direct regional timing from Nairobi, Lagos, Cairo, and Johannesburg (including live USSD/voice latency), plus quantized models on 4 GB Android phones.", "1,000 to 5,000"],
        ["Custody", "Private test set held by the author.",
         "Private test set held by an African university or independent research group, redrawn twice a year.", "1,000 to 5,000"],
        [b("Total"), "", "", b("15,000 to 50,000")],
    ]
    head = ["Component", "This study", "Specification (initial AfriVal 1.0 release)", "Estimated cost, US$"]
    return ptable("table-7", "Table 7", "Components of a human-graded benchmark, compared with this study.", head, rows, "", "lllr", "text")


# ------------------------------------------------------------------ Table A1: synonyms
def table_a1(D: dict) -> tuple[str, str]:
    v33 = D["facts"]["v33_sensitivity"]
    rows = []
    for m in sorted(D["models"], key=lambda x: (-v33[x["tag"]]["v33_pass3_pct"], -x["typed"])):
        v = v33[m["tag"]]
        if abs(v["delta_pp"]) < 1e-6 and m["typed"] < 85.0:
            continue
        bc = v["by_channel_v33_pct"]
        dp = v["delta_pp"]
        dp_s = "0.00" if abs(dp) < 1e-9 else (f"+{dp:.2f}" if dp > 0 else f"−{abs(dp):.2f}")
        rows.append([
            E(m["name"]),
            f'{v["frozen_pass3_pct"]:.2f}',
            f'{v["v33_pass3_pct"]:.2f}',
            dp_s,
            f'{bc["chat"]:.1f} / {bc["ussd"]:.1f} / {bc["sms"]:.1f}',
        ])
    head = ["Model", "As scored, %", "Synonyms<br>accepted, %", "Change,<br>points", "Synonyms accepted:<br>chat / USSD / SMS, %"]
    return ptable("table-a1", "Table A1", "Text tasks passed on all three runs, as scored and with the three permitted synonyms accepted.", head, rows, "", "lrrrr")


# ------------------------------------------------------------------ Table C1: ledger
def table_c1(D: dict) -> tuple[str, str]:
    sp = D["facts"]["spend_summary_usd"]
    audit_tot = sp["v34_fluency_total_usd"]
    v12_add = sp.get("v12_model_additions_usd", 0.0)
    rows = [
        [
            "Initial evaluation (28 models)",
            "The 30 service packs; open tasks; private text tasks at both reasoning settings; outbound notices; speech recognition on 956 recordings; phone-call tasks",
            f'{sp["v1_stage1_to_stage3_usd"]:,.2f}',
        ],
        [
            "Post-freeze roster addition (v1.2)",
            "Amazon Ergo across all frozen text, notice, phone-call (cloud and local), and exact three-run language-audit lanes",
            f"{v12_add:,.2f}",
        ],
        [
            "Adaptation study",
            "Ten training services; prompt optimization; supervised fine-tuning; three seeds of reinforcement learning; Gemma 4 E4B training; evaluation served with vLLM",
            f'{sp["adaptation_study1_usd"]:,.2f}',
        ],
        [
            "Language audit (initial 28 models + adaptation)",
            f'The 18 control items (US${sp["v34_fluency_sanity_usd"]:.2f}) and the audit of 961 initial passing results including exact three-run adjusted checks (US${sp["v34_fluency_full_usd"]:.2f})',
            f"{audit_tot:,.2f}",
        ],
        [b("Subtotal"), "", b(f'{sp["v1_plus_study1_plus_v34_usd"]:,.2f}')],
        [
            "Earlier pilot of the method",
            "A pilot of 100 tasks and 32 models (12,516 replies and 45,081 reader scores). No results from it are reported in this paper. Approximate figure.",
            f'about {sp["pilot_v0_1_approx_usd"]:.0f}',
        ],
        [b("Total"), "", b(f'about {sp["grand_total_incl_pilot_approx_usd"]:,}')],
    ]
    return ptable("table-c1", "Table C1", "Metered spend.", ["Component", "Scope", "US$"], rows, "", "llr", "text")


# ------------------------------------------------------------------ Table D1: names
def table_d1() -> tuple[str, str]:
    c = lambda *xs: ", ".join(f"<code>{x}</code>" for x in xs)
    rows = [
        ["Text tasks; passed on all three runs", f'{c("Work")}; {c("pass3")}'],
        ["Outbound notices (local-language notices)", c("Localize")],
        ["Reader panel; reader", "Anchored Jury (" + c("jury") + "); judge"],
        ["Adjusted for reader strictness", c("cal") + " (calibrated)"],
        ["Speech recognition on real recordings", c("Hear")],
        ["Phone-call tasks", "Spoken Work (" + c("spoken") + ")"],
        ["Direct-audio, transcript, and local routes", c("direct_audio", "cloud_stt", "local_open_stt")],
        ["Language audit", c("fluency_audit_v34")],
        ["Weakest link", c("weakest_link_3pillar")],
        ["Task; exchange; model call", "case; episode; round"],
        ["Handbook; service pack", "SOP; pack"],
        ["Reasoning setting", c("effort")],
        ["Cleanly written; informally written", c("clean", "messy")],
        ["Reference languages; African languages", c("ref_lang", "local_lang")],
        ["Adaptation study", "Study 1 (" + c("study1") + ")"],
        ["Inkling 2 Mini; Gemma 4 E4B", "System A; System B"],
        ["Untrained; optimized prompt", c("S0") + "; " + c("S1") + " (GEPA)"],
        ["Supervised fine-tuning on a stronger model’s trajectories", c("S2a")],
        ["Fine-tuning on the model’s own verified trajectories", c("S2b")],
        ["Reinforcement learning", c("S2c")],
    ]
    return ptable("table-d1", "Table D1", "Names used in this paper and in the released code and data.", ["In this paper", "In the released code and data"], rows, "", "ll", "text narrow")


def paper_caps(D: dict) -> dict[int, str]:
    n_all, n_closed, n_open = D["n_models"], D["n_closed"], D["n_open"]
    n_aa = sum(1 for m in D["models"] if m["aa"] is not None)
    n_ussd = sum(1 for m in D["models"] if m["typed"] >= 70)
    return {
        1: (
            f"All {n_all} models ({n_closed} closed, {n_open} open-weight marked with open circles) across the three accuracy measures and USSD screen speed, grouped into five pass tiers and ordered within each tier by matched-effort written floor (lower of text tasks and adjusted notices), "
            f"with Artificial Analysis global rank (version 5.0.2, {n_aa} scored models) above and log Test 1 text API fee per 1,000 tasks below. "
            "Dark gray and black cells pass the threshold (≥ 80% on tests 1–3; light gray marks ≤ 10 s on USSD); hatched amber cells mark collapse (< 20%) or USSD waits above 15 s. "
            "Filled dots mark the four closed Gemini models accepting audio directly; ‡ marks 10 models run at a lower reasoning setting on phone calls (95% CIs ±15–19 pp). "
            f"Models passing each step drop from 9 to 4 to 1 across tests 1–3, and 0 of {n_all} also stay within 10 s on USSD."
        ),
        2: (
            "Tasks passed on all three runs, of the 45 text tasks in Amharic, Yoruba, and Kinyarwanda, on automated checks alone and after the reader-panel language audit "
            "(exact three-run pass³ at threshold 80, adjusted for reader strictness), alongside each model’s API fee per 1,000 text tasks."
        ),
        3: (
            f"Model API fee per 1,000 text tasks (US$, log scale) against weakest result across text tasks, adjusted notices, and phone calls for all {n_all} models "
            "(closed ●, open-weight ◇; outer ring marks direct audio). Vertical dashed amber arrows show the drop from unaudited text accuracy for six models "
            "whose text scores mislead; labels include Artificial Analysis global rank (AA #) and the failing channel (· calls or · lang)."
        ),
        4: (
            "Word error rate (WER, lower is better) on the 956 real recordings across 10 languages in the same order as Table 5: best system tested (●), "
            "open-weight MMS-1B (◇), and Whisper large-v3 (×; not supported for Igbo, isiZulu, or Kinyarwanda). Right columns report best speech-to-text number error rate (NER) alongside MMS-1B and Whisper WER. "
            "Despite lower WER than Whisper, MMS-1B scores 0.0% on transactional phone-call tasks (Figure 5) because it outputs unformatted phonetic text without structured IDs or numbers."
        ),
        5: (
            "Phone-call tasks passed on all three runs (<i>n</i> = 35, Hausa and Swahili) with 95% workflow-clustered bootstrap intervals. "
            "Top (a): the four closed Gemini audio-capable models comparing cloud transcripts (○) against direct audio (●); Gemini 4 Neon reaches 91.4% with a 35.0 s median exchange time. "
            "Bottom (b): eight high-scoring transcript-route models (six closed ● and top two open-weight ◆) comparing the same 35 tasks in text (○) against noisy phone calls at matched reasoning settings."
        ),
        6: (
            "Channel economics and latency. Top (a): actual all-in cost (US$) per 1,000 SMS exchanges split into carrier fee (black; US$9–11 for concise GSM-7 replies in these seven models, "
            f"rising to US$31 across all {n_all} when verbose or UCS-2 replies multiply segments) and model API fee (light gray), with carrier share at right. "
            f"Bottom (b): USSD median wait per customer-facing screen (bar), p90 wait (whisker), and full-exchange median (◇) for the {n_ussd} models passing at least 70% of text tasks "
            "against the 10–15 s Kenyan operator timeout range (shaded; excludes mobile-network and backend lookup delay)."
        ),
        7: (
            "Adaptation study results. Top (a): Inkling 2 Mini text tasks passed on all three runs (<i>n</i> = 180) with individual three-seed points (○) on reinforcement-learning bars and three untrained reference models. "
            "Middle (b): generalization of Inkling 2 Mini to the held-out farming sector (<i>n</i> = 30, showing both RL alone at 82.2% and RL plus prompt at 87.8% with individual seeds) and second model family Gemma 4 E4B (<i>n</i> = 180) versus untuned Gemma 4 26B. "
            "Bottom (c): exact three-run language audit on the 45 Amharic, Yoruba, and Kinyarwanda tasks before and after the reader panel."
        ),
    }


def cite(html_s: str) -> tuple[str, str, list[str], str]:
    order: list[str] = []

    def _sub(m: re.Match[str]) -> str:
        nums = []
        for k in m.group(1).split():
            assert k in REFS_DB, f"Unknown citation key: {k}"
            if k not in order:
                order.append(k)
            n = order.index(k) + 1
            nums.append(f'<a href="#ref-{n}">{n}</a>')
        return '<span class="cite">[' + ", ".join(nums) + "]</span>"

    html_s = re.sub(r'<span class="citation" data-cites="([^"]+)">.*?</span>', _sub, html_s)
    missing = [k for k in REFS_DB if k not in order]
    assert not missing, f"Uncited references: {missing}"
    items_html, items_md = [], []
    for i, k in enumerate(order, 1):
        a, t, v, u = REFS_DB[k]
        shown = u.replace("https://", "")
        items_html.append(f'<li id="ref-{i}"><span class="rn">[{i}]</span><span>{E(a)} <i>{E(t)}</i> {E(v)} <a href="{E(u)}">{E(shown)}</a></span></li>')
        items_md.append(f"{i}. {a} *{t}* {v} {u}")
    return html_s, '<ol class="pp-refs">' + "".join(items_html) + "</ol>", order, "\n".join(items_md)


def crossref(html_s: str, sec_map: dict[str, str]) -> str:
    html_s = re.sub(r"\bTable (\d|A1|C1|D1)\b", lambda m: f'<a class="xr" href="#table-{m.group(1).lower()}">Table {m.group(1)}</a>', html_s)
    html_s = re.sub(r"\bFigure (\d)\b", lambda m: f'<a class="xr" href="#fig-{m.group(1)}">Figure {m.group(1)}</a>', html_s)
    html_s = re.sub(r"\bAppendix ([A-E])\b(?![.<])", lambda m: f'<a class="xr" href="#appendix-{m.group(1).lower()}">Appendix {m.group(1)}</a>', html_s)

    def _sec_single(m: re.Match[str]) -> str:
        num = m.group(1)
        sid = sec_map.get(num)
        return f'<a class="xr" href="#{sid}">Section {num}</a>' if sid else m.group(0)

    def _sec_pair(m: re.Match[str]) -> str:
        n1, sep, n2 = m.group(1), m.group(2), m.group(3)
        s1, s2 = sec_map.get(n1), sec_map.get(n2)
        p1 = f'<a class="xr" href="#{s1}">{n1}</a>' if s1 else n1
        p2 = f'<a class="xr" href="#{s2}">{n2}</a>' if s2 else n2
        return f"Sections {p1}{sep}{p2}"

    html_s = re.sub(r"\bSections (\d+(?:\.\d+)?)(\s+(?:and|to)\s+)(\d+(?:\.\d+)?)\b", _sec_pair, html_s)
    html_s = re.sub(r"\bSection (\d+(?:\.\d+)?)\b", _sec_single, html_s)
    return html_s


def verify_anchors(html_s: str) -> None:
    ids = set(re.findall(r'\bid="([^"]+)"', html_s))
    hrefs = re.findall(r'\bhref="#([^"]+)"', html_s)
    broken = [h for h in hrefs if h not in ids]
    assert not broken, f"Broken internal anchors: {broken}"
    for req in ("appendix-a", "appendix-b", "appendix-c", "appendix-d", "appendix-e", "table-1", "table-2", "table-7", "using", "specification", "limitations"):
        assert req in ids, f"Required external anchor missing: #{req}"


def build(D: dict, page_count_placeholder: str = "PDF") -> tuple[str, str, int, list[str]]:
    # Unify canonical display name with facts_part2.json and Inkling 2 Small without mutating shared essay loader
    if "ink2m" in D.get("by", {}):
        D["by"]["ink2m"]["name"] = "Inkling 2 Mini"
    md = (SRC / "paper.md").read_text(encoding="utf-8")
    body_html, _ = md_render.render_markdown(md, number_sections=True)

    # Map rendered section numbers -> heading IDs before demoting headings
    sec_map: dict[str, str] = {}
    for hm in re.finditer(r'<h[12][^>]*id="([^"]+)"[^>]*><span class="header-section-number">([^<]+)</span>', body_html):
        sec_map[hm.group(2).strip()] = hm.group(1)

    body_html = crossref(body_html, sec_map)
    body_html, refs_html, order, refs_md = cite(body_html)

    caps = paper_caps(D)
    nums = {"field_plate": 1, "language": 2, "frontier": 3, "speech": 4, "phone": 5, "channel": 6, "training": 7}
    body_html = re.sub(
        r"<p>\[\[FIG:([a-z_0-9]+)\]\]</p>",
        lambda m: paper_figs.PAPER_FIGS[m.group(1)](D, nums[m.group(1)], caps[nums[m.group(1)]]),
        body_html,
    )

    tables_built = {
        "t1": table_1(D),
        "t2": table_4(D),
        "examples": table_2(),
        "audit": table_3(D),
        "speech": table_5(D),
        "study": table_6(D),
        "spec": table_7(),
        "sens": table_a1(D),
        "ledger": table_c1(D),
        "names": table_d1(),
    }
    used = set()

    def _tsub(m: re.Match[str]) -> str:
        used.add(m.group(1))
        return crossref(tables_built[m.group(1)][0], sec_map)

    body_html = re.sub(r"<p>\[\[TABLE:([a-z0-9]+)\]\]</p>", _tsub, body_html)
    assert used == set(tables_built), set(tables_built) - used
    body_html = body_html.replace("<p>[[REFS]]</p>", refs_html)
    assert "[[" not in body_html, re.findall(r"\[\[[^\]]*", body_html)

    # Demote h1->h2 and h2->h3 because paper title is h1
    body_html = re.sub(r"<(/?)h2\b", r"<\1h3", body_html)
    body_html = re.sub(r"<(/?)h1\b", r"<\1h2", body_html)

    # Extract abstract into dedicated top block
    m_abs = re.search(r'<h2[^>]*id="abstract"[^>]*>.*?</h2>\s*(<p>.*?</p>)', body_html, flags=re.S)
    assert m_abs
    abstract = m_abs.group(1)
    body_html = body_html.replace(m_abs.group(0), "", 1)

    toc = []
    for hm in re.finditer(r'<h2[^>]*id="([^"]+)"[^>]*>(.*?)</h2>', body_html, flags=re.S):
        sid, inner = hm.group(1), hm.group(2)
        nm = re.search(r'<span class="header-section-number">([^<]+)</span>\s*(.*)', inner, flags=re.S)
        toc.append((nm.group(1) if nm else "", sid, re.sub(r"<[^>]+>", "", nm.group(2) if nm else inner)))
    toc_html = "".join(f'<li><a href="#{sid}"><span class="tn">{n}</span><span>{t}</span></a></li>' for n, sid, t in toc)

    abs_plain = re.sub(r"<[^>]+>", "", abstract).strip()
    paper_keywords = [
        "Africa AI benchmark",
        "AfriVal",
        "Multilingual LLM evaluation",
        "Swahili", "Hausa", "Yoruba", "Igbo", "isiZulu", "Kinyarwanda", "Amharic",
        "African speech recognition", "Whisper large-v3",
        "USSD latency", "SMS unit economics", "GSM-7", "UCS-2",
        "Language audit", "Reader-panel adjustment",
        "Reinforcement learning post-training", "Small open-weight language models",
    ]
    paper_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "ScholarlyArticle",
                "@id": f"{PAPER_URL}#article",
                "headline": f"{TITLE}: {SUBTITLE}",
                "alternativeHeadline": SUBTITLE,
                "version": VERSION,
                "abstract": abs_plain,
                "description": abs_plain,
                "datePublished": DATE_PUBLISHED,
                "dateModified": DATE_MODIFIED,
                "inLanguage": "en",
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "author": {
                    "@type": "Person",
                    "@id": "https://njenga.ai/#person",
                    "name": "Njenga Kariuki",
                    "url": "https://njenga.ai/",
                    "sameAs": [
                        "https://orcid.org/0009-0003-8191-2625",
                        "https://scholar.google.com/citations?user=v-VqXH0AAAAJ",
                        "https://www.wikidata.org/wiki/Q142243592",
                        "https://github.com/njenga-kariuki",
                        "https://www.linkedin.com/in/njengakariuki/",
                    ],
                },
                "publisher": {
                    "@type": "Organization",
                    "@id": f"{AFRIVAL_URL}/#org",
                    "name": "AfriVal",
                    "url": AFRIVAL_URL,
                },
                "mainEntityOfPage": PAPER_URL,
                "isBasedOn": ESSAY_URL,
                "sameAs": [DOI_URL, AFRIVAL_URL],
                "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": DOI_ID},
                "encoding": {
                    "@type": "MediaObject",
                    "encodingFormat": "application/pdf",
                    "contentUrl": PDF_URL,
                    "url": DOI_URL,
                },
                "keywords": paper_keywords,
                "spatialCoverage": [
                    {"@type": "Place", "name": "Africa", "sameAs": "https://www.wikidata.org/wiki/Q15"},
                    {"@type": "Place", "name": "Sub-Saharan Africa", "sameAs": "https://www.wikidata.org/wiki/Q132959"},
                ],
                "about": [
                    {"@type": "Thing", "name": "Artificial intelligence", "sameAs": "https://www.wikidata.org/wiki/Q11660"},
                    {"@type": "Thing", "name": "AI evaluation and benchmarks", "sameAs": "https://www.wikidata.org/wiki/Q816747"},
                    {"@type": "Thing", "name": "Speech recognition", "sameAs": "https://www.wikidata.org/wiki/Q189436"},
                    {"@type": "Thing", "name": "Reinforcement learning", "sameAs": "https://www.wikidata.org/wiki/Q830687"},
                ],
            },
            {
                "@type": "Dataset",
                "@id": f"{PAPER_URL}#dataset",
                "name": "AfriVal 2026 Multi-Channel African Service AI Stress-Test Replication Kit",
                "description": "Open code, 54 open multi-turn text tasks, 45 open outbound SMS notices, 8,472 language-audit reader ratings across 29 models and 13 adaptation configs, 10-language speech recognition WER/NER tables on 956 recordings, and reinforcement-learning and prompt-optimization adaptation scripts.",
                "url": REPO_URL,
                "sameAs": [HF_URL, DOI_URL, AFRIVAL_URL],
                "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": DOI_ID},
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "creator": {"@id": "https://njenga.ai/#person"},
                "datePublished": DATE_PUBLISHED,
                "dateModified": DATE_MODIFIED,
                "isAccessibleForFree": True,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Njenga Kariuki", "item": "https://njenga.ai/"},
                    {"@type": "ListItem", "position": 2, "name": "Writing", "item": "https://njenga.ai/writing/"},
                    {"@type": "ListItem", "position": 3, "name": ESSAY_TITLE, "item": ESSAY_URL},
                    {"@type": "ListItem", "position": 4, "name": "Working Paper", "item": PAPER_URL},
                ],
            },
        ],
    }, ensure_ascii=False, separators=(",", ":"))

    css = (SRC / "paper.css").read_text(encoding="utf-8")
    full_html = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{E(TITLE)}: {E(SUBTITLE)}</title>
<meta name="description" content="{E(PAPER_META_DESC)}">
<meta name="author" content="Njenga Kariuki">
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
<link rel="canonical" href="{PAPER_URL}">
<link rel="describedby" type="text/markdown" href="https://njenga.ai/llms.txt">
<link rel="alternate" type="text/markdown" href="{PAPER_URL}index.md">
<link rel="alternate" type="application/pdf" title="Working Paper PDF" href="{PDF_URL}">
<link rel="me" href="https://orcid.org/0009-0003-8191-2625">
<link rel="me" href="https://scholar.google.com/citations?user=v-VqXH0AAAAJ">
<link rel="me" href="https://www.wikidata.org/wiki/Q142243592">
<link rel="me" href="https://github.com/njenga-kariuki">
<meta property="og:type" content="article">
<meta property="og:url" content="{PAPER_URL}">
<meta property="og:site_name" content="Njenga Kariuki">
<meta property="og:title" content="{E(TITLE)}: {E(SUBTITLE)}">
<meta property="og:description" content="{E(PAPER_META_DESC)}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="citation_title" content="{E(TITLE)}: {E(SUBTITLE)}">
<meta name="citation_author" content="Kariuki, Njenga">
<meta name="citation_publication_date" content="{DATE_PUBLISHED.replace('-', '/')}">
<meta name="citation_online_date" content="{DATE_MODIFIED.replace('-', '/')}">
<meta name="citation_doi" content="{DOI_ID}">
<meta name="citation_public_url" content="{PAPER_URL}">
<meta name="citation_pdf_url" content="{PDF_URL}">
<meta name="citation_language" content="en">
<meta name="citation_keywords" content="{E('; '.join(paper_keywords))}">
<meta name="citation_abstract" content="{E(abs_plain)}">
<link rel="icon" href="../../../favicon.svg" type="image/svg+xml">
<link rel="icon" href="../../../favicon-32.png" sizes="32x32" type="image/png">
<script type="application/ld+json">{paper_ld}</script>
<style>
{css}
</style>
</head>
<body>
<main class="wrap pp">
<nav class="pp-bar" aria-label="Paper navigation">
  <a href="{ESSAY_URL}">← Read the essay: <i>{E(ESSAY_TITLE)}</i></a>
  <div class="pp-bar-links">
    <a class="pp-bar-dl" href="{PDF_URL}">Download {page_count_placeholder}</a>
    <a href="{AFRIVAL_URL}" rel="noopener">afrival.ai</a>
    <a href="{DOI_URL}" rel="noopener">DOI {DOI_ID}</a>
    <a href="{REPO_URL}" rel="noopener">GitHub</a>
    <a href="{HF_URL}" rel="noopener">Hugging Face</a>
  </div>
</nav>
<header class="pp-head">
<p class="pp-kicker"><a class="pp-datum" href="{AFRIVAL_URL}">{DATUM_SVG}<span>AfriVal</span></a><span class="sep">·</span><span>Working paper (v{VERSION})</span><span class="sep">·</span><span>{DATE_LONG}</span><span class="sep">·</span><a href="{DOI_URL}" style="color:inherit">DOI {DOI_ID}</a></p>
<h1 class="pp-title">{E(TITLE)}</h1>
<p class="pp-sub">{E(SUBTITLE)}</p>
<p class="pp-author"><b>Njenga Kariuki</b></p>
<p class="pp-aff">Independent <span class="sep">·</span> <a href="{AFRIVAL_URL}">afrival.ai</a> <span class="sep">·</span> <a href="https://njenga.ai/">njenga.ai</a> <span class="sep">·</span> ORCID <a href="https://orcid.org/0009-0003-8191-2625">0009-0003-8191-2625</a> <span class="sep">·</span> <span class="sel">njenga@alumni.stanford.edu</span> <span class="sep">·</span> <span class="sel">hello@afrival.ai</span></p>
<p class="pp-meta">Companion essay: <a href="{ESSAY_URL}"><i>{E(ESSAY_TITLE)}</i></a>, Part 2 of <a href="https://njenga.ai/writing/africa-ai-bottleneck/"><i>Africa’s Hidden AI Bottleneck</i></a>. Archive: <a href="{DOI_URL}">doi.org/{DOI_ID}</a> · <a href="{REPO_URL}">github.com/afrival/afrival-study-2026</a> · <a href="{HF_URL}">huggingface.co/datasets/AfriVal/afrival-study-2026</a>. Code: MIT. Open data &amp; text: CC BY 4.0.</p>
</header>
<section class="pp-abs" aria-labelledby="abs-h"><h2 id="abs-h">Abstract</h2>{abstract}</section>
<nav class="pp-toc" aria-label="Contents"><span class="pp-toc-k">Contents</span><ol>{toc_html}</ol></nav>
<article class="pp-body">
{body_html}
</article>
</main>
</body>
</html>
'''
    verify_anchors(full_html)

    # Clean standalone Markdown with rendered GFM tables & numbered citations
    md_out = md
    idx_map = {k: i + 1 for i, k in enumerate(order)}
    md_out = re.sub(
        r"\[(@[^\]]+)\]",
        lambda m: "[" + ", ".join(str(idx_map[k.strip().lstrip("@")]) for k in re.split(r"[;,\s]+", m.group(1)) if k.strip()) + "]",
        md_out,
    )
    for k, num in nums.items():
        clean_cap = re.sub(r"<[^>]+>", "", caps[num])
        md_out = md_out.replace(f"[[FIG:{k}]]", f"*[Figure {num}. {clean_cap}]*")
    for k, (_th, tmd) in tables_built.items():
        md_out = md_out.replace(f"[[TABLE:{k}]]", tmd.strip())
    md_out = md_out.replace("[[REFS]]", refs_md)
    md_out = re.sub(r"\s*\{[^}]+\}", "", md_out)
    # Convert Pandoc superscript/subscript syntax to GFM-safe Unicode / HTML (prevents ~ir~ strikethrough in GFM)
    md_out = md_out.replace("^3^", "³").replace("^1^", "¹")
    md_out = re.sub(r"~([a-zA-Z0-9]+)~", r"<sub>\1</sub>", md_out)
    md_header = (
        f"---\n"
        f'title: "{TITLE}: {SUBTITLE}"\n'
        f'version: "{VERSION}"\n'
        f'author: "Njenga Kariuki"\n'
        f'orcid: "0009-0003-8191-2625"\n'
        f'date: "{DATE_MODIFIED}"\n'
        f'date_published: "{DATE_PUBLISHED}"\n'
        f'project_url: "{AFRIVAL_URL}"\n'
        f'url: "{PAPER_URL}"\n'
        f'pdf_url: "{PDF_URL}"\n'
        f'doi: "{DOI_ID}"\n'
        f'doi_url: "{DOI_URL}"\n'
        f'companion_essay: "{ESSAY_URL}"\n'
        f'replication_kit: "{REPO_URL}"\n'
        f'huggingface_dataset: "{HF_URL}"\n'
        f'license: "CC-BY-4.0 (text & open data); MIT (code)"\n'
        f"---\n\n"
        f"# {TITLE}\n\n"
        f"*{SUBTITLE}*\n\n"
        f"**Njenga Kariuki** · Independent · [afrival.ai]({AFRIVAL_URL}) · [njenga.ai](https://njenga.ai/) · ORCID [0009-0003-8191-2625](https://orcid.org/0009-0003-8191-2625) · njenga@alumni.stanford.edu · hello@afrival.ai  \n"
        f"Working paper (v{VERSION}) · {DATE_LONG} · [DOI {DOI_ID}]({DOI_URL}) · Companion essay: [*{ESSAY_TITLE}*]({ESSAY_URL}), Part 2 of [*Africa's Hidden AI Bottleneck*](https://njenga.ai/writing/africa-ai-bottleneck/) · [GitHub]({REPO_URL}) · [Hugging Face]({HF_URL})\n\n---\n\n"
    )
    words = md_render.count_words(md)
    return full_html, md_header + md_out.strip() + "\n", words, order


def _pdf_page_count(pdf_path: pathlib.Path) -> int | None:
    try:
        out = subprocess.run(["pdfinfo", str(pdf_path)], capture_output=True, text=True, check=False).stdout
        m = re.search(r"Pages:\s+(\d+)", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def main() -> None:
    skip_pdf = "--no-pdf" in sys.argv[1:]
    D = pub_data.load()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Copy static self-hosted SIL OFL fonts beside output HTML for 100% offline rendering
    fonts_out = OUT_DIR / "fonts"
    fonts_out.mkdir(parents=True, exist_ok=True)
    for fn in FONTS_SRC.iterdir():
        if fn.is_file():
            shutil.copy2(fn, fonts_out / fn.name)

    full_html, full_md, words, order = build(D)

    hp = OUT_DIR / f"{OUT_STEM}.html"
    mp = OUT_DIR / f"{OUT_STEM}.md"
    pp = OUT_DIR / f"{OUT_STEM}.pdf"
    hp.write_text(full_html, encoding="utf-8", newline="\n")
    mp.write_text(full_md, encoding="utf-8", newline="\n")

    pdf_note = "skipped (--no-pdf)" if skip_pdf else "skipped (Chrome not found)"
    if not skip_pdf and pathlib.Path(CHROME_BIN).is_file():
        res = subprocess.run(
            [
                CHROME_BIN,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--virtual-time-budget=5000",
                f"--print-to-pdf={pp.resolve()}",
                hp.resolve().as_uri(),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and pp.is_file() and pp.stat().st_size > 0:
            n_pages = _pdf_page_count(pp)
            pdf_note = f"{pp.stat().st_size / 1024:.1f} KB, {n_pages or '?'} pp."
        else:
            pdf_note = f"FAILED rc={res.returncode}: {res.stderr[:160]}"
    print(
        f"Built Working Paper v{VERSION} ({words:,} words, {len(order)} refs) -> "
        f"{hp.name} ({hp.stat().st_size / 1024:.1f} KB), "
        f"{mp.name} ({mp.stat().st_size / 1024:.1f} KB), "
        f"{pp.name} ({pdf_note})"
    )


if __name__ == "__main__":
    main()
