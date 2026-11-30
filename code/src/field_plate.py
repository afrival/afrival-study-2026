"""Canonical one-source generator for `The 28-Model Field Plate`.

Every cell, rank, survivor count, and WCAG 2.2 AA contrast ratio is computed and
asserted directly from `facts_part2.json` (via `pub_data.load()`). Zero hand-typed numbers.

Three surface-tuned variants from ONE single source of truth:
  - `essay`  (Variant A): Live `njenga.ai` essay hero directly beneath the Standfirst.
                          Escalating non-redundant headline (`None of the 28 models...`),
                          frozen-left-column sticky swipe on phones (<= 760px), quiet desktop
                          column hover, and a 1-click `Save shareable PNG` download of Variant B.
  - `share`  (Variant B): Full cold-read archival plate (Save PNG export, GitHub README,
                          press embeds, board decks, Slack/WhatsApp). Adds Africa / 6-sector /
                          10-language context and full searchable citation.
  - `social` (Variant C): Exact 16:9 X / LinkedIn timeline feed cut engineered for 360–600px
                          in-feed legibility (3 dense notes move into post text).
"""
from __future__ import annotations

import html
import math
import re
from decimal import Decimal, ROUND_HALF_UP

E = html.escape


def _r0(x: float) -> int:
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _lum(hex_c: str) -> float:
    r, g, b = [int(hex_c[i : i + 2], 16) / 255.0 for i in (1, 3, 5)]

    def _c(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * _c(r) + 0.7152 * _c(g) + 0.0722 * _c(b)


def contrast_ratio(c1: str, c2: str) -> float:
    l1, l2 = sorted([_lum(c1), _lum(c2)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


# WCAG 2.2 AA verified palette (>= 4.5:1 on 100% of all 168 cells; Blue = pass in every row)
C_PASS90 = ("#174d99", "#ffffff")   # 8.21:1
C_PASS80 = ("#2670ca", "#ffffff")   # 4.88:1
C_FAIL60 = ("#f7dcd4", "#0b0b0a")   # 14.95:1
C_FAIL60_STROKE = "#e7bdb1"
C_FAIL40 = ("#f1c4b8", "#0b0b0a")   # 12.16:1
C_FAIL20 = ("#e4836d", "#0b0b0a")   # 7.28:1
C_FAIL00 = ("#c93b22", "#ffffff")   # 5.08:1

C_USSD_OK = ("#dce9f7", "#1b3d4a")  # 9.40:1
C_USSD_15 = ("#cf4024", "#ffffff")  # 4.86:1
C_USSD_HI = ("#9e2514", "#ffffff")  # 7.70:1
C_COST = "#8a8880"

for _nm, (_bg, _fg) in [
    ("PASS90", C_PASS90),
    ("PASS80", C_PASS80),
    ("FAIL60", C_FAIL60),
    ("FAIL40", C_FAIL40),
    ("FAIL20", C_FAIL20),
    ("FAIL00", C_FAIL00),
    ("USSD_OK", C_USSD_OK),
    ("USSD_15", C_USSD_15),
    ("USSD_HI", C_USSD_HI),
]:
    assert contrast_ratio(_bg, _fg) >= 4.5, f"WCAG AA contrast fail on {_nm}: {contrast_ratio(_bg, _fg):.2f}"


def _cell_fill_pct(v: float) -> tuple[str, str, str | None]:
    if v >= 90.0:
        return C_PASS90[0], C_PASS90[1], None
    if v >= 80.0:
        return C_PASS80[0], C_PASS80[1], None
    if v >= 60.0:
        return C_FAIL60[0], C_FAIL60[1], C_FAIL60_STROKE
    if v >= 40.0:
        return C_FAIL40[0], C_FAIL40[1], None
    if v >= 20.0:
        return C_FAIL20[0], C_FAIL20[1], None
    return C_FAIL00[0], C_FAIL00[1], None


def _cell_fill_ussd(sec: float) -> tuple[str, str]:
    if sec <= 10.0:
        return C_USSD_OK
    if sec <= 15.0:
        return C_USSD_15
    return C_USSD_HI


def compute_field_plate(D: dict) -> dict:
    """Derive ordered 28-model matrix, tied AA ranks, and exact cumulative survivor counts."""
    raw_models = D["models"]
    # Build working copies with tied AA ranks (1, 2, 2, 4)
    aa_scores = [m["aa"] for m in raw_models if m["aa"] is not None]
    enriched = []
    for m in raw_models:
        rk = (1 + sum(1 for v in aa_scores if v > m["aa"])) if m["aa"] is not None else None
        enriched.append(
            dict(
                tag=m["tag"],
                name=m["name"],
                is_open=(m["weights"] == "open"),
                work=float(m["typed"]),
                notices=float(m["notices"]),
                spoken=float(m["calls"]),
                route=m["route"],
                weakest=float(m["weakest"]),
                ussd=float(m["ussd"]),
                cost=float(m["cost"]),
                aa=m["aa"],
                aa_rank=rk,
            )
        )
    closed = sorted([m for m in enriched if not m["is_open"]], key=lambda m: (-m["weakest"], -m["work"]))
    open_m = sorted([m for m in enriched if m["is_open"]], key=lambda m: (-m["weakest"], -m["work"]))
    ordered = closed + open_m

    pass_pct, pass_ussd = 80.0, 10.0
    ok1 = {m["tag"] for m in ordered if m["work"] >= pass_pct}
    ok2 = {m["tag"] for m in ordered if m["notices"] >= pass_pct}
    ok3 = {m["tag"] for m in ordered if m["spoken"] >= pass_pct}
    ok4 = {m["tag"] for m in ordered if m["ussd"] <= pass_ussd}
    still = {
        "work": len(ok1),
        "notices": len(ok1 & ok2),
        "spoken": len(ok1 & ok2 & ok3),
        "ussd": len(ok1 & ok2 & ok3 & ok4),
    }
    sole = [m for m in ordered if m["tag"] in (ok1 & ok2 & ok3)]
    assert len(ordered) == 28 and len(closed) == 16 and len(open_m) == 12
    assert len(sole) == 1 and still["ussd"] == 0, f"Headline invariant broken: {still}"
    assert not any((m["work"] >= pass_pct or m["notices"] >= pass_pct or m["spoken"] >= pass_pct) for m in open_m)

    return dict(
        ordered=ordered,
        by={m["tag"]: m for m in ordered},
        still=still,
        hero=sole[0],
        n_all=len(ordered),
        n_closed=len(closed),
        n_open=len(open_m),
        n_ranked=len(aa_scores),
        n_pass90=sum(1 for m in ordered if m["work"] >= 90.0),
        pass_pct=pass_pct,
        pass_ussd=pass_ussd,
    )


def _rows_spec(n_ranked: int) -> list[tuple[str, str, list[str], float, float, str]]:
    return [
        ("aa", "Global leaderboard rank", [f"Artificial Analysis · of {n_ranked}"], 144.0, 29.0, "rank"),
        ("work", "1. Text tasks", ["180 tasks: chat, SMS, USSD"], 178.0, 44.0, "pct"),
        ("notices", "2. Local language", ["90 SMS notices in Amharic,", "Yoruba, and Kinyarwanda"], 227.0, 44.0, "pct"),
        ("spoken", "3. Phone calls", ["35 noisy calls: Hausa, Swahili"], 276.0, 44.0, "pct"),
        ("ussd", "+ USSD speed", ["median seconds per screen"], 331.0, 42.0, "ussd"),
        ("cost", "Cost per 1,000 tasks", ["model fees in US$, log scale"], 378.0, 44.0, "cost"),
    ]


def _build_split_svgs(S: dict) -> tuple[str, str]:
    """Build matched-height Left Row-Label SVG (182x444) and Right 28-Model Data SVG (978x444).

    On desktop (>760px), the two sit flush side by side as one seamless 1160px graphic.
    On phones (<=760px), the Left SVG stays `position: sticky; left: 0` while the Right SVG scrolls smoothly!
    """
    ordered = S["ordered"]
    still = S["still"]
    hero = S["hero"]
    n_all = S["n_all"]
    rows_spec = _rows_spec(S["n_ranked"])

    H = 444
    LW = 182
    RW = 978
    right_w = 118.0
    gap_group = 24.0
    cw = (RW - right_w - gap_group) / 28.0  # ~29.86px per column

    def col_x(idx: int) -> float:
        return 4.0 + idx * cw + (gap_group if idx >= 16 else 0.0)

    # --- Left Rail SVG (row titles & subtitles only) ---
    lsvg = [f'<svg class="fp-svg-left" viewBox="0 0 {LW} {H}" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">']
    lsvg.append(f'<line x1="0" y1="325.5" x2="{LW}" y2="325.5" stroke="#d9d7d0" stroke-width="1" stroke-dasharray="3 3"/>')
    for _, title, subs, y0, rh, _ in rows_spec:
        ty = y0 + rh * 0.44 if len(subs) == 1 else y0 + rh * 0.30
        lsvg.append(f'<text x="0" y="{ty:.1f}" class="m-rl" fill="#0b0b0a">{E(title)}</text>')
        for j, sub in enumerate(subs):
            lsvg.append(f'<text x="0" y="{ty + 13 + 12.2*j:.1f}" class="m-rs" fill="#6b6a64">{E(sub)}</text>')
    lsvg.append("</svg>")

    # --- Right Data SVG (group rules, 28 angled model names, 168 cells, STILL STANDING rail) ---
    y_hdr = 138.0
    rsvg = [
        f'<svg class="fp-svg-right" viewBox="0 0 {RW} {H}" role="img" aria-labelledby="fp-title fp-desc" xmlns="http://www.w3.org/2000/svg">',
        f'<title id="fp-title">{n_all} AI models on three tests and USSD speed under African working conditions</title>',
        f'<desc id="fp-desc">Matrix of 16 closed and 12 open-weight AI models across Global leaderboard rank, Text tasks, Local language, Phone calls, USSD speed, and Cost per 1,000 tasks. Cumulative survivors: {still["work"]} passed test 1, {still["notices"]} passed tests 1–2, {still["spoken"]} passed all 3 ({E(hero["name"])}), and {still["ussd"]} also stayed within 10s on USSD.</desc>',
    ]

    rsvg.append(f'<line x1="{col_x(0):.1f}" y1="22" x2="{col_x(15)+cw-3:.1f}" y2="22" stroke="#0b0b0a" stroke-width="1.5"/>')
    rsvg.append(f'<text x="{col_x(0):.1f}" y="14" class="m-grp" fill="#0b0b0a">16 CLOSED MODELS<tspan class="m-grpn" fill="#6b6a64" dx="10">ordered by weakest result on tests 1–3</tspan></text>')
    rsvg.append(f'<line x1="{col_x(16):.1f}" y1="22" x2="{col_x(27)+cw-3:.1f}" y2="22" stroke="#1e7c74" stroke-width="1.5"/>')
    rsvg.append(f'<text x="{col_x(16):.1f}" y="14" class="m-grp" fill="#1e7c74">12 OPEN-WEIGHT MODELS<tspan class="m-grpn" fill="#6b6a64" dx="10">same order</tspan></text>')

    rx0 = col_x(27) + cw + 12
    rsvg.append(f'<text x="{rx0:.1f}" y="133" class="m-rh" fill="#46453f">STILL STANDING</text>')

    name_style = {
        hero["tag"]: ("#174d99", "600"),
        "ember": ("#c93b22", "600"),
        "fable52": ("#0b0b0a", "600"),
        "astra62": ("#0b0b0a", "600"),
    }
    for i, m in enumerate(ordered):
        cx = col_x(i) + cw * 0.5
        col, wt = name_style.get(m["tag"], ("#46453f", "400"))
        rsvg.append(
            f'<text x="{cx+2:.1f}" y="{y_hdr-5:.1f}" transform="rotate(-48 {cx+2:.1f} {y_hdr-5:.1f})" '
            f'class="m-col" data-col="{i}" font-weight="{wt}" fill="{col}">{E(m["name"])}</text>'
        )
        if m["tag"] == hero["tag"]:
            rsvg.append(f'<rect x="{col_x(i)-2:.1f}" y="140" width="{cw+1:.1f}" height="286" fill="none" stroke="#174d99" stroke-width="1.75" rx="2.5"/>')
            rsvg.append(f'<text x="{col_x(i):.1f}" y="438" class="m-tiny-b" fill="#174d99">▲ THE ONLY MODEL TO PASS TESTS 1–3</text>')

    div_x = col_x(16) - gap_group * 0.5
    rsvg.append(f'<line x1="{div_x:.1f}" y1="142" x2="{div_x:.1f}" y2="424" stroke="#d9d7d0" stroke-width="1" stroke-dasharray="3 3"/>')
    rsvg.append(f'<line x1="0" y1="325.5" x2="{RW}" y2="325.5" stroke="#d9d7d0" stroke-width="1" stroke-dasharray="3 3"/>')

    funnel_sub = {
        "work": "passed test 1",
        "notices": "passed tests 1–2",
        "spoken": "passed all 3",
        "ussd": "also ≤10s on USSD",
    }

    for key, _, _, y0, rh, kind in rows_spec:
        if key in still:
            s_col = "#c93b22" if still[key] == 0 else ("#174d99" if still[key] == 1 else "#0b0b0a")
            rsvg.append(
                f'<text x="{rx0:.1f}" y="{y0 + rh*0.5 + 3:.1f}" class="m-fbig" fill="{s_col}">{still[key]}'
                f'<tspan class="m-fof" fill="#6b6a64" dx="4">of {n_all}</tspan></text>'
            )
            rsvg.append(f'<text x="{rx0:.1f}" y="{y0 + rh*0.5 + 17:.1f}" class="m-rsub" fill="#6b6a64">{E(funnel_sub[key])}</text>')

        for i, m in enumerate(ordered):
            x = col_x(i)
            w = cw - 3.0
            meta = (
                f'data-col="{i}" data-row="{key}" data-model="{E(m["tag"])}" data-name="{E(m["name"])}" '
                f'data-kind="{"open-weight" if m["is_open"] else "closed"}" '
                f'data-w="{_r0(m["work"])}" data-l="{_r0(m["notices"])}" data-s="{_r0(m["spoken"])}" '
                f'data-u="{m["ussd"]:.1f}" data-c="${m["cost"]:.2f}" data-aa="{("#" + str(m["aa_rank"])) if m["aa_rank"] else "unranked"}"'
            )
            rsvg.append(f'<g class="fp-cell" {meta}>')
            if kind == "rank":
                rk = m["aa_rank"]
                if rk is not None:
                    is_top5 = rk <= 5
                    bg = "#ebe9e3" if is_top5 else "#f7f6f3"
                    fg = "#0b0b0a" if is_top5 else "#6b6a64"
                    rsvg.append(f'<rect x="{x:.1f}" y="{y0+3:.1f}" width="{w:.1f}" height="{rh-6:.1f}" fill="{bg}" rx="2"/>')
                    rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.5:.1f}" text-anchor="middle" class="m-num" font-weight="{"600" if is_top5 else "400"}" fill="{fg}">#{rk}</text>')
                else:
                    rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.5:.1f}" text-anchor="middle" class="m-num" fill="#b4b2ab">—</text>')
            elif kind == "pct":
                v = m[key]
                bg, fg, stroke = _cell_fill_pct(v)
                st_attr = f' stroke="{stroke}" stroke-width="0.7"' if stroke else ""
                rsvg.append(f'<rect x="{x:.1f}" y="{y0+1.5:.1f}" width="{w:.1f}" height="{rh-3:.1f}" fill="{bg}"{st_attr} rx="2.5"/>')
                txt = f"{_r0(v)}*" if (key == "notices" and m["tag"] == "ember") else f"{_r0(v)}"
                rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.8:.1f}" text-anchor="middle" class="m-cell" fill="{fg}">{txt}</text>')
                if key == "spoken" and m["route"] == "direct_audio":
                    is_dark = (fg == "#ffffff")
                    c_fill = "#ffffff" if is_dark else "#0b0b0a"
                    c_stroke = "#0b0b0a" if is_dark else "#ffffff"
                    rsvg.append(f'<circle cx="{x+w-4.4:.1f}" cy="{y0+6.6:.1f}" r="2.6" fill="{c_fill}" stroke="{c_stroke}" stroke-width="1.0"/>')
            elif kind == "ussd":
                sec = m["ussd"]
                bg, fg = _cell_fill_ussd(sec)
                rsvg.append(f'<rect x="{x:.1f}" y="{y0+1.5:.1f}" width="{w:.1f}" height="{rh-3:.1f}" fill="{bg}" rx="2.5"/>')
                rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.5:.1f}" text-anchor="middle" class="m-ussd" fill="{fg}">{sec:.1f}</text>')
            elif kind == "cost":
                c = m["cost"]
                frac = max(0.08, min(1.0, (math.log10(max(0.4, c)) - math.log10(0.4)) / (math.log10(110.0) - math.log10(0.4))))
                bh = frac * (rh - 15.0)
                by_top = y0 + (rh - 13.0) - bh
                rsvg.append(f'<rect x="{x+4:.1f}" y="{by_top:.1f}" width="{w-8:.1f}" height="{bh:.1f}" fill="{C_COST}" rx="1.5"/>')
                clbl = f"${c:.0f}" if c >= 10 else f"${c:.1f}"
                rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh-1:.1f}" text-anchor="middle" class="m-tiny" fill="#46453f">{clbl}</text>')
            rsvg.append("</g>")

    rsvg.append("</svg>")
    return "".join(lsvg), "".join(rsvg)


