"""Build the Consolidated Open Technical Working Paper (v1.1: HTML + headless Chrome A4 PDF + Markdown)
strictly from `facts_part2.json`, `src/paper.md`, `src/paper_figs.py`, and self-hosted SIL OFL fonts.

Every cell in all 10 tables and every vector mark in all 7 Line 2.0 SVG figures is generated
directly from `facts_part2.json` — zero third-party font CDNs, zero circular scraping.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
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

VERSION = "1.2.1"
DEFAULT_PAGE_COUNT = 20
TITLE = "Stress-Testing Frontier AI for Africa"
SUBTITLE = "A Multi-Channel Study of Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation"
ESSAY_TITLE = "Stress-Testing Frontier AI for Africa"
OG_TITLE_SHORT = f"{TITLE} — AfriVal Working Paper (v{VERSION})"
OG_IMG_ALT = (
    "AfriVal empirical working paper cover: 29 frontier and open AI models evaluated across "
    "African multi-turn text, local-language notices, noisy phone calls, and USSD speed."
)
AFRIVAL_URL = "https://afrival.ai"
ESSAY_URL = "https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/"
PART1_URL = "https://njenga.ai/writing/africa-ai-bottleneck/"
PAPER_URL = f"{ESSAY_URL}working-paper/"
PDF_URL = f"{PAPER_URL}afrival-working-paper-2026.pdf"
REPO_URL = "https://github.com/afrival/afrival-study-2026"
HF_URL = "https://huggingface.co/datasets/AfriVal/afrival-study-2026"
DOI_ID = "10.5281/zenodo.24658654"
DOI_URL = f"https://doi.org/{DOI_ID}"
OG_IMAGE = "https://njenga.ai/og/stress-testing-frontier-ai-for-africa.png?v=6"
PAPER_META_DESC = (
    "Empirical study of 29 AI models in Africa: "
    "1 of 29 clears 80% on text, language, and voice (24 fall below 50% on at least one test), "
    "and exceeds a 10s USSD screen limit (US endpoints)."
)
DATE_PUBLISHED = "2026-11-29"
DATE_MODIFIED = "2026-12-03"
DATE_LONG = "3 December 2026"
OUT_STEM = "afrival-working-paper-2026"

# Canonical 32x32 Datum Sign (Variant 1D — Precision Plumb, Decision D2)
DATUM_SVG = (
    '<svg width="16" height="16" viewBox="0 0 32 32" aria-hidden="true" focusable="false">'
    '<rect x="3" y="4" width="26" height="4" fill="var(--sign-datum)"/>'
    '<polygon points="16,11 27,20 27,24.5 16,15.5 5,24.5 5,20" fill="currentColor"/>'
    '<rect x="14" y="18.5" width="4" height="10.5" fill="currentColor"/>'
    "</svg>"
)


def fmt1(v: float) -> str:
    """Round half-up to 1 decimal place (avoids binary float drift e.g. 24.95 -> 24.9)."""
    return f"{Decimal(str(v)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):.1f}"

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


def ptable(
    tid: str,
    label: str,
    caption: str,
    head: list[str],
    rows: list,
    note: str = "",
    align: str = "",
    cls: str = "",
    spans: list[tuple[str, int]] | None = None,
    card_labels: list[str] | None = None,
) -> tuple[str, str]:
    """Return (html_figure, markdown_table) with full WCAG 2.2 AA semantics."""
    ncol = len(head)
    align_s = (align + "l" * ncol)[:ncol]
    a = lambda i: {"l": "tl", "r": "tr", "c": "tc"}[align_s[i]]
    thead = ""
    col_headers: list[str] | None = None
    if spans:
        sp_cells = []
        span_group_ids: list[str | None] = []
        col_cursor = 0
        for gi, (t, n) in enumerate(spans):
            if t:
                gid = f"{tid}-g{gi}"
                sp_cells.append(f'<th id="{gid}" scope="colgroup" colspan="{n}" class="spl">{t}</th>')
                span_group_ids.extend([gid] * n)
            else:
                sp_cells.append(f'<td colspan="{n}" aria-hidden="true"></td>')
                span_group_ids.extend([None] * n)
            col_cursor += n
        thead += '<tr class="sp">' + "".join(sp_cells) + "</tr>"
        leaf_cells = []
        col_headers = []
        for i, h in enumerate(head):
            cid = f"{tid}-c{i}"
            leaf_cells.append(f'<th id="{cid}" scope="col" class="{a(i)}">{h}</th>')
            gid = span_group_ids[i] if i < len(span_group_ids) else None
            col_headers.append(f"{gid} {cid}" if gid else cid)
        thead += "<tr>" + "".join(leaf_cells) + "</tr>"
    else:
        thead += "<tr>" + "".join(f'<th scope="col" class="{a(i)}">{h}</th>' for i, h in enumerate(head)) + "</tr>"

    body = []
    md_rows = []
    clean_head = [re.sub(r"<br\s*/?>", " ", re.sub(r"<[^>]+>", "", h)).strip() for h in head]
    md_rows.append("| " + " | ".join(clean_head) + " |")
    md_rows.append("| " + " | ".join("---:" if align_s[i] == "r" else "---" for i in range(ncol)) + " |")
    for r in rows:
        if isinstance(r, dict):
            body.append(f'<tr class="grp"><th scope="colgroup" colspan="{ncol}">{r["group"]}</th></tr>')
            md_rows.append("| " + f"**{r['group']}**" + " |" + " |" * (ncol - 1))
        else:
            is_sum = bool(r) and (str(r[0]).startswith("<b>Subtotal") or str(r[0]).startswith("<b>Total"))
            tr_cls = ' class="sum-row"' if is_sum else ""
            tds = []
            for i, c in enumerate(r):
                extra = ""
                if col_headers:
                    extra += f' headers="{col_headers[i]}"'
                if card_labels and i < len(card_labels):
                    extra += f' data-label="{E(card_labels[i])}"'
                tds.append(f'<td class="{a(i)}"{extra}>{c}</td>')
            body.append(f"<tr{tr_cls}>" + "".join(tds) + "</tr>")
            md_cells = [re.sub(r"<[^>]+>", "", str(c)).strip() for c in r]
            md_rows.append("| " + " | ".join(md_cells) + " |")

    scroll_hint = '<p class="pt-scroll-hint" aria-hidden="true">Swipe horizontally to view all columns →</p>'
    html_fig = (
        f'<figure class="pt-fig {cls}" id="{tid}">'
        f'<figcaption class="pt-cap" id="{tid}-cap"><b>{label}.</b> {caption}</figcaption>'
        f'{scroll_hint}'
        f'<div class="pt-wrap" role="region" tabindex="0" aria-labelledby="{tid}-cap">'
        f'<table class="pt" aria-labelledby="{tid}-cap"><thead>{thead}</thead><tbody>{"".join(body)}</tbody></table></div>'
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
        "Mistral Large 4 and LFM3 1.7B reached the 4,096-token reasoning cap with empty output on 85 and 89 of the 90 notices (Amazon Ergo on 7). “=” marks a tie."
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
            '“You who are <mark>not pregnant</mark> and have malaria cannot be given AL at home.” <i lang="rw">Utwite</i> means “pregnant.”',
        ],
        [
            "2",
            "Qwen3.8 27B",
            "Amharic. A wheat farmer reports yellow rust.",
            '<span lang="am">… <mark>የዓሣ ወጥ <span lang="en">(wheat rust)</span></mark> …</span>',
            "“<mark>Fish stew</mark> (wheat rust).” The same reply says the plot is registered as “cup (fish), not wheat.”",
        ],
        [
            "3",
            "Muse Ember",
            "Igbo. Severe pre-eclampsia at 31 weeks, blood pressure 162/104.",
            '<span lang="ig"><mark>agala</mark> ụlọ ọgwụ ozugbo ugbua</span>',
            '“<mark>Do not go</mark> to the hospital right now.” <i lang="ig">Agala</i> is the negative imperative.',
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
    head = ['<span class="sr-only">Example </span>#', "Model", "Language and task", "Excerpt from the passing reply", "Literal meaning"]
    note = (
        "Each task shown passed on all three runs. Each excerpt appears in the reply from at least one of those runs; "
        "the mistranslation rupfu (“death”) in row 6 appears in all three. "
        "All quoted glosses in Table 2 were confirmed by native speakers."
    )
    return ptable(
        "table-2",
        "Table 2",
        "Excerpts from replies that passed every automated check.",
        head,
        rows,
        note,
        "lllll",
        "text",
        card_labels=["Example", "Model", "Language and task", "Excerpt from the passing reply", "Literal meaning"],
    )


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
            fmt1(h["best_stt"]),
            fmt1(h["best_stt_ner"]),
            E(who),
            fmt1(h["best_audio_llm_wer"]),
            fmt1(h["mms"]),
            ('<span class="ci">not supported</span>' if h["whisper"] is None else fmt1(h["whisper"])),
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
        bef_n = r["before_pass3_n"]
        p3_n = int(c["cal_graded3_ge80_n"])
        bef = (bef_n / 45.0) * 100.0
        r1 = c["r1_cal_threshold_pct"]["80"]
        p3 = (p3_n / 45.0) * 100.0
        chg = ((p3_n - bef_n) / 45.0) * 100.0
        chg_s = "0.0" if abs(chg) < 1e-9 else (f"−{fmt1(abs(chg))}" if chg < 0 else f"+{fmt1(chg)}")
        rows.append([
            E(label),
            fmt1(bef),
            fmt1(r1),
            fmt1(p3),
            chg_s,
            f'{fmt1(c["r1_raw_mean"])} / {fmt1(c["r1_cal_mean"])}',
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
    return ptable(
        "table-7",
        "Table 7",
        "Components of a human-graded benchmark, compared with this study.",
        head,
        rows,
        "",
        "lllr",
        "text",
        card_labels=["Component", "This study", "AfriVal 1.0 specification", "Estimated cost (US$)"],
    )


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
            f"All {n_all} models ({n_closed} closed, {n_open} open-weight marked with open circles) across the three accuracy measures and USSD screen speed, grouped into five pass tiers and ordered within each tier by written floor (lower of text tasks and adjusted notices), "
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


def crossref(html_s: str, sec_map: dict[str, str], exclude_id: str | None = None) -> str:
    """Link Section/Table/Figure (incl. sub-panels 5a-7c)/Appendix without double-linking or self-linking."""
    def _mk(tid: str, label: str) -> str:
        if exclude_id and tid == exclude_id:
            return label
        return f'<a class="xr" href="#{tid}">{label}</a>'

    def _sub(seg: str) -> str:
        seg = re.sub(
            r"\bTable (\d|A1|C1|D1)\b",
            lambda m: _mk(f"table-{m.group(1).lower()}", m.group(0)),
            seg,
        )
        seg = re.sub(
            r"\bFigure ([1-7])([a-c])?\b",
            lambda m: _mk(f"fig-{m.group(1)}", m.group(0)),
            seg,
        )
        seg = re.sub(
            r"\bAppendix ([A-E])\b(?![.<])",
            lambda m: _mk(f"appendix-{m.group(1).lower()}", m.group(0)),
            seg,
        )

        def _sec_single(m: re.Match[str]) -> str:
            num = m.group(1)
            sid = sec_map.get(num)
            return _mk(sid, f"Section {num}") if sid else m.group(0)

        def _sec_pair(m: re.Match[str]) -> str:
            n1, sep, n2 = m.group(1), m.group(2), m.group(3)
            s1, s2 = sec_map.get(n1), sec_map.get(n2)
            p1 = _mk(s1, n1) if s1 else n1
            p2 = _mk(s2, n2) if s2 else n2
            return f"Sections {p1}{sep}{p2}"

        seg = re.sub(r"\bSections (\d+(?:\.\d+)?)(\s+(?:and|to)\s+)(\d+(?:\.\d+)?)\b", _sec_pair, seg)
        seg = re.sub(r"\bSection (\d+(?:\.\d+)?)\b", _sec_single, seg)
        return seg

    out: list[str] = []
    in_a = 0
    in_svg = 0
    for tok in re.split(r"(<[^>]+>)", html_s):
        if tok.startswith("<"):
            low = tok.lower()
            if low.startswith("<a ") or low == "<a>":
                in_a += 1
            elif low.startswith("</a"):
                in_a = max(0, in_a - 1)
            elif low.startswith("<svg"):
                in_svg += 1
            elif low.startswith("</svg"):
                in_svg = max(0, in_svg - 1)
            out.append(tok)
        elif in_a or in_svg:
            out.append(tok)
        else:
            out.append(_sub(tok))
    return "".join(out)


def add_cite_ids_and_backlinks(body_html: str) -> str:
    """Give each first inline citation an id, link Ref [1] Zenodo DOI, and add screen-only ↩ back-links."""
    seen_refs: dict[int, str] = {}

    def _mark_cite(m: re.Match[str]) -> str:
        n = int(m.group(1))
        if n not in seen_refs:
            cid = f"cite-{n}"
            seen_refs[n] = cid
            return f'<a id="{cid}" href="#ref-{n}">{n}</a>'
        return m.group(0)

    body_html = re.sub(r'<a href="#ref-(\d+)">\1</a>', _mark_cite, body_html)
    body_html = body_html.replace(
        "Zenodo DOI: 10.5281/zenodo.24463675.",
        'Zenodo DOI: <a href="https://doi.org/10.5281/zenodo.24463675">10.5281/zenodo.24463675</a>.',
    )

    def _add_back(m: re.Match[str]) -> str:
        n = int(m.group(1))
        inner = m.group(2)
        if n in seen_refs:
            back = f' <a class="ref-back" href="#{seen_refs[n]}" aria-label="Back to citation {n} in text">↩</a>'
            return f'<li id="ref-{n}">{inner}{back}</span></li>'
        return m.group(0)

    body_html = re.sub(r'<li id="ref-(\d+)">(.*?)</span></li>', _add_back, body_html, flags=re.S)
    return body_html


def _build_desktop_rail() -> str:
    return (
        '<aside class="pp-rail" aria-label="Paper navigation">'
        '<nav aria-labelledby="rail-toc-h">'
        '<h2 id="rail-toc-h" class="rail-h">On this page</h2>'
        '<ol class="rail-list">'
        '<li><a href="#abstract"><span class="rn">—</span><span>Abstract</span></a></li>'
        '<li><a href="#introduction"><span class="rn">1</span><span>Introduction</span></a></li>'
        '<li><a href="#related"><span class="rn">2</span><span>Related work</span></a></li>'
        '<li><a href="#method"><span class="rn">3</span><span>Method</span></a></li>'
        '<li><a href="#results"><span class="rn">4</span><span>Results</span></a>'
        '<ol class="rail-sub">'
        '<li><a href="#r-typed"><span class="rn">4.1</span><span>Text tasks</span></a></li>'
        '<li><a href="#r-audit"><span class="rn">4.2</span><span>Language audit</span></a></li>'
        '<li><a href="#r-weakest"><span class="rn">4.3</span><span>Weakest link</span></a></li>'
        '<li><a href="#r-global"><span class="rn">4.4</span><span>Cost frontier</span></a></li>'
        '<li><a href="#r-speech"><span class="rn">4.5</span><span>Speech &amp; calls</span></a></li>'
        '<li><a href="#r-channel"><span class="rn">4.6</span><span>Cost &amp; USSD</span></a></li>'
        '</ol></li>'
        '<li><a href="#adaptation"><span class="rn">5</span><span>Adaptation study</span></a></li>'
        '<li><a href="#limitations"><span class="rn">6</span><span>Limitations</span></a></li>'
        '<li><a href="#using"><span class="rn">7</span><span>Using these results</span></a></li>'
        '<li><a href="#specification"><span class="rn">8</span><span>AfriVal 1.0 spec</span></a></li>'
        '<li><a href="#appendix-a"><span class="rn">A</span><span>Synonym check</span></a></li>'
        '<li><a href="#appendix-b"><span class="rn">B</span><span>Pack errata</span></a></li>'
        '<li><a href="#appendix-c"><span class="rn">C</span><span>Cost ledger</span></a></li>'
        '<li><a href="#appendix-d"><span class="rn">D</span><span>Code names</span></a></li>'
        '<li><a href="#appendix-e"><span class="rn">E</span><span>Disclosures</span></a></li>'
        '<li><a href="#references"><span class="rn">Ref</span><span>References (29)</span></a></li>'
        '</ol>'
        '</nav>'
        '<details class="rail-exhibits">'
        '<summary>Figures (7) &amp; Tables (10)</summary>'
        '<ul class="rail-ex-list">'
        '<li><a href="#fig-1"><b>Fig 1.</b> 29-model matrix</a></li>'
        '<li><a href="#table-1"><b>Table 1.</b> Main 3-measure scores</a></li>'
        '<li><a href="#table-2"><b>Table 2.</b> Passing-reply failures</a></li>'
        '<li><a href="#fig-2"><b>Fig 2.</b> Language audit collapse</a></li>'
        '<li><a href="#table-3"><b>Table 3.</b> Audit thresholds</a></li>'
        '<li><a href="#table-4"><b>Table 4.</b> Audit, cost &amp; USSD</a></li>'
        '<li><a href="#fig-3"><b>Fig 3.</b> Cost–reliability frontier</a></li>'
        '<li><a href="#table-5"><b>Table 5.</b> Speech WER/NER</a></li>'
        '<li><a href="#fig-4"><b>Fig 4.</b> Real-speech WER plot</a></li>'
        '<li><a href="#fig-5"><b>Fig 5.</b> Phone-call routes</a></li>'
        '<li><a href="#fig-6"><b>Fig 6.</b> SMS cost &amp; USSD wait</a></li>'
        '<li><a href="#fig-7"><b>Fig 7.</b> RL adaptation results</a></li>'
        '<li><a href="#table-6"><b>Table 6.</b> Adaptation audit</a></li>'
        '<li><a href="#table-7"><b>Table 7.</b> AfriVal 1.0 spec</a></li>'
        '<li><a href="#table-a1"><b>Table A1.</b> Synonym sensitivity</a></li>'
        '<li><a href="#table-c1"><b>Table C1.</b> Spend ledger</a></li>'
        '<li><a href="#table-d1"><b>Table D1.</b> Code-name map</a></li>'
        '</ul>'
        '</details>'
        '<div class="rail-util">'
        f'<a class="rail-pdf" href="{PDF_URL}">Download PDF ({DEFAULT_PAGE_COUNT} pp.)</a>'
        '<a href="#cite">Cite / BibTeX</a>'
        f'<a href="{AFRIVAL_URL}">← Back to afrival.ai</a>'
        '<a href="#top">↑ Back to top</a>'
        '</div>'
        '</aside>'
    )


def _build_mobile_jump() -> str:
    return (
        '<details class="pp-mjump" id="pp-mjump">'
        '<summary>Contents ▾</summary>'
        '<div class="pp-mjump-panel" role="navigation" aria-label="Jump to section">'
        '<a href="#abstract">Abstract</a>'
        '<a href="#introduction">1. Introduction</a>'
        '<a href="#related">2. Related work</a>'
        '<a href="#method">3. Method</a>'
        '<a href="#results">4. Results (Fig 1 · Table 1)</a>'
        '<a href="#r-audit">4.2 Language audit (Table 2 · Fig 2)</a>'
        '<a href="#r-global">4.4 Cost frontier (Fig 3)</a>'
        '<a href="#r-speech">4.5 Speech &amp; calls (Table 5 · Fig 4–5)</a>'
        '<a href="#r-channel">4.6 SMS &amp; USSD (Fig 6)</a>'
        '<a href="#adaptation">5. Adaptation study (Fig 7 · Table 6)</a>'
        '<a href="#limitations">6. Limitations</a>'
        '<a href="#using">7. Using these results</a>'
        '<a href="#specification">8. AfriVal 1.0 specification</a>'
        '<a href="#appendix-a">Appendices A–E</a>'
        '<a href="#references">References (29)</a>'
        '<a href="#cite">Cite / BibTeX</a>'
        f'<a href="{ESSAY_URL}">Companion essay (overview)</a>'
        '</div>'
        '</details>'
    )


def _build_cite_and_footer() -> tuple[str, str]:
    bibtex = (
        "@techreport{kariuki2026afrival,\n"
        "  author = {Kariuki, Njenga},\n"
        "  title  = {Stress-Testing Frontier AI for Africa: A Multi-Channel Study of\n"
        "            Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation},\n"
        "  institution = {AfriVal},\n"
        "  year   = {2026},\n"
        "  month  = {December},\n"
        f"  number = {{Working Paper v{VERSION}}},\n"
        f"  doi    = {{{DOI_ID}}},\n"
        f"  url    = {{{PAPER_URL}}}\n"
        "}"
    )
    cite_sec = (
        '<section class="pp-cite" id="cite" aria-labelledby="cite-h">'
        '<h2 id="cite-h">Cite this working paper</h2>'
        '<p class="pp-cite-plain">'
        f'Kariuki, N. (2026). <i>{E(TITLE)}: {E(SUBTITLE)}</i> (Working Paper v{VERSION}). AfriVal. '
        f'<a href="{DOI_URL}">{DOI_URL}</a>'
        '</p>'
        '<div class="pp-cite-head">'
        '<span class="pp-cite-lbl">BibTeX</span>'
        '<button type="button" class="pp-copy-btn" id="copy-bib-btn">Copy BibTeX</button>'
        '</div>'
        f'<pre class="pp-bibtex" id="bibtex-block"><code>{E(bibtex)}</code></pre>'
        '<span class="sr-only" id="copy-status" aria-live="polite"></span>'
        '<div class="pp-versions">'
        '<h3>Version history</h3>'
        '<ul>'
        '<li><b>v1.2.1 (3 December 2026):</b> Web edition overhaul (sticky outline rail, WCAG 2.2 AA tables &amp; 200% zoom, mobile specimen cards, Scholar/JSON-LD fixes); resolved 4 Figure 3 label collisions and tightened §3.3, §4.2, §4.5, and §5.2 primary-data precision. Zero model scores changed.</li>'
        '<li><b>v1.2 (2 December 2026):</b> Added Amazon Ergo (29 models total) under frozen roster addendum manifest <code>0d57d6ee…</code>; reader strictness held fixed at the initial 28-model calibration.</li>'
        '<li><b>v1.0 (29 November 2026):</b> Initial 28-model working paper release and public archive.</li>'
        '</ul>'
        '</div>'
        '</section>'
    )
    footer = (
        '<footer class="pp-foot">'
        '<div class="pp-foot-inner">'
        '<div class="pp-foot-grid">'
        '<div>'
        f'<a class="pp-foot-brand" href="{AFRIVAL_URL}">{DATUM_SVG}<span>AfriVal</span></a>'
        '<p class="pp-foot-desc">Independent empirical evaluation of AI on African frontline services. '
        'No model maker or operator funded, previewed, or influenced this study.</p>'
        '</div>'
        '<div>'
        '<h2 class="pp-foot-h">Read &amp; explore</h2>'
        '<ul class="pp-foot-links">'
        f'<li><a href="{AFRIVAL_URL}">← AfriVal home (afrival.ai)</a></li>'
        f'<li><a href="{ESSAY_URL}">Companion essay (overview)</a></li>'
        f'<li><a href="{PART1_URL}">Part 1: Africa’s Hidden AI Bottleneck</a></li>'
        '<li><a href="#top">↑ Back to top</a></li>'
        '</ul>'
        '</div>'
        '<div>'
        '<h2 class="pp-foot-h">Artifacts &amp; formats</h2>'
        '<ul class="pp-foot-links">'
        f'<li><a href="{PDF_URL}">Working Paper PDF (v{VERSION} · {DEFAULT_PAGE_COUNT} pp. A4)</a></li>'
        f'<li><a href="{DOI_URL}">Zenodo Archive (DOI {DOI_ID})</a></li>'
        f'<li><a href="{REPO_URL}">Replication Code (GitHub · MIT)</a></li>'
        f'<li><a href="{HF_URL}">Open Data &amp; Transcripts (Hugging Face)</a></li>'
        f'<li><a href="{PAPER_URL}index.md">Plain Markdown Edition (index.md)</a></li>'
        '</ul>'
        '</div>'
        '<div>'
        '<h2 class="pp-foot-h">Contact &amp; author</h2>'
        '<ul class="pp-foot-links">'
        '<li><a href="mailto:hello@afrival.ai"><!--email_off-->hello@afrival.ai<!--/email_off--></a></li>'
        '<li><a href="https://njenga.ai/">Njenga Kariuki (njenga.ai)</a></li>'
        '<li><a href="https://orcid.org/0009-0003-8191-2625">ORCID 0009-0003-8191-2625</a></li>'
        '<li><a href="#appendix-e">Conflict-of-interest &amp; AI disclosure</a></li>'
        '</ul>'
        '</div>'
        '</div>'
        '<div class="pp-foot-base">'
        f'<span>Code under MIT; open data and text under CC BY 4.0 · DOI {DOI_ID}</span>'
        '<a href="#top">Back to top ↑</a>'
        '</div>'
        '</div>'
        '</footer>'
    )
    return cite_sec, footer


PROGRESSIVE_JS = """<script>
(function(){
  var btn=document.getElementById('copy-bib-btn');
  var pre=document.getElementById('bibtex-block');
  var st=document.getElementById('copy-status');
  if(btn&&pre&&navigator.clipboard){
    btn.addEventListener('click',function(){
      navigator.clipboard.writeText(pre.textContent).then(function(){
        btn.textContent='Copied BibTeX';
        if(st) st.textContent='BibTeX citation copied to clipboard.';
        setTimeout(function(){btn.textContent='Copy BibTeX';},2200);
      });
    });
  }
  var mj=document.getElementById('pp-mjump');
  if(mj){
    mj.querySelectorAll('a').forEach(function(a){
      a.addEventListener('click',function(){mj.removeAttribute('open');});
    });
  }
  if('IntersectionObserver' in window){
    var links=Array.prototype.slice.call(document.querySelectorAll('.rail-list a[href^="#"]'));
    var byId={};
    links.forEach(function(a){byId[a.getAttribute('href').slice(1)]=a;});
    var targets=Object.keys(byId).map(function(id){return document.getElementById(id);}).filter(Boolean);
    var active=null;
    var obs=new IntersectionObserver(function(entries){
      entries.forEach(function(e){
        if(e.isIntersecting){
          if(active) active.removeAttribute('aria-current');
          active=byId[e.target.id];
          if(active) active.setAttribute('aria-current','location');
        }
      });
    },{rootMargin:'-8% 0px -78% 0px',threshold:0});
    targets.forEach(function(el){obs.observe(el);});
  }
})();
</script>"""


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

    def _fsub(m: re.Match[str]) -> str:
        k = m.group(1)
        n = nums[k]
        fig_html = paper_figs.PAPER_FIGS[k](D, n, caps[n])
        if n == 4:
            fig_html = crossref(fig_html, sec_map, exclude_id="fig-4")
        return fig_html

    body_html = re.sub(r"<p>\[\[FIG:([a-z_0-9]+)\]\]</p>", _fsub, body_html)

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
    table_id_by_key = {
        "t1": "table-1",
        "t2": "table-4",
        "examples": "table-2",
        "audit": "table-3",
        "speech": "table-5",
        "study": "table-6",
        "spec": "table-7",
        "sens": "table-a1",
        "ledger": "table-c1",
        "names": "table-d1",
    }
    used = set()

    def _tsub(m: re.Match[str]) -> str:
        k = m.group(1)
        used.add(k)
        raw_t = tables_built[k][0]
        tid = table_id_by_key[k]
        # Cross-reference tbody and pt-note ONLY — never <figcaption> and never self-link tid!
        m_cap = re.search(r"(<figcaption[^>]*>.*?</figcaption>)", raw_t, flags=re.S)
        cap_html = m_cap.group(1) if m_cap else ""
        rest = raw_t.replace(cap_html, "__CAP_PLACEHOLDER__", 1)
        rest = crossref(rest, sec_map, exclude_id=tid)
        return rest.replace("__CAP_PLACEHOLDER__", cap_html, 1)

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
    body_html = add_cite_ids_and_backlinks(body_html)

    toc = []
    for hm in re.finditer(r'<h2[^>]*id="([^"]+)"[^>]*>(.*?)</h2>', body_html, flags=re.S):
        sid, inner = hm.group(1), hm.group(2)
        nm = re.search(r'<span class="header-section-number">([^<]+)</span>\s*(.*)', inner, flags=re.S)
        toc.append((nm.group(1) if nm else "", sid, re.sub(r"<[^>]+>", "", nm.group(2) if nm else inner)))
    toc_items = []
    for n, sid, t in toc:
        if n:
            badge, label_t = E(n), E(t)
        elif sid.startswith("appendix-"):
            badge = sid.split("-", 1)[1].upper()
            label_t = E(re.sub(r"^Appendix [A-E]\.\s*", "", t))
        elif sid == "references":
            badge, label_t = "Ref", "References (29)"
        else:
            badge, label_t = "—", E(t)
        toc_items.append(f'<li><a href="#{sid}"><span class="tn">{badge}</span><span>{label_t}</span></a></li>')
    toc_html = "".join(toc_items)

    abs_plain = re.sub(r"<[^>]+>", "", abstract).strip()
    words = md_render.count_words(md)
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
                "headline": OG_TITLE_SHORT,
                "name": f"{TITLE}: {SUBTITLE}",
                "alternativeHeadline": SUBTITLE,
                "version": VERSION,
                "description": PAPER_META_DESC,
                "abstract": abs_plain,
                "numberOfPages": DEFAULT_PAGE_COUNT,
                "wordCount": words,
                "image": OG_IMAGE,
                "dateCreated": DATE_PUBLISHED,
                "datePublished": DATE_MODIFIED,
                "dateModified": DATE_MODIFIED,
                "inLanguage": "en",
                "isAccessibleForFree": True,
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
                "url": PAPER_URL,
                "mainEntityOfPage": PAPER_URL,
                "sameAs": [DOI_URL],
                "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": DOI_ID},
                "encoding": {
                    "@type": "MediaObject",
                    "encodingFormat": "application/pdf",
                    "contentUrl": PDF_URL,
                    "name": f"{TITLE} (Working Paper v{VERSION}, {DEFAULT_PAGE_COUNT} pp. A4 PDF)",
                },
                "hasPart": {"@id": f"{PAPER_URL}#dataset"},
                "subjectOf": {"@type": "Article", "url": ESSAY_URL, "name": f"Companion essay: {ESSAY_TITLE}"},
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
                "description": (
                    "Open code, 54 open multi-turn text tasks, 45 open outbound SMS notices, "
                    "8,172 valid language-audit reader ratings (8,472 logged rows including 300 API/parse errors) "
                    "across 29 models and 13 adaptation configs, 10-language speech recognition WER/NER tables "
                    "on 956 recordings, and reinforcement-learning and prompt-optimization adaptation scripts."
                ),
                "version": VERSION,
                "url": REPO_URL,
                "sameAs": [HF_URL, DOI_URL],
                "distribution": [
                    {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": HF_URL, "name": "Hugging Face dataset (Croissant)"},
                    {"@type": "DataDownload", "encodingFormat": "application/zip", "contentUrl": DOI_URL, "name": f"Zenodo archive (DOI {DOI_ID})"},
                    {"@type": "DataDownload", "encodingFormat": "text/plain", "contentUrl": REPO_URL, "name": "GitHub replication repository"},
                ],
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
                    {"@type": "ListItem", "position": 1, "name": "AfriVal", "item": f"{AFRIVAL_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": ESSAY_TITLE, "item": ESSAY_URL},
                    {"@type": "ListItem", "position": 3, "name": f"Working Paper (v{VERSION})", "item": PAPER_URL},
                ],
            },
        ],
    }, ensure_ascii=False, separators=(",", ":"))

    desktop_rail = _build_desktop_rail()
    mobile_jump = _build_mobile_jump()
    cite_sec, footer_html = _build_cite_and_footer()
    css = (SRC / "paper.css").read_text(encoding="utf-8")
    full_html = f'''<!doctype html>
<html lang="en" id="top">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#FAF9F6">
<meta name="color-scheme" content="light">
<title>{E(TITLE)}: {E(SUBTITLE)} — AfriVal</title>
<meta name="description" content="{E(PAPER_META_DESC)}">
<meta name="author" content="Njenga Kariuki">
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
<link rel="canonical" href="{PAPER_URL}">
<link rel="describedby" type="text/markdown" href="https://njenga.ai/llms.txt">
<link rel="alternate" type="text/markdown" href="{PAPER_URL}index.md" title="Plain markdown working paper">
<link rel="alternate" type="application/pdf" title="Working Paper PDF ({DEFAULT_PAGE_COUNT} pages, A4)" href="{PDF_URL}">
<link rel="me" href="https://orcid.org/0009-0003-8191-2625">
<link rel="me" href="https://scholar.google.com/citations?user=v-VqXH0AAAAJ">
<link rel="me" href="https://www.wikidata.org/wiki/Q142243592">
<link rel="me" href="https://github.com/njenga-kariuki">
<meta property="og:type" content="article">
<meta property="og:locale" content="en_US">
<meta property="og:url" content="{PAPER_URL}">
<meta property="og:site_name" content="AfriVal · Njenga Kariuki">
<meta property="og:title" content="{E(OG_TITLE_SHORT)}">
<meta property="og:description" content="{E(PAPER_META_DESC)}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{E(OG_IMG_ALT)}">
<meta property="article:published_time" content="{DATE_PUBLISHED}">
<meta property="article:modified_time" content="{DATE_MODIFIED}">
<meta property="article:author" content="https://njenga.ai/">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{E(OG_TITLE_SHORT)}">
<meta name="twitter:description" content="{E(PAPER_META_DESC)}">
<meta name="twitter:image" content="{OG_IMAGE}">
<meta name="twitter:image:alt" content="{E(OG_IMG_ALT)}">
<meta name="citation_title" content="{E(TITLE)}: {E(SUBTITLE)}">
<meta name="citation_author" content="Kariuki, Njenga">
<meta name="citation_author_orcid" content="0009-0003-8191-2625">
<meta name="citation_technical_report_institution" content="AfriVal">
<meta name="citation_technical_report_number" content="AfriVal Working Paper v{VERSION}">
<meta name="citation_publication_date" content="{DATE_MODIFIED.replace('-', '/')}">
<meta name="citation_online_date" content="{DATE_PUBLISHED.replace('-', '/')}">
<meta name="citation_doi" content="{DOI_ID}">
<meta name="citation_public_url" content="{PAPER_URL}">
<meta name="citation_fulltext_html_url" content="{PAPER_URL}">
<meta name="citation_pdf_url" content="{PDF_URL}">
<meta name="citation_firstpage" content="1">
<meta name="citation_lastpage" content="{DEFAULT_PAGE_COUNT}">
<meta name="citation_language" content="en">
<meta name="citation_keywords" content="{E('; '.join(paper_keywords))}">
<meta name="citation_abstract" content="{E(abs_plain)}">
<meta name="DC.title" content="{E(TITLE)}: {E(SUBTITLE)}">
<meta name="DC.creator" content="Kariuki, Njenga">
<meta name="DC.date" content="{DATE_MODIFIED}">
<meta name="DC.identifier" content="doi:{DOI_ID}">
<link rel="icon" href="../../../favicon.svg" type="image/svg+xml">
<link rel="icon" href="../../../favicon-32.png" sizes="32x32" type="image/png">
<script type="application/ld+json">{paper_ld}</script>
<style>
{css}
</style>
</head>
<body>
<a class="skip-link" href="#main-content">Skip to main content</a>
<header class="pp-top">
<div class="pp-top-inner">
  <a class="pp-top-brand" href="{AFRIVAL_URL}" aria-label="Back to AfriVal home (afrival.ai)"><span class="pp-top-back" aria-hidden="true">←</span>{DATUM_SVG}<span class="pp-top-word">AfriVal</span><span class="pp-top-domain">afrival.ai</span></a>
  <nav class="pp-top-actions" aria-label="Document actions">
    <a class="pp-top-link pp-top-essay-desk" href="{ESSAY_URL}">Companion essay</a>
    <a class="pp-top-link pp-top-cite-mob" href="#cite">Cite</a>
    {mobile_jump}
    <a class="pp-top-pdf" href="{PDF_URL}"><span class="pdf-dl-word">Download </span>{page_count_placeholder} <span class="pdf-pp">({DEFAULT_PAGE_COUNT} pp.)</span></a>
  </nav>
</div>
</header>
<div class="pp-shell">
{desktop_rail}
<main id="main-content" class="pp-content">
<header class="pp-head">
<div class="pp-kicker screen-only"><span class="k-item">Technical Working Paper (v{VERSION})</span><span class="k-dot" aria-hidden="true"></span><span class="k-item">{DATE_LONG}</span><span class="k-dot" aria-hidden="true"></span><span class="k-item">{DEFAULT_PAGE_COUNT} pages</span></div>
<div class="pp-kicker print-only-flex"><a class="pp-datum" href="{AFRIVAL_URL}">{DATUM_SVG}<span>AfriVal</span></a><span aria-hidden="true">·</span><span>Working paper (v{VERSION})</span><span aria-hidden="true">·</span><span>{DATE_LONG}</span><span aria-hidden="true">·</span><a href="{DOI_URL}">DOI {DOI_ID}</a></div>
<h1 class="pp-title">{E(TITLE)}</h1>
<p class="pp-sub">{E(SUBTITLE)}</p>
<p class="pp-author">Njenga Kariuki</p>
<div class="pp-aff screen-only"><span class="nowrap">Independent</span><span class="nowrap">ORCID <a href="https://orcid.org/0009-0003-8191-2625">0009-0003-8191-2625</a></span><a class="nowrap" href="https://njenga.ai/">njenga.ai</a><a class="nowrap sel" href="mailto:hello@afrival.ai"><!--email_off-->hello@afrival.ai<!--/email_off--></a></div>
<p class="pp-aff print-only">Independent · <a href="{AFRIVAL_URL}">afrival.ai</a> · <a href="https://njenga.ai/">njenga.ai</a> · ORCID <a href="https://orcid.org/0009-0003-8191-2625">0009-0003-8191-2625</a> · <span class="sel"><!--email_off-->njenga@alumni.stanford.edu<!--/email_off--></span> · <span class="sel"><!--email_off-->hello@afrival.ai<!--/email_off--></span></p>
<div class="pp-record screen-only">
  <div class="pp-record-row"><span class="pp-record-lbl">Archive &amp; code:</span><a class="pp-record-item" href="{DOI_URL}">DOI {DOI_ID}</a><a class="pp-record-item" href="{REPO_URL}">GitHub (MIT)</a><a class="pp-record-item" href="{HF_URL}">Hugging Face (CC BY 4.0)</a></div>
  <div class="pp-record-row"><span class="pp-record-lbl">Companion:</span><a class="pp-record-item" href="{ESSAY_URL}">Narrative overview essay</a><a class="pp-record-item" href="{PART1_URL}">Part 1: Africa’s Hidden AI Bottleneck</a></div>
</div>
<p class="pp-meta print-only">Companion essay: <a href="{ESSAY_URL}"><i>{E(ESSAY_TITLE)}</i></a>, Part 2 of <a href="{PART1_URL}"><i>Africa’s Hidden AI Bottleneck</i></a>. Archive: <a href="{DOI_URL}">doi.org/{DOI_ID}</a> · <a href="{REPO_URL}">github.com/afrival/afrival-study-2026</a> · <a href="{HF_URL}">huggingface.co/datasets/AfriVal/afrival-study-2026</a>. Code: MIT. Open data &amp; text: CC BY 4.0.</p>
</header>
<section class="pp-abs" id="abstract" aria-labelledby="abs-h"><h2 id="abs-h">Abstract</h2>{abstract}</section>
<nav class="pp-toc" aria-labelledby="toc-h"><h2 id="toc-h" class="pp-toc-k">Contents</h2><ol>{toc_html}</ol></nav>
<article class="pp-body">
{body_html}
</article>
{cite_sec}
</main>
</div>
{footer_html}
{PROGRESSIVE_JS}
</body>
</html>
'''
    verify_anchors(full_html)
    assert 'style="' not in full_html, "Unexpected inline style attribute"
    assert "STILL STANDING" not in full_html, "Uppercase STILL STANDING present"
    assert "matched-effort" not in full_html, "Stale matched-effort present"
    assert not re.search(r'<figcaption[^>]*class="pt-cap"[^>]*><b><a', full_html), "Self-linking table caption"
    assert full_html.count('href="#fig-5"') >= 2, "Missing Fig 5 links"
    assert full_html.count('href="#fig-6"') >= 4, "Missing Fig 6 links"
    assert full_html.count('href="#fig-7"') >= 4, "Missing Fig 7 links"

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
