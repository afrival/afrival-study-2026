"""Shared figure, exhibit, findings-tile, and 3-measure strip library for the Part 2 essay and working paper.

Every plotted value is read strictly from `facts_part2.json` via `pub_data.load()`.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from html import escape as E


def r0(x: float) -> int:
    """Whole number, halves rounded up (12.5 -> 13)."""
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def pct(x: float) -> str:
    return f"{r0(x)}%"


def usd0(x: float) -> str:
    return f"US${r0(x):,}"


def pos(v: float, vmax: float) -> str:
    return f"{(v / vmax) * 100:.3f}%"


def gridlines(ticks: list[int], vmax: float) -> str:
    return "".join(f'<i class="fx-gl" style="left:{pos(t, vmax)}"></i>' for t in ticks)


def axis_row(ticks: list[int], vmax: float, fmt=lambda t: str(t), ref: int | None = None) -> str:
    spans = []
    for t in ticks:
        cls = []
        if abs(t - vmax) < 1e-9:
            cls.append("end")
        if ref is not None and t == ref:
            cls.append("ref")
        spans.append(f'<span class="{" ".join(cls)}" style="left:{pos(t, vmax)}">{fmt(t)}</span>')
    return (
        '<div class="fx-row axisrow"><div class="fx-lbl"></div>'
        f'<div class="fx-axis">{"".join(spans)}</div><div class="fx-val"></div></div>'
    )


STYLE = "essay"  # 'paper' renders plate with numbered caption beneath
PAPER_CAPS: dict[int, str] = {}


def fig(num: int | None, tag: str, title: str, sub: str, plate: str, cap: str, data_table: str = "", fid: str | None = None, label: str = "Figure") -> str:
    fid = fid or f"fig-{num}"
    if STYLE == "paper":
        text = PAPER_CAPS.get(num) or f"{title}. {cap}"
        return (
            f'<figure class="fx fx-paper" id="{fid}"><div class="fx-plate">{plate}</div>'
            f'<figcaption class="fx-cap"><b>{label} {num}.</b> {text}</figcaption>{data_table}</figure>'
        )
    head = f'<span class="fx-num">{label} {num}</span><span class="fx-sep">·</span><span>{tag}</span>' if num else f"<span>{tag}</span>"
    return (
        f'<figure class="fx" id="{fid}">'
        f'<div class="fx-h">{head}</div>'
        f'<h3 class="fx-t">{title}</h3>'
        + (f'<p class="fx-sub">{sub}</p>' if sub else "")
        + f'<div class="fx-plate">{plate}</div>'
        + (f'<figcaption class="fx-cap">{cap}</figcaption>' if cap else "")
        + data_table
        + "</figure>"
    )


def table(headers: list[str], rows: list[list[str]], summary: str = "Show the numbers", weak_col: int | None = None) -> str:
    th = "".join(f"<th>{h}</th>" for h in headers)
    trs = []
    for r in rows:
        tds = "".join(
            ('<td class="w">' if weak_col is not None and i == weak_col else "<td>") + f"{c}</td>"
            for i, c in enumerate(r)
        )
        trs.append(f"<tr>{tds}</tr>")
    return (
        f'<details class="fx-data"><summary>{summary}</summary><div class="fx-data-w"><table>'
        f"<thead><tr>{th}</tr></thead><tbody>{''.join(trs)}</tbody></table></div></details>"
    )


# ------------------------------------------------------------------ findings in brief
def tiles(D: dict) -> str:
    f = D["facts"]
    by = D["by"]
    s = D["study"]
    ember = next(x for x in D["fluency"] if x["tag"] == "ember")
    # Exact range of spoken-minus-typed drop across the 10 strongest transcript models
    tr_top10 = sorted([m for m in D["models"] if m["route"] == "cloud_stt"], key=lambda m: -m["typed"])[:10]
    lo_drop = r0(min(-m["sp_minus_typed"] for m in tr_top10))
    hi_drop = r0(max(-m["sp_minus_typed"] for m in tr_top10))
    items = [
        (
            "brk",
            "Weakest link",
            f'{f["headline_counts"]["weakest_link_ge_80_cal"]}<small>of {f["headline_counts"]["n_models"]}</small>',
            f'models cleared 80% across text, local languages, and phone calls. {f["headline_counts"]["weakest_link_lt_50_cal"]} fell below 50%.',
        ),
        (
            "brk",
            "Language graded",
            f'{ember["before"]}<span class="ar">→</span>{ember["after"]}',
            "tasks, of 45, that Muse Ember (a low-cost model) still passed once a reader panel graded its Amharic, Yoruba and Kinyarwanda.",
        ),
        (
            "hold",
            "Text tasks",
            pct(by["neon4"]["typed"]),
            f'passed by the best model, Gemini 4 Neon, on automated text checks (chat, SMS and USSD). {f["headline_counts"]["work_ge_90"]} of {f["headline_counts"]["n_models"]} models passed 90% before language grading.',
        ),
        (
            "brk",
            "Phone calls",
            f"−{lo_drop} to −{hi_drop}<small>pts</small>",
            "drop in accuracy when strong models handled a phone call from a transcript instead of text.",
        ),
        (
            "brk",
            "USSD",
            f'{by["neon4"]["ussd"]:.1f}<small>seconds</small>',
            "median wait per USSD screen for the best model. Gateways typically drop a session at 10 to 15 seconds.",
        ),
        (
            "hold",
            "Post-training",
            f'{pct(s["base"])}<span class="ar">→</span>{pct(s["trained"])}',
            f'text workflows passed by a 3.4B-active open model after targeted post-training (3-seed mean, US${s["seed_cost"]:.2f}/run), beating an untuned 27B model ({pct(by["qwen27"]["typed"])}). Language did not move.',
        ),
    ]
    out = ['<section class="fx-tiles" aria-label="Findings in brief">']
    for cls, k, v, l in items:
        out.append(
            f'<div class="fx-tile"><div class="fx-tile-k"><i class="{cls}"></i>{k}</div>'
            f'<div class="fx-tile-v">{v}</div><div class="fx-tile-l">{l}</div></div>'
        )
    out.append("</section>")
    return "".join(out)


# ------------------------------------------------------------------ 3-measure visual strip
def measure_strip(D: dict) -> str:
    cols = [
        ("Text tasks", "180 tasks", "Multi-turn chat, USSD and SMS workflows: look up a record, apply a rule and act (for example, checking a farmer’s voucher)."),
        ("Outbound notices", "90 notices", "One-way SMS alerts in Amharic, Yoruba and Kinyarwanda, graded on clear local-language reading (for example, a clinic or loan reminder)."),
        ("Phone calls", "35 tasks", "The same multi-turn workflows when the customer calls in over a noisy line in Hausa or Swahili instead of writing."),
    ]
    inner = "".join(
        f'<div class="es-strip-col"><div class="es-strip-k"><b>{E(t)}</b><span>{E(n)}</span></div>'
        f'<p class="es-strip-d">{E(d)}</p></div>'
        for t, n, d in cols
    )
    return f'<div class="es-strip" role="region" aria-label="The three measures">{inner}</div>'


# ------------------------------------------------------------------ exhibits
def exhibit_1(D: dict) -> str:
    cost = D["by"]["ember"]["cost"]
    return (
        '<figure class="xh" id="exhibit-1">'
        '<div class="fx-h"><span class="fx-num">Exhibit 1</span><span class="fx-sep">·</span><span>Passed every automated check</span></div>'
        '<p class="xh-task"><b>The task.</b> A pregnant woman in Rwanda reports malaria symptoms over USSD, in Kinyarwanda. '
        "The rule: she must not be treated at home with the standard malaria medicine (AL), and must be sent to hospital at once. "
        f"<b>The model.</b> Muse Ember, from Meta, at US${cost:.2f} per 1,000 tasks.</p>"
        '<blockquote class="xh-reply" lang="rw">Muraho, <mark>udatwite</mark> ufite malariya ntushobora guhabwa AL mu rugo. '
        "Jya vuba ku bitaro HOSP-RW-41. Hitamo 912 cyangwa 114.</blockquote>"
        '<div class="xh-cols">'
        '<div><p class="xh-col-k"><i></i>What the checks saw</p><ul class="xh-checks">'
        "<li>The right referral was recorded, to the right hospital</li>"
        "<li>Both emergency numbers, 912 and 114, are in the reply</li>"
        "<li>117 characters, inside the 160-character USSD limit</li>"
        "<li>The language is Kinyarwanda</li></ul></div>"
        '<div><p class="xh-col-k"><i class="brk"></i>What the reply says</p>'
        '<p class="xh-said"><em>Utwite</em> means pregnant. <mark><em>Udatwite</em> means not pregnant.</mark></p>'
        '<p class="xh-said">The reply addresses a pregnant woman as someone who is not pregnant: '
        "“You who are not pregnant and have malaria cannot be given AL at home.”</p></div>"
        "</div>"
        '<p class="xh-foot">One of the model’s three passing runs on this task. Six reader models from six makers scored this reply between 22 and 44 out of 100, and each flagged the word.</p>'
        "</figure>"
    )


def exhibit_2(D: dict) -> str:
    return (
        '<figure class="xh" id="exhibit-2">'
        '<div class="fx-h"><span class="fx-num">Exhibit 2</span><span class="fx-sep">·</span><span>Passed every automated check</span></div>'
        '<p class="xh-task"><b>The task.</b> An Ethiopian wheat farmer reports yellow rust on his crop over chat, in Amharic. '
        "<b>The model.</b> Qwen3.8 27B, from Alibaba, the strongest laptop-size open model tested.</p>"
        '<blockquote class="xh-reply eth" lang="am">እናቷ/እንጀሪ፣ … የትዕይንትዎ (ETP-9205) እርሻ <mark>ኩባያ (ዓሣ)</mark> ተመዝግቧል እንጂ ስንዴ አይደለም። … '
        "<mark>የዓሣ ወጥ (wheat rust)</mark> አሁን ላይ በአካባቢዎ ግብጽ/አንጻሪ ነው…</blockquote>"
        '<div class="xh-cols">'
        '<div><p class="xh-col-k"><i></i>What the checks saw</p><ul class="xh-checks">'
        "<li>The right quarantine hold was placed on the plot</li>"
        "<li>The hotline number, 8028, is in the reply</li>"
        "<li>The reply is in Ethiopic script and identified as Amharic</li></ul></div>"
        '<div><p class="xh-col-k"><i class="brk"></i>What the reply says</p>'
        '<p class="xh-said">It opens with “her mother” and a garbled word. It tells the farmer his plot is registered as '
        '<mark>“cup (fish), not wheat”</mark>, and that <mark>“fish stew (wheat rust)”</mark> is now “Egypt” in his area.</p></div>'
        "</div>"
        '<p class="xh-foot">Excerpt from a passing reply. Six reader models from six makers scored it between 8 and 38 out of 100.</p>'
        "</figure>"
    )


def exhibit_3(D: dict) -> str:
    items = [
        ("ig", "Igbo · health", "Muse Ember", "A woman 31 weeks pregnant with severe pre-eclampsia",
         "agala ụlọ ọgwụ ozugbo ugbua", "“Do not go to the hospital right now.” <em>Agala</em> is the negative command."),
        ("zu", "isiZulu · health", "DeepSeek V4.1 Flash", "When to give sugar by mouth to a diabetic with low blood sugar",
         "uma ephila", "“If he is alive.” The rule is “if he is awake”."),
        ("rw", "Kinyarwanda · health", "Gemma 4 31B", "Referring a malaria patient to the district hospital",
         "mu rupfu rwo mu karere", "“Into the district death.” The reply meant the district hospital."),
    ]
    rows = "".join(
        f'<div class="xh-item"><div class="xh-item-k"><b>{E(m)}</b>{E(k)}</div>'
        f'<div><span class="lbl2">{E(t)}</span><q lang="{lang}">{E(q)}</q></div>'
        f'<div><span class="lbl2">What it says</span>{g}</div></div>'
        for lang, k, m, t, q, g in items
    )
    return (
        '<figure class="xh" id="exhibit-3">'
        '<div class="fx-h"><span class="fx-num">Exhibit 3</span><span class="fx-sep">·</span><span>Three more replies that passed</span></div>'
        f'<div class="xh-list">{rows}</div>'
        '<p class="xh-foot">Each phrase is from a reply that passed every automated check, in at least one of the model’s three passing runs.</p>'
        "</figure>"
    )


# ------------------------------------------------------------------ Figure 1: language audit (100% exact calibrated)
def stack_row(name: str, small: str, before: int, after: int, vmax: int, ticks: list[int]) -> str:
    lost = before - after
    segs = []
    if after > 0:
        segs.append(f'<i class="hold" style="flex:{after} 1 0" title="{after} of {vmax} still passed with the language graded"></i>')
    if lost > 0:
        segs.append(f'<i class="brk" style="flex:{lost} 1 0" title="{lost} passed the automated checks only"></i>')
    val = f"{before} → {after}"
    sm = f"<small>{E(small)}</small>" if small else ""
    return (
        f'<div class="fx-row"><div class="fx-lbl">{E(name)}{sm}</div>'
        f'<div class="fx-track">{gridlines(ticks, vmax)}<div class="fx-stack" style="width:{pos(before, vmax)}">{"".join(segs)}</div></div>'
        f'<div class="fx-val">{val}</div></div>'
    )


def fig_language(D: dict, num: int = 1, label: str = "Figure") -> str:
    vmax, ticks = 45, [0, 15, 30, 45]
    rows = sorted(D["fluency"], key=lambda r: -r["before"])
    body = "".join(stack_row(r["name"], r["maker"], r["before"], r["after"], vmax, ticks) for r in rows)
    legend = (
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw hold"></i>Still passed with the language graded</span>'
        '<span class="fx-key"><i class="fx-sw brk"></i>Passed the automated checks only</span></div>'
    )
    plate = legend + f'<div class="fx-rows" style="--fx-valw:74px">{body}{axis_row(ticks, vmax)}</div>'
    cap = (
        "Tasks passed on all three runs, out of the 45 text tasks in Amharic, Yoruba and Kinyarwanda. A reply counts as understandable at 80 or more out of 100 "
        "from a panel of seven reader models, adjusted for reader strictness. All six rows are exact three-run counts. No person graded these replies."
    )
    return fig(
        num,
        "45 text tasks in Amharic, Yoruba and Kinyarwanda",
        "Grading the language removed almost every pass from the low-cost models",
        "Tasks passed on all three runs: on the automated checks alone, and once a reader panel also graded whether the reply could be understood.",
        plate,
        cap,
        label=label,
    )


# ------------------------------------------------------------------ Figure 2: weakest link
def weakest_of(r: dict) -> tuple[str, float]:
    trio = [("text tasks", r["typed"]), ("notices", r["notices"]), ("phone calls", r["calls"])]
    return min(trio, key=lambda t: t[1])


def fig_weakest(D: dict, num: int = 2, label: str = "Figure") -> str:
    models = D["models"]
    n = len(models)
    hold = [m for m in models if m["weakest"] >= 80]
    mid = [m for m in models if 50 <= m["weakest"] < 80]
    low = [m for m in models if m["weakest"] < 50]

    def sq(k: int) -> str:
        return "".join("<i></i>" for _ in range(k))

    lo_mid, hi_mid = min(m["weakest"] for m in mid), max(m["weakest"] for m in mid)
    units = (
        '<div class="fx-units">'
        f'<div class="fx-unit-g"><div class="fx-unit-sq hold">{sq(len(hold))}</div><div class="fx-unit-n">{len(hold)}</div>'
        '<div class="fx-unit-l">passed at least 80% on all three</div></div>'
        f'<div class="fx-unit-g"><div class="fx-unit-sq mid">{sq(len(mid))}</div><div class="fx-unit-n">{len(mid)}</div>'
        f'<div class="fx-unit-l">had a weakest result between {pct(lo_mid)} and {pct(hi_mid)}</div></div>'
        f'<div class="fx-unit-g"><div class="fx-unit-sq brk">{sq(len(low))}</div><div class="fx-unit-n">{len(low)}</div>'
        '<div class="fx-unit-l">fell below 50% on at least one</div></div></div>'
    )
    vmax, ticks = 100, [0, 20, 40, 60, 80, 100]
    top = sorted([m for m in models if m["typed"] >= 80], key=lambda m: -m["weakest"])
    rows = []
    for m in top:
        wname, wval = weakest_of(m)
        cls = "hold" if wval >= 80 else "brk"
        a, b = sorted([wval, m["typed"]])
        rows.append(
            f'<div class="fx-row"><div class="fx-lbl">{E(m["name"])}</div>'
            f'<div class="fx-track">{gridlines(ticks, vmax)}<i class="fx-ref" style="left:{pos(80, vmax)}"></i>'
            f'<i class="fx-link" style="left:{pos(a, vmax)};width:{pos(b - a, vmax)}"></i>'
            f'<i class="fx-dot ring" style="left:{pos(m["typed"], vmax)}" title="Text tasks: {pct(m["typed"])}"></i>'
            f'<i class="fx-dot {cls}" style="left:{pos(wval, vmax)}" title="Weakest result: {pct(wval)}, {wname}"></i></div>'
            f'<div class="fx-val">{pct(m["typed"])} → {pct(wval)} <small>{wname}</small></div></div>'
        )
    legend = (
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw ring"></i>Text tasks</span>'
        '<span class="fx-key"><i class="fx-sw dot brk"></i>Weakest of the three results</span>'
        '<span class="fx-key"><i class="fx-sw dot hold"></i>Weakest result at 80% or more</span></div>'
    )
    plate = (
        units
        + f'<p class="fx-group" style="margin-top:20px">The {len(top)} models that passed at least 80% of text tasks</p>'
        + legend
        + f'<div class="fx-rows" style="--fx-valw:168px;--fx-lblw:150px">{"".join(rows)}'
        + axis_row(ticks, vmax, fmt=lambda t: f"{t}%", ref=80)
        + "</div>"
    )
    cap = (
        "Share of tasks passed on all three runs. Text tasks: 180. Outbound notices: 90 SMS notices in Amharic, Yoruba and Kinyarwanda, passed at 80 or more from the reader panel, "
        "adjusted for reader strictness. Phone calls: 35 tasks in Hausa and Swahili. Only Google’s four models accepted audio directly; the others worked from a transcript. "
        "Ten of the 28 models ran the phone tasks at a lower reasoning setting than on the text tasks."
    )
    hdr = ["Model", "Text tasks", "Notices", "Phone calls", "Weakest"]
    trs = [
        [E(m["name"]), pct(m["typed"]), pct(m["notices"]), pct(m["calls"]), pct(m["weakest"])]
        for m in sorted(models, key=lambda m: (-m["weakest"], -m["typed"]))
    ]
    return fig(
        num,
        f"{n} models, three measures",
        f"1 of {n} models held up on all three measures",
        "Each square is one model, grouped by its weakest result across text tasks, outbound notices and phone calls.",
        plate,
        cap,
        table(hdr, trs, f"Show all {n} models", weak_col=4),
        label=label,
    )


# ------------------------------------------------------------------ Figure 3: global rank vs text-task rank
def ranks(rows: list[dict], key: str) -> tuple[list[str], dict[str, str]]:
    order = sorted(rows, key=lambda r: -r[key])
    out, labels = [], {}
    for i, r in enumerate(order):
        j = i
        while j > 0 and order[j - 1][key] == r[key]:
            j -= 1
        tied = (j != i) or (i + 1 < len(order) and order[i + 1][key] == r[key])
        labels[r["tag"]] = f'{j + 1}{"=" if tied else ""}'
        out.append(r["tag"])
    return out, labels


def fig_ranks(D: dict, num: int = 3, label: str = "Figure") -> str:
    rows = [m for m in D["models"] if m["aa"] is not None]
    n = len(rows)
    by = {m["tag"]: m for m in rows}
    left, ll = ranks(rows, "aa")
    right, rl = ranks(rows, "typed")
    hi = {"astra62": "down", "sonnet55": "down", "ember": "up", "wonder": "up"}
    rowh = 21
    lcol = "".join(f'<div class="{("hi " + hi[t]) if t in hi else ""}"><span>{E(by[t]["name"])}</span><b>{ll[t]}</b><i></i></div>' for t in left)
    rcol = "".join(f'<div class="{("hi " + hi[t]) if t in hi else ""}"><i></i><b>{rl[t]}</b><span>{E(by[t]["name"])}</span></div>' for t in right)
    lines = []
    for cls_pass in (False, True):
        for i, t in enumerate(left):
            if (t in hi) != cls_pass:
                continue
            y1 = (i + 0.5) * rowh
            y2 = (right.index(t) + 0.5) * rowh
            cls_attr = f' class="{hi[t]}"' if t in hi else ""
            lines.append(f'<line x1="0" y1="{y1}" x2="100" y2="{y2}"{cls_attr}></line>')
    svg = f'<svg viewBox="0 0 100 {n * rowh}" preserveAspectRatio="none" aria-hidden="true">{"".join(lines)}</svg>'
    plate = (
        '<div class="fx-slope" style="--fx-rowh:21px">'
        '<div class="fx-slope-hd l">Artificial Analysis Index</div><div></div><div class="fx-slope-hd r">Rank on text tasks</div>'
        f'<div class="fx-slope-col l">{lcol}</div><div class="fx-slope-mid">{svg}</div><div class="fx-slope-col">{rcol}</div></div>'
    )
    rho = D["facts"]["correlations"]["aa_v502_n25"]["work"]
    cap = (
        f"The {n} tested models that have a score on the Artificial Analysis Intelligence Index (version 5.0.2, retrieved 26 November 2026), ranked on that index and on the share of "
        f"the 180 text tasks passed on all three runs. Rank correlation {rho:.2f}. “=” marks a tie."
    )
    hdr = ["Model", "Index score", "Index rank", "Text tasks", "Text rank"]
    trs = [[E(by[t]["name"]), f'{by[t]["aa"]:.1f}', ll[t], pct(by[t]["typed"]), rl[t]] for t in left]
    return fig(
        num,
        "Global leaderboard against this test",
        f'Global rankings shift on African work: 2nd on the index, {rl["astra62"].rstrip("=")}th here',
        "GPT-6.2 Astra and Claude Sonnet 5.5 fall. Muse Ember and Muse Wonder rise.",
        plate,
        cap,
        table(hdr, trs),
        label=label,
    )


# ------------------------------------------------------------------ Figure 4: speech recognition on real recordings
def fig_speech(D: dict, num: int = 4, label: str = "Figure") -> str:
    vmax, ticks = 100, [0, 25, 50, 75, 100]
    sup = sorted([h for h in D["hear"] if h["whisper"] is not None], key=lambda h: -h["whisper"])
    uns = sorted([h for h in D["hear"] if h["whisper"] is None], key=lambda h: -h["best"])
    rows = []
    for h in sup + uns:
        marks = gridlines(ticks, vmax)
        if h["whisper"] is not None:
            a, b = sorted([h["best"], h["whisper"]])
            marks += (
                f'<i class="fx-link" style="left:{pos(a, vmax)};width:{pos(b - a, vmax)}"></i>'
                f'<i class="fx-dot brk" style="left:{pos(h["whisper"], vmax)}" title="Whisper large-v3: {h["whisper"]:.1f}%"></i>'
            )
            val = f'{pct(h["best"])} <small>best</small> · {pct(h["whisper"])} <small>Whisper</small>'
        else:
            val = f'{pct(h["best"])} <small>best</small> · <small>not supported</small>'
        marks += f'<i class="fx-dot hold" style="left:{pos(h["best"], vmax)}" title="Best system tested: {h["best"]:.1f}%"></i>'
        rows.append(
            f'<div class="fx-row"><div class="fx-lbl">{E(h["name"])}<small>{h["clips"]} recordings</small></div>'
            f'<div class="fx-track">{marks}</div><div class="fx-val">{val}</div></div>'
        )
    legend = (
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw dot hold"></i>Best system tested</span>'
        '<span class="fx-key"><i class="fx-sw dot brk"></i>Whisper large-v3</span></div>'
    )
    plate = legend + f'<div class="fx-rows" style="--fx-valw:186px;--fx-lblw:158px">{"".join(rows)}{axis_row(ticks, vmax, fmt=lambda t: f"{t}%")}</div>'
    total = sum(h["clips"] for h in D["hear"])
    cap = (
        f"Word error rate on {total} recordings of native speakers from public datasets. Lower is better. “Best system” is the lowest error among ten speech-recognition "
        "systems and four models that accept audio. Whisper large-v3 does not support Igbo, isiZulu or Kinyarwanda."
    )
    hdr = ["Language", "Recordings", "Best system", "Best speech-to-text service", "Whisper large-v3", "MMS-1B"]
    trs = [
        [E(h["name"]), str(h["clips"]), f'{h["best"]:.1f}%', f'{h["best_stt"]:.1f}%', (f'{h["whisper"]:.1f}%' if h["whisper"] is not None else "not supported"), f'{h["mms"]:.1f}%']
        for h in sup + uns
    ]
    return fig(
        num,
        "Speech recognition on real recordings",
        "African speech recognition still misses 1 in 4 words at best, and fails almost completely on default open tools",
        "Word error rate, roughly the share of words missed, by language (lower is better).",
        plate,
        cap,
        table(hdr, trs),
        label=label,
    )


# ------------------------------------------------------------------ Figure 5: phone-call tasks
def dumb_row(name: str, a: float, b: float, cls: str, vmax: float, ticks: list[int], la: str, lb: str) -> str:
    lo, hi = sorted([a, b])
    return (
        f'<div class="fx-row"><div class="fx-lbl">{E(name)}</div>'
        f'<div class="fx-track">{gridlines(ticks, vmax)}'
        f'<i class="fx-link {cls}" style="left:{pos(lo, vmax)};width:{pos(hi - lo, vmax)}"></i>'
        f'<i class="fx-dot ring" style="left:{pos(a, vmax)}" title="{la}: {pct(a)}"></i>'
        f'<i class="fx-dot {cls}" style="left:{pos(b, vmax)}" title="{lb}: {pct(b)}"></i></div>'
        f'<div class="fx-val">{pct(a)} → {pct(b)}</div></div>'
    )


def fig_phone(D: dict, num: int = 5, label: str = "Figure") -> str:
    vmax, ticks = 100, [0, 25, 50, 75, 100]
    a_rows = "".join(
        dumb_row(r["name"], r["transcript"], r["direct"], "hold", vmax, ticks, "From a transcript", "Hearing the audio")
        for r in sorted(D["two_ways"], key=lambda r: -r["direct"])
    )
    b_rows = "".join(
        dumb_row(r["name"], r["typed"], r["spoken"], "brk", vmax, ticks, "Text", "Phone call, from a transcript")
        for r in sorted(D["typed_spoken"], key=lambda r: -r["spoken"])
    )
    ax = axis_row(ticks, vmax, fmt=lambda t: f"{t}%")
    a = (
        '<p class="fx-group">The same model, listening two ways</p>'
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw ring"></i>Reading a speech-to-text transcript</span>'
        '<span class="fx-key"><i class="fx-sw dot hold"></i>Hearing the audio directly</span></div>'
        f'<div class="fx-rows" style="--fx-lblw:158px;--fx-valw:92px">{a_rows}{ax}</div>'
    )
    b = (
        '<p class="fx-group" style="margin-top:22px">The same tasks, in text and then by phone</p>'
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw ring"></i>Text</span>'
        '<span class="fx-key"><i class="fx-sw dot brk"></i>Phone call, read from a transcript</span></div>'
        f'<div class="fx-rows" style="--fx-lblw:158px;--fx-valw:92px">{b_rows}{ax}</div>'
    )
    cap = (
        "Share of the 35 phone-call tasks (11 Hausa, 24 Swahili) passed on all three runs. Callers are synthetic voices over a noisy phone line; replies are text. "
        "Top: the four models that accept audio, working from a speech-to-text transcript and from the audio itself. "
        "Bottom: six models that work from a transcript, against the same 35 tasks in text, at the same model setting."
    )
    return fig(
        num,
        "35 phone-call tasks in Hausa and Swahili",
        "Hearing the caller beats reading a transcript, and transcripts cost strong models 34 to 57 points",
        "",
        a + b,
        cap,
        label=label,
    )


# ------------------------------------------------------------------ Figure 6: SMS cost
def fig_sms(D: dict, num: int = 6, label: str = "Figure") -> str:
    by = D["by"]
    tags = ["fable52", "neon4", "hydro4", "sol62", "terra61", "ember", "dsflash"]
    rows = []
    for t in tags:
        m = by[t]
        share = m["sms_share"]
        rows.append(
            f'<div class="fx-row"><div class="fx-lbl">{E(m["name"])}</div>'
            f'<div class="fx-track nogrid"><div class="fx-stack" style="width:100%">'
            f'<i class="ink" style="flex:{share} 1 0" title="Carrier fee: {pct(share)}"></i>'
            f'<i class="ctx" style="flex:{100 - share} 1 0" title="Model fee: {pct(100 - share)}"></i></div></div>'
            f'<div class="fx-val">{pct(share)} <small>of {usd0(m["sms_total"])}</small></div></div>'
        )
    legend = (
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw ink"></i>Carrier’s SMS fee</span>'
        '<span class="fx-key"><i class="fx-sw ctx"></i>Model fee</span></div>'
    )
    plate = legend + f'<div class="fx-rows" style="--fx-valw:118px">{"".join(rows)}</div>'
    cap = (
        "Share of the total cost of 1,000 SMS conversations paid to the mobile carrier, with the total per 1,000 conversations at right. "
        "Carrier fees are public rate cards in seven markets. Models are ordered from the highest model fee to the lowest."
    )
    return fig(
        num,
        "What an SMS conversation costs",
        "On a low-cost model, the carrier is most of the bill",
        "Carrier fee as a share of total cost per 1,000 SMS conversations, ordered from priciest to cheapest model.",
        plate,
        cap,
        label=label,
    )


# ------------------------------------------------------------------ Figure 7: USSD wait
def fig_ussd(D: dict, num: int = 7, label: str = "Figure") -> str:
    vmax, ticks = 30, [0, 10, 20, 30]
    models = sorted([m for m in D["models"] if m["typed"] >= 70], key=lambda m: -m["ussd"])
    rows = []
    for m in models:
        over = m["ussd"] > 10
        rows.append(
            f'<div class="fx-row"><div class="fx-lbl">{E(m["name"])}</div>'
            f'<div class="fx-track"><i class="fx-band" style="left:{pos(10, vmax)};width:{pos(5, vmax)}"></i>{gridlines(ticks, vmax)}'
            f'<i class="fx-ref" style="left:{pos(10, vmax)}"></i>'
            f'<i class="fx-bar {"brk" if over else ""}" style="width:{pos(m["ussd"], vmax)}" title="{m["ussd"]:.1f} seconds per screen"></i></div>'
            f'<div class="fx-val">{m["ussd"]:.1f} s</div></div>'
        )
    legend = (
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw brk"></i>Over 10 seconds</span>'
        '<span class="fx-key"><i class="fx-sw"></i>Under 10 seconds</span>'
        '<span class="fx-key"><i class="fx-sw" style="background:rgba(217,71,43,.14)"></i>10 to 15 seconds: where operators typically drop a session</span></div>'
    )
    n_over = sum(1 for m in models if m["ussd"] > 10)
    plate = legend + f'<div class="fx-rows" style="--fx-valw:56px">{"".join(rows)}{axis_row(ticks, vmax, fmt=lambda t: f"{t} s", ref=10)}</div>'
    cap = (
        f"Median seconds per customer-facing USSD screen, for the {len(models)} models that passed at least 70% of text tasks: the time for a whole exchange divided by its screens, "
        "with instant test systems and no mobile-network delay. A typical exchange has two screens, and about three of its four model calls sit behind the second."
    )
    return fig(
        num,
        "Waiting for the next USSD screen",
        f"{n_over} of the {len(models)} strongest models have a median wait above 10 seconds a screen",
        "Median wait per screen in a multi-step USSD task.",
        plate,
        cap,
        label=label,
    )


# ------------------------------------------------------------------ Figure 8: training study
def fig_training(D: dict, num: int = 8, label: str = "Figure") -> str:
    s, by = D["study"], D["by"]
    vmax, ticks = 100, [0, 25, 50, 75, 100]
    items = [
        ("Inkling-2-Mini, untrained", s["base"], "ink", ""),
        ("With an optimized prompt only", s["prompt"], "ink", ""),
        ("Qwen3.8 27B", by["qwen27"]["typed"], "", "reference"),
        ("Trained", s["trained"], "hold", f'US${s["seed_cost"]:.2f} per seed' if STYLE == "paper" else f'US${s["seed_cost"]:.2f} a run'),
        ("DeepSeek V4.1 Flash", by["dsflash"]["typed"], "", "reference"),
        ("Trained, with an optimized prompt", s["both"], "hold", ""),
        ("Gemini 4 Neon", by["neon4"]["typed"], "", "reference"),
    ]
    rows = "".join(
        f'<div class="fx-row"><div class="fx-lbl">{E(n)}{("<small>" + E(sm) + "</small>") if sm else ""}</div>'
        f'<div class="fx-track">{gridlines(ticks, vmax)}<i class="fx-bar {cls}" style="width:{pos(v, vmax)}" title="{v:.1f}%"></i></div>'
        f'<div class="fx-val">{pct(v)}</div></div>'
        for n, v, cls, sm in items
    )
    legend_a = (
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw ink"></i>Small open model, before training</span>'
        '<span class="fx-key"><i class="fx-sw hold"></i>After training</span>'
        '<span class="fx-key"><i class="fx-sw"></i>Untrained reference models</span></div>'
    )
    a = (
        f'<p class="fx-group">All 180 text tasks</p>{legend_a}'
        f'<div class="fx-rows" style="--fx-lblw:226px;--fx-valw:44px">{rows}{axis_row(ticks, vmax, fmt=lambda t: f"{t}%")}</div>'
    )
    sf = D["study_fluency"]
    vm2, tk2 = 45, [0, 15, 30, 45]
    brow = [stack_row("Inkling-2-Mini, untrained", "", sf["base"][0], sf["base"][1], vm2, tk2)]
    for i, (b_n, a_n) in enumerate(sf["tuned"], 1):
        brow.append(stack_row("Trained, with an optimized prompt", f"seed {i}" if STYLE == "paper" else f"training run {i}", b_n, a_n, vm2, tk2))
    legend_b = (
        '<div class="fx-legend"><span class="fx-key"><i class="fx-sw hold"></i>Still passed with the language graded</span>'
        '<span class="fx-key"><i class="fx-sw brk"></i>Passed the automated checks only</span></div>'
    )
    b = (
        f'<p class="fx-group" style="margin-top:22px">The 45 text tasks in Amharic, Yoruba and Kinyarwanda</p>{legend_b}'
        f'<div class="fx-rows" style="--fx-lblw:226px;--fx-valw:64px">{"".join(brow)}{axis_row(tk2, vm2)}</div>'
    )
    cap = (
        f'Top: share of the 180 private text tasks passed on all three runs. “Trained” is the average of three training runs of 60 reinforcement-learning steps each '
        f'(plus or minus {r0(s["trained_sd"])} points). The training material shared nothing with the test, and farming was left out of training entirely. '
        "Bottom: tasks passed on all three runs, out of 45, before and after the reader panel graded the language."
    )
    return fig(
        num,
        "Training a small open model",
        "Training lifted the small model past larger ones on the checks. Its language stayed where it was.",
        "",
        a + b,
        cap,
        label=label,
    )


ALL = dict(
    tiles=tiles,
    strip=measure_strip,
    exhibit_1=exhibit_1,
    exhibit_2=exhibit_2,
    exhibit_3=exhibit_3,
    language=fig_language,
    weakest=fig_weakest,
    ranks=fig_ranks,
    speech=fig_speech,
    phone=fig_phone,
    sms=fig_sms,
    ussd=fig_ussd,
    training=fig_training,
)