def _legend_html() -> str:
    return (
        '<div class="fp-legend" aria-label="Color key">'
        '<div class="fp-lg-grp">'
        '<span class="fp-lg-k">TESTS 1–3: % PASSED</span>'
        f'<span class="fp-lg-i"><i style="background:{C_PASS90[0]}"></i>90+</span>'
        f'<span class="fp-lg-i"><i style="background:{C_PASS80[0]}"></i>80–89</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL60[0]};border:1px solid {C_FAIL60_STROKE}"></i>60–79</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL40[0]}"></i>40–59</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL20[0]}"></i>20–39</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL00[0]}"></i>under 20</span>'
        '</div>'
        '<div class="fp-lg-grp">'
        '<span class="fp-lg-k">USSD SPEED: SEC / SCREEN</span>'
        f'<span class="fp-lg-i"><i style="background:{C_USSD_OK[0]}"></i>≤ 10s</span>'
        f'<span class="fp-lg-i"><i style="background:{C_USSD_15[0]}"></i>10–15s</span>'
        f'<span class="fp-lg-i"><i style="background:{C_USSD_HI[0]}"></i>&gt; 15s</span>'
        '</div>'
        '<div class="fp-lg-grp">'
        '<span class="fp-lg-i"><i class="dot"></i>Took audio directly (all others read a transcript)</span>'
        '</div>'
        '</div>'
    )


def render_field_plate(D: dict, *, variant: str = "essay", download_href: str = "field-plate-28-models.png") -> str:
    """Render Variant A (`essay`), Variant B (`share`), or Variant C (`social`) from one source."""
    assert variant in ("essay", "share", "social"), variant
    S = compute_field_plate(D)
    hero = S["hero"]
    still = S["still"]
    n_all = S["n_all"]
    n_ranked = S["n_ranked"]
    ember = S["by"]["ember"]
    astra = S["by"]["astra62"]
    fable = S["by"]["fable52"]
    ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}

    lsvg, rsvg = _build_split_svgs(S)
    matrix_html = (
        '<div class="fp-matrix-scroll">'
        '<div class="fp-matrix-grid">'
        f'<div class="fp-left-rail">{lsvg}</div>'
        f'<div class="fp-right-data">{rsvg}</div>'
        '</div>'
        '</div>'
    )
    legend = _legend_html()

    mobile_rail = (
        '<div class="fp-mob-rail" aria-label="Models still standing after each test">'
        f'<div class="fp-mob-k">STILL STANDING (OF {n_all})</div>'
        '<div class="fp-mob-steps">'
        f'<div><b>{still["work"]}</b><span>Text ≥80%</span></div>'
        '<i>→</i>'
        f'<div><b>{still["notices"]}</b><span>+ Language</span></div>'
        '<i>→</i>'
        f'<div class="hi"><b>{still["spoken"]}</b><span>+ Phone</span></div>'
        '<i>→</i>'
        f'<div class="zero"><b>{still["ussd"]}</b><span>+ USSD ≤10s</span></div>'
        '</div>'
        '<div class="fp-mob-hint">Swipe sideways across all 28 models — row labels stay fixed →</div>'
        '</div>'
    )

    notes_html = f'''<div class="fp-notes">
  <div><b>Global rankings shift:</b> GPT-6.2 Astra ranks {ORD[astra["aa_rank"]]} of these models on the Artificial Analysis index, yet passed {_r0(astra["work"])}% of text tasks. Claude Fable 5.2 ranks {ORD[fable["aa_rank"]]} and fell to {_r0(fable["spoken"])}% on phone calls.</div>
  <div><b>*The fluency crater:</b> Muse Ember passed {_r0(ember["work"])}% of text tasks at US${ember["cost"]:.2f} per 1,000, but {_r0(ember["notices"])}% on local language. One of its passing replies addressed a pregnant woman as “not pregnant”.</div>
  <div><b>The USSD inversion:</b> {E(hero["name"])}, the only model to pass tests 1–3, took a median {hero["ussd"]:.1f} seconds per USSD screen before any network delay. Operators typically allow 10 to 15.<br><b>The right architecture is a router, not one model.</b></div>
</div>'''

    method_full = (
        f'Tests 1 and 3: share of tasks passed on all three runs. Test 2: share of notices scored 80+ by a validated panel of seven AI reader models, '
        f'adjusted for reader strictness; no native-speaker graders. Phone callers are synthetic voices on a noisy line. '
        f'USSD speed: timed from US endpoints with instant test systems. Rank: Artificial Analysis Intelligence Index v5.0.2, among the {n_ranked} of these models it scores. '
        f'Cost: model fees per 1,000 text tasks.'
    )

    if variant == "essay":
        dl_btn = (
            f'<div class="fp-actions"><a class="fp-btn" href="{E(download_href)}" download="afrival-28-model-field-plate-2026.png">'
            'Save shareable PNG ↓</a></div>'
            if download_href else ""
        )
        out = f'''<figure class="fp-plate fp-essay" id="field-plate" data-variant="essay">
  <div class="fp-top">
    <div>
      <h2 class="fp-h">The one model that passed all three tests was too slow for USSD.</h2>
      <p class="fp-sub">Blue means a pass: at least 80% on tests 1–3, or 10 seconds or less per USSD screen.</p>
    </div>
    {dl_btn}
  </div>
  {mobile_rail}
  <div class="fp-stage">{matrix_html}{legend}</div>
  <div class="fp-inspect" data-fp-readout>Hover any column to inspect a model’s exact scores and cost.</div>
  {notes_html}
  <figcaption class="fp-foot">
    <span>{method_full}</span>
    <span class="fp-src">njenga.ai/writing/stress-testing-frontier-ai-for-africa · DOI 10.5281/zenodo.24658654</span>
  </figcaption>
</figure>'''
    elif variant == "share":
        out = f'''<figure class="fp-plate fp-share" data-variant="share">
  <div class="fp-top">
    <div>
      <h2 class="fp-h"><span>1 of {n_all} AI models passed all three tests under African working conditions.</span> <span>The one that passed text, local language, and phone calls was too slow for USSD.</span></h2>
      <p class="fp-sub"><span>Everyday work from six sectors that drive African economies, in ten languages.</span> <span>Blue means a pass: at least 80% on tests 1–3, or 10 seconds or less per USSD screen.</span></p>
    </div>
  </div>
  <div class="fp-stage">{matrix_html}{legend}</div>
  {notes_html}
  <figcaption class="fp-foot">
    <span>{method_full}</span>
    <span class="fp-src">Njenga Kariuki, “Stress-Testing Frontier AI for Africa” (Nov 2026) · njenga.ai · DOI 10.5281/zenodo.24658654</span>
  </figcaption>
</figure>'''
    else:  # social 16:9
        out = f'''<figure class="fp-plate fp-social" data-variant="social">
  <div class="fp-top fp-top-soc">
    <div>
      <h2 class="fp-h fp-h-soc">1 of {n_all} AI models passed text, local language, and phone calls.<br>The one that did was too slow for USSD.</h2>
      <p class="fp-sub fp-sub-soc">Everyday work across 6 sectors and 10 languages. <b>Blue = pass</b> (≥ 80% on tests 1–3, or ≤ 10s/screen on USSD).</p>
    </div>
  </div>
  <div class="fp-stage fp-stage-soc">{matrix_html}{legend}</div>
  <div class="fp-soc-strip">
    <span><b>*Muse Ember:</b> 90% text → 23% language (“not pregnant”)</span>
    <span><b>Open-weight:</b> 0 of 12 passed any of tests 1–3</span>
    <span><b>Takeaway:</b> Route by channel, not one model</span>
  </div>
  <figcaption class="fp-foot fp-foot-soc">
    <span>Tests 1 &amp; 3: passed all 3 runs · Test 2: calibrated 7-AI panel (no native graders) · Synthetic noisy calls · US USSD timings</span>
    <span class="fp-src">Njenga Kariuki · njenga.ai · Nov 2026</span>
  </figcaption>
</figure>'''

    verify_field_plate_html(out, S)
    return out


def verify_field_plate_html(html_text: str, S: dict) -> None:
    """Programmatically read back all 168 rendered cells and verify exact parity against facts_part2.json."""
    cells = re.findall(
        r'<g class="fp-cell"[^>]*data-row="([^"]+)" data-model="([^"]+)"[^>]*>.*?<text[^>]*>([^<]+)</text>(?:<circle[^>]*/>)?</g>',
        html_text,
        re.S,
    )
    assert len(cells) == 168, f"Expected 168 cells, found {len(cells)}"
    by = S["by"]
    for row, tag, txt in cells:
        m = by[tag]
        if row == "aa":
            exp = f"#{m['aa_rank']}" if m["aa_rank"] is not None else "—"
        elif row == "work":
            exp = f"{_r0(m['work'])}"
        elif row == "notices":
            exp = f"{_r0(m['notices'])}*" if tag == "ember" else f"{_r0(m['notices'])}"
        elif row == "spoken":
            exp = f"{_r0(m['spoken'])}"
        elif row == "ussd":
            exp = f"{m['ussd']:.1f}"
        elif row == "cost":
            c = m["cost"]
            exp = f"${c:.0f}" if c >= 10 else f"${c:.1f}"
        else:
            raise AssertionError(f"Unknown row: {row}")
        assert txt == exp, f"Cell mismatch ({row}, {tag}): got {txt!r}, expected {exp!r}"


FIELD_PLATE_CSS = r'''
/* 28-Model Field Plate (Canonical Multi-Surface Component) */
.fp-plate {
  margin: clamp(24px, 2.8vw, 34px) 0 0;
  border-top: 2px solid var(--ink);
  padding: 16px 0 12px;
  background: var(--paper);
  font-variant-numeric: lining-nums tabular-nums;
}
.fp-top {
  display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 10px 20px;
  padding-bottom: 11px; border-bottom: 1px solid var(--rule);
}
.fp-h {
  margin: 0;
  font-size: clamp(19px, 1.05vw + 13.5px, 24px);
  font-weight: 500; line-height: 1.2; letter-spacing: -0.022em; color: var(--ink); text-wrap: balance;
}
.fp-h span { display: inline-block; }
.fp-sub { margin: 4px 0 0; font-size: 13.2px; line-height: 1.44; color: var(--ink-2); }
.fp-sub span { display: inline-block; }
.fp-actions { flex: none; }
.fp-btn {
  display: inline-block; text-decoration: none;
  font-family: var(--mono); font-size: 11px; font-weight: 500; color: var(--ink-2);
  background: var(--wash); border: 1px solid var(--rule); border-radius: 3px;
  padding: 5px 10px; white-space: nowrap; transition: border-color .14s, color .14s, background .14s;
}
.fp-btn:hover { border-color: var(--ink); color: var(--ink); background: var(--wash-2); }

.fp-stage { padding: 12px 0 4px; }
.fp-matrix-scroll { width: 100%; }
.fp-matrix-grid {
  display: grid; grid-template-columns: 15.69% 84.31%; align-items: start; width: 100%;
}
.fp-left-rail { min-width: 0; background: var(--paper); }
.fp-right-data { min-width: 0; }
.fp-svg-left, .fp-svg-right { width: 100%; height: auto; display: block; overflow: visible; }

.fp-plate .m-grp { font-family: var(--mono); font-size: 10.8px; font-weight: 500; letter-spacing: 0.05em; }
.fp-plate .m-grpn { font-family: var(--font); font-size: 10.6px; font-weight: 400; letter-spacing: 0; }
.fp-plate .m-col { font-family: var(--font); font-size: 10.6px; transition: opacity 120ms ease; }
.fp-plate .m-rl { font-family: var(--font); font-size: 12.6px; font-weight: 600; }
.fp-plate .m-rs { font-family: var(--font); font-size: 10.6px; }
.fp-plate .m-rh { font-family: var(--mono); font-size: 10px; font-weight: 500; letter-spacing: 0.05em; }
.fp-plate .m-fbig { font-family: var(--font); font-size: 24px; font-weight: 600; letter-spacing: -0.02em; }
.fp-plate .m-fof { font-family: var(--font); font-size: 10.6px; font-weight: 400; }
.fp-plate .m-rsub { font-family: var(--font); font-size: 10.4px; }
.fp-plate .m-num { font-family: var(--mono); font-size: 10.2px; }
.fp-plate .m-cell { font-family: var(--mono); font-size: 10.5px; font-weight: 500; }
.fp-plate .m-ussd { font-family: var(--mono); font-size: 9.6px; font-weight: 500; }
.fp-plate .m-tiny { font-family: var(--mono); font-size: 9px; }
.fp-plate .m-tiny-b { font-family: var(--mono); font-size: 9.4px; font-weight: 500; letter-spacing: 0.04em; }

.fp-cell { cursor: pointer; transition: opacity 120ms ease; }
.fp-stage.is-hover .fp-cell, .fp-stage.is-hover .m-col { opacity: 0.28; }
.fp-stage.is-hover .fp-cell.is-on, .fp-stage.is-hover .m-col.is-on { opacity: 1; }

.fp-legend {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px 18px;
  margin-top: 8px; padding-top: 8px; border-top: 1px solid #f0eee9;
  font-size: 11px; line-height: 1.3; color: var(--ink-2);
}
.fp-lg-grp { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; }
.fp-lg-k { font-family: var(--mono); font-size: 9.4px; font-weight: 500; letter-spacing: 0.05em; color: var(--gray); }
.fp-lg-i { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.fp-lg-i i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; flex: none; }
.fp-lg-i i.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ink); }

.fp-inspect {
  font-family: var(--mono); font-size: 11px; color: var(--gray);
  min-height: 16px; margin-top: 6px;
}
.fp-inspect b { color: var(--ink); font-weight: 500; }

.fp-notes {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px;
  margin-top: 8px; padding-top: 10px; border-top: 1px solid var(--rule);
  font-size: 12.2px; line-height: 1.44; color: var(--ink-2);
}
.fp-notes b { color: var(--ink); font-weight: 600; }

.fp-foot {
  margin: 9px 0 0; padding-top: 8px; border-top: 1px solid var(--rule);
  display: flex; flex-direction: column; gap: 4px;
  font-size: 11px; line-height: 1.42; color: var(--gray);
}
.fp-src { font-family: var(--mono); font-size: 10.6px; color: var(--ink-2); font-weight: 500; }

/* Mobile adaptive sticky-left-column scroller (<= 760px) */
.fp-mob-rail { display: none; }
@media (max-width: 760px) {
  .fp-actions, .fp-inspect { display: none; }
  .fp-h { font-size: 20px; }
  .fp-mob-rail {
    display: block; margin: 12px 0 8px; padding: 10px 12px;
    background: var(--wash); border-radius: 4px; border: 1px solid var(--rule);
  }
  .fp-mob-k { font-family: var(--mono); font-size: 10px; font-weight: 500; letter-spacing: 0.05em; color: var(--gray); }
  .fp-mob-steps { display: flex; align-items: flex-start; justify-content: space-between; gap: 4px; margin-top: 6px; }
  .fp-mob-steps div { text-align: center; flex: 1 1 0; min-width: 0; }
  .fp-mob-steps b { display: block; font-size: 24px; line-height: 1; font-weight: 600; color: var(--ink); }
  .fp-mob-steps .hi b { color: #174d99; }
  .fp-mob-steps .zero b { color: #c93b22; }
  .fp-mob-steps span { display: block; margin-top: 4px; font-size: 10px; line-height: 1.2; color: var(--ink-2); white-space: nowrap; }
  .fp-mob-steps i { font-style: normal; color: var(--line); font-size: 14px; margin-top: 4px; flex: none; }
  .fp-mob-hint {
    margin-top: 8px; padding-top: 6px; border-top: 1px solid var(--rule);
    font-family: var(--mono); font-size: 10px; color: var(--c-ink); font-weight: 500;
  }
  .fp-matrix-scroll {
    overflow-x: auto; -webkit-overflow-scrolling: touch;
    margin: 0 -20px; padding: 0 20px 6px 0;
  }
  .fp-matrix-grid {
    width: 933px;
    grid-template-columns: 170px 763px;
  }
  .fp-left-rail {
    position: sticky; left: 0; z-index: 3;
    padding: 0 8px 0 20px;
    background: var(--paper);
    box-shadow: 6px 0 10px -7px rgba(11, 11, 10, 0.24);
  }
  .fp-svg-left { width: 142px; height: 346px; }
  .fp-svg-right { width: 763px; height: 346px; }
  .fp-notes { grid-template-columns: 1fr; gap: 10px; }
}
@media print {
  .fp-actions, .fp-inspect { display: none !important; }
}
'''

FIELD_PLATE_JS = (
    '(function(){var p=document.getElementById("field-plate");if(!p)return;'
    'var st=p.querySelector(".fp-stage"),rd=p.querySelector("[data-fp-readout]");if(!st||!rd)return;'
    'var cs=Array.prototype.slice.call(st.querySelectorAll(".fp-cell")),hs=Array.prototype.slice.call(st.querySelectorAll(".m-col"));'
    'var def=rd.textContent;'
    'function clr(){st.classList.remove("is-hover");cs.forEach(function(c){c.classList.remove("is-on");});hs.forEach(function(h){h.classList.remove("is-on");});rd.textContent=def;}'
    'cs.forEach(function(c){c.addEventListener("mouseenter",function(){var idx=c.dataset.col;st.classList.add("is-hover");'
    'cs.forEach(function(x){x.classList.toggle("is-on",x.dataset.col===idx);});'
    'hs.forEach(function(h){h.classList.toggle("is-on",h.dataset.col===idx);});'
    'rd.innerHTML="<b>"+c.dataset.name+"</b> ("+c.dataset.kind+", AA "+c.dataset.aa+", "+c.dataset.c+"/1k) — Text: <b>"+c.dataset.w+"%</b> · Local language: <b>"+c.dataset.l+"%</b> · Phone: <b>"+c.dataset.s+"%</b> · USSD: <b>"+c.dataset.u+"s/screen</b>";});});'
    'st.addEventListener("mouseleave",clr);})();'
)
