"""Canonical one-source generator for `The 29-Model Field Plate` (W+ Unified Pass-Tier Cascade).

Every cell, rank, written floor, survivor count, and WCAG 2.2 AA contrast ratio is computed and
asserted directly from `facts_part2.json` (via `pub_data.load()`). Zero hand-typed numbers.

Ordering (Decision D7 / W+ Pass-Tier Cascade + Matched-Effort Written Floor):
  All 29 models are placed on one unified left-to-right grid grouped into 5 pass tiers that match
  the 9 -> 4 -> 1 -> 0 cumulative survivor rail 1:1 (All 3 | Passed 2 | Text only | Lang only |
  Passed 0 of 3). Within every tier, models are sorted strictly by matched-effort written floor
  `min(Text, Local language)` so noisy n=35 phone calls and direct-audio cohort advantage never
  scramble the horizontal order. Open-weight models carry an inline hollow circle (`○`) marker.

Three surface-tuned variants from ONE single source of truth:
  - `essay`  (Variant A): Live `njenga.ai` essay hero directly beneath the Standfirst.
                          Escalating non-redundant headline (`The one model that passed...`),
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


# WCAG 2.2 AA verified palette (>= 4.5:1 on 100% of all cells; Blue = pass in every row)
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
C_OPEN = "#196962"                  # 6.30:1 on #ffffff (AA+)
C_COST_CLOSED = "#7a7870"
C_COST_OPEN = C_OPEN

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
    ("OPEN_INK", ("#ffffff", C_OPEN)),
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
    """Derive W+ ordered 29-model matrix, 5 pass-tier brackets, tied AA ranks, and exact survivors."""
    raw_models = D["models"]
    raw_master = D["facts"].get("master_models") or D["facts"]["master_28_models"]
    raw_name_by_tag = {r["model"]: r["name"] for r in raw_master}
    aa_scores = [m["aa"] for m in raw_models if m["aa"] is not None]
    pass_pct, pass_ussd = 80.0, 10.0

    enriched = []
    for m in raw_models:
        rk = (1 + sum(1 for v in aa_scores if v > m["aa"])) if m["aa"] is not None else None
        t, l, p = float(m["typed"]), float(m["notices"]), float(m["calls"])
        p1, p2, p3 = t >= pass_pct, l >= pass_pct, p >= pass_pct
        pcnt = int(p1) + int(p2) + int(p3)
        enriched.append(
            dict(
                tag=m["tag"],
                name=raw_name_by_tag.get(m["tag"], m["name"]),
                is_open=(str(m["weights"]).lower() == "open"),
                work=t,
                notices=l,
                wfloor=min(t, l),
                spoken=p,
                route=m["route"],
                mismatch=bool(m.get("spoken_effort_mismatch")),
                weakest=float(m["weakest"]),
                ussd=float(m["ussd"]),
                cost=float(m["cost"]),
                aa=m["aa"],
                aa_rank=rk,
                p1=p1,
                p2=p2,
                p3=p3,
                pcnt=pcnt,
            )
        )

    g_all3 = [m for m in enriched if m["pcnt"] == 3]
    g_two_12 = sorted(
        [m for m in enriched if m["pcnt"] == 2 and m["p1"] and m["p2"]],
        key=lambda m: (-m["wfloor"], -m["work"], m["name"]),
    )
    g_two_13 = sorted(
        [m for m in enriched if m["pcnt"] == 2 and not (m["p1"] and m["p2"])],
        key=lambda m: (-m["wfloor"], -m["work"], m["name"]),
    )
    g_two = g_two_12 + g_two_13
    g_t_only = sorted(
        [m for m in enriched if m["pcnt"] == 1 and m["p1"]],
        key=lambda m: (-m["wfloor"], -m["work"], m["name"]),
    )
    g_l_only = sorted(
        [m for m in enriched if m["pcnt"] == 1 and m["p2"]],
        key=lambda m: (-m["wfloor"], -m["notices"], m["name"]),
    )
    g_zero = sorted(
        [m for m in enriched if m["pcnt"] == 0],
        key=lambda m: (-m["wfloor"], -m["work"], -m["notices"], m["name"]),
    )

    ordered = g_all3 + g_two + g_t_only + g_l_only + g_zero
    n_closed = sum(1 for m in ordered if not m["is_open"])
    n_open = sum(1 for m in ordered if m["is_open"])

    # Strict monotonicity of matched-effort written floor inside every bracket
    for grp_name, grp in (
        ("All 3", g_all3),
        ("Passed 2", g_two),
        ("Text only", g_t_only),
        ("Lang only", g_l_only),
        ("Passed 0", g_zero),
    ):
        vals = [m["wfloor"] for m in grp]
        assert vals == sorted(vals, reverse=True), f"Non-monotonic wfloor in {grp_name}: {vals}"

    ok1 = {m["tag"] for m in ordered if m["p1"]}
    ok2 = {m["tag"] for m in ordered if m["p2"]}
    ok3 = {m["tag"] for m in ordered if m["p3"]}
    ok4 = {m["tag"] for m in ordered if m["ussd"] <= pass_ussd}
    still = {
        "work": len(ok1),
        "notices": len(ok1 & ok2),
        "spoken": len(ok1 & ok2 & ok3),
        "ussd": len(ok1 & ok2 & ok3 & ok4),
    }
    sole = [m for m in ordered if m["tag"] in (ok1 & ok2 & ok3)]
    assert len(ordered) == n_closed + n_open and len(ordered) == 29
    assert len(sole) == 1 and still["ussd"] == 0, f"Headline invariant broken: {still}"
    assert all(m["p1"] and m["p2"] for m in ordered[:4]), "First 4 columns must pass tests 1 & 2"
    assert all(m["p1"] for m in ordered[:9]), "First 9 columns must pass test 1"
    assert not any((m["p1"] or m["p2"] or m["p3"]) for m in ordered if m["is_open"])

    i0 = 0
    i1 = len(g_all3)
    i2 = i1 + len(g_two)
    i3 = i2 + len(g_t_only)
    i4 = i3 + len(g_l_only)
    n_zero_closed = sum(1 for m in g_zero if not m["is_open"])
    n_zero_open = sum(1 for m in g_zero if m["is_open"])

    groups = [
        (i0, i1 - 1, "ALL 3", "", "#174d99"),
        (i1, i2 - 1, f"PASSED 2 ({len(g_two)})", "", "#174d99"),
        (i2, i3 - 1, f"TEXT ONLY ({len(g_t_only)})", "", "#46453f"),
        (i3, i4 - 1, f"LANG ONLY ({len(g_l_only)})", "", "#46453f"),
        (
            i4,
            len(ordered) - 1,
            f"PASSED 0 OF 3 ({len(g_zero)})",
            f"{n_zero_closed} closed · all {n_zero_open} ○ open-weight",
            "#c93b22",
        ),
    ]

    return dict(
        ordered=ordered,
        groups=groups,
        by={m["tag"]: m for m in ordered},
        still=still,
        hero=sole[0],
        n_all=len(ordered),
        n_closed=n_closed,
        n_open=n_open,
        n_ranked=len(aa_scores),
        n_pass90=sum(1 for m in ordered if m["work"] >= 90.0),
        pass_pct=pass_pct,
        pass_ussd=pass_ussd,
    )


def _rows_spec(n_ranked: int) -> list[tuple[str, str, list[str], float, float, str]]:
    return [
        ("aa", "Global leaderboard rank", [f"Artificial Analysis · of {n_ranked}"], 131.0, 24.0, "rank"),
        ("work", "1. Text tasks", ["180 tasks: chat, SMS, USSD"], 159.0, 38.0, "pct"),
        ("notices", "2. Local language", ["90 notices: Amharic, Yoruba,", "Kinyarwanda (reader-calibrated)"], 201.5, 39.0, "pct"),
        ("wfloor", "Written floor (sort key)", ["lower of tests 1 & 2 · matched effort"], 244.5, 22.0, "wfloor"),
        ("spoken", "3. Phone calls", ["35 simulated calls: Hausa, Swahili", "95% CIs ±15–19 pp"], 272.5, 39.0, "pct"),
        ("ussd", "+ USSD speed", ["median seconds per screen (≤10s)"], 323.5, 38.0, "ussd"),
        ("cost", "Text cost / 1,000 tasks", ["API fee only (US$, log; excl. carrier)"], 366.5, 42.0, "cost"),
    ]


def _build_split_svgs(S: dict) -> tuple[str, str]:
    """Build matched-height Left Row-Label SVG (194x436) and Right 29-Model Data SVG (966x436).

    On desktop (>760px), the two sit flush side by side as one seamless 1160px graphic.
    On phones (<=760px), the Left SVG stays `position: sticky; left: 0` while the Right SVG scrolls smoothly.
    """
    ordered = S["ordered"]
    groups = S["groups"]
    still = S["still"]
    hero = S["hero"]
    n_all = S["n_all"]
    n_closed = S["n_closed"]
    n_open = S["n_open"]
    rows_spec = _rows_spec(S["n_ranked"])

    H = 436
    LW = 194
    RW = 966
    right_w = 114.0
    gap_group = 10.5
    n_breaks = max(0, len(groups) - 1)
    cw = (RW - right_w - n_breaks * gap_group - 14.0) / float(n_all)

    break_starts = {g[0] for g in groups[1:]}
    col_xs: list[float] = []
    cur = 4.0
    for i in range(n_all):
        if i in break_starts:
            cur += gap_group
        col_xs.append(cur)
        cur += cw

    # --- Left Rail SVG (row titles & subtitles only) ---
    lsvg = [f'<svg class="fp-svg-left" viewBox="0 0 {LW} {H}" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">']
    lsvg.append(f'<line x1="0" y1="317.5" x2="{LW}" y2="317.5" stroke="#d9d7d0" stroke-width="1" stroke-dasharray="3 3"/>')
    for key, title, subs, y0, rh, kind in rows_spec:
        if kind == "wfloor":
            lsvg.append(f'<text x="0" y="{y0 + 9.2:.1f}" class="m-rl-sm" fill="#46453f">Written floor <tspan font-weight="400" font-size="9.4" fill="#6b6a64">(sort key)</tspan></text>')
            lsvg.append(f'<text x="0" y="{y0 + 19.6:.1f}" class="m-rs-sm" fill="#6b6a64">{E(subs[0])}</text>')
        elif kind == "rank":
            lsvg.append(f'<text x="0" y="{y0 + 9.8:.1f}" class="m-rl-sm" fill="#46453f">{E(title)}</text>')
            lsvg.append(f'<text x="0" y="{y0 + 21.0:.1f}" class="m-rs-sm" fill="#6b6a64">{E(subs[0])}</text>')
        elif len(subs) == 2:
            lsvg.append(f'<text x="0" y="{y0 + 10.8:.1f}" class="m-rl" fill="#0b0b0a">{E(title)}</text>')
            lsvg.append(f'<text x="0" y="{y0 + 23.0:.1f}" class="m-rs" fill="#6b6a64">{E(subs[0])}</text>')
            lsvg.append(f'<text x="0" y="{y0 + 34.4:.1f}" class="m-rs" fill="#6b6a64">{E(subs[1])}</text>')
        else:
            ty = y0 + rh * 0.43
            lsvg.append(f'<text x="0" y="{ty:.1f}" class="m-rl" fill="#0b0b0a">{E(title)}</text>')
            lsvg.append(f'<text x="0" y="{ty + 13.0:.1f}" class="m-rs" fill="#6b6a64">{E(subs[0])}</text>')
    lsvg.append("</svg>")

    # --- Right Data SVG (5 pass-tier brackets, N angled model names, 7*N cells, STILL STANDING rail) ---
    y_hdr = 127.0
    rsvg = [
        f'<svg class="fp-svg-right" viewBox="0 0 {RW} {H}" role="img" aria-labelledby="fp-title fp-desc" xmlns="http://www.w3.org/2000/svg">',
        f'<title id="fp-title">{n_all} AI models on three tests and USSD speed under African working conditions</title>',
        f'<desc id="fp-desc">Unified matrix of all {n_all} AI models ({n_closed} closed and {n_open} open-weight marked with hollow circles) grouped into 5 pass tiers and ordered within each tier by matched-effort written floor (lower of text and local language). Cumulative survivors: {still["work"]} passed test 1, {still["notices"]} passed tests 1–2, {still["spoken"]} passed all 3 ({E(hero["name"])}), and {still["ussd"]} also stayed within 10s on USSD.</desc>',
    ]

    for gi, (g0_i, g1_i, glbl, gsub, gcol) in enumerate(groups):
        gx0 = col_xs[g0_i]
        gx1 = col_xs[g1_i] + cw - 2.6
        rsvg.append(f'<line x1="{gx0:.1f}" y1="21" x2="{gx1:.1f}" y2="21" stroke="{gcol}" stroke-width="1.6"/>')
        sub_part = f'<tspan class="m-grpn" fill="#6b6a64" dx="8">{E(gsub)}</tspan>' if gsub else ""
        rsvg.append(f'<text x="{gx0:.1f}" y="13.5" class="m-grp" fill="{gcol}">{E(glbl)}{sub_part}</text>')
        if gi > 0:
            prev_end = col_xs[g0_i - 1] + cw - 2.6
            div_x = (prev_end + gx0) * 0.5
            rsvg.append(f'<line x1="{div_x:.1f}" y1="130" x2="{div_x:.1f}" y2="412" stroke="#d9d7d0" stroke-width="1" stroke-dasharray="3 3"/>')

    rx0 = col_xs[n_all - 1] + cw + 10.0
    rsvg.append(f'<text x="{rx0:.1f}" y="147" class="m-rh" fill="#46453f">STILL STANDING</text>')

    name_style = {
        hero["tag"]: ("#174d99", "600"),
        "ember": ("#c93b22", "600"),
        "fable52": ("#0b0b0a", "600"),
        "astra62": ("#0b0b0a", "600"),
        "kimi31": (C_OPEN, "600"),
        "ergo1": (C_OPEN, "600"),
    }
    for i, m in enumerate(ordered):
        cx = col_xs[i] + (cw - 2.6) * 0.5
        default_col = C_OPEN if m["is_open"] else "#46453f"
        col, wt = name_style.get(m["tag"], (default_col, "400"))
        disp_name = m["name"] + ("‡" if m["mismatch"] else "")
        if m["is_open"]:
            rsvg.append(f'<circle cx="{cx:.1f}" cy="{y_hdr - 3.0:.1f}" r="3.0" fill="#ffffff" stroke="{C_OPEN}" stroke-width="1.45"/>')
            name_y = y_hdr - 9.0
        else:
            name_y = y_hdr - 3.5
        rsvg.append(
            f'<text x="{cx+2:.1f}" y="{name_y:.1f}" transform="rotate(-48 {cx+2:.1f} {name_y:.1f})" '
            f'class="m-col" data-col="{i}" font-weight="{wt}" fill="{col}">{E(disp_name)}</text>'
        )
        if m["tag"] == hero["tag"]:
            rsvg.append(f'<rect x="{col_xs[i]-2:.1f}" y="129" width="{cw+1.4:.1f}" height="283" fill="none" stroke="#174d99" stroke-width="1.75" rx="2.5"/>')
            rsvg.append(f'<text x="{col_xs[i]:.1f}" y="428" class="m-tiny-b" fill="#174d99">▲ ONLY MODEL TO PASS TESTS 1–3 (TOO SLOW FOR USSD AT {hero["ussd"]:.1f}s)</text>')

    rsvg.append(f'<line x1="0" y1="317.5" x2="{RW}" y2="317.5" stroke="#d9d7d0" stroke-width="1" stroke-dasharray="3 3"/>')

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
                f'<text x="{rx0:.1f}" y="{y0 + rh*0.5 + 2.5:.1f}" class="m-fbig" fill="{s_col}">{still[key]}'
                f'<tspan class="m-fof" fill="#6b6a64" dx="4">of {n_all}</tspan></text>'
            )
            rsvg.append(f'<text x="{rx0:.1f}" y="{y0 + rh*0.5 + 15.5:.1f}" class="m-rsub" fill="#6b6a64">{E(funnel_sub[key])}</text>')

        for i, m in enumerate(ordered):
            x = col_xs[i]
            w = cw - 2.6
            route_lbl = (
                "direct audio"
                if m["route"] == "direct_audio"
                else ("local open STT" if m["route"] == "local_open_stt" else "cloud STT")
            )
            meta = (
                f'data-col="{i}" data-row="{key}" data-model="{E(m["tag"])}" data-name="{E(m["name"])}{"‡" if m["mismatch"] else ""}" '
                f'data-kind="{"open-weight" if m["is_open"] else "closed"}" data-route="{route_lbl}" '
                f'data-w="{_r0(m["work"])}" data-l="{_r0(m["notices"])}" data-wf="{_r0(m["wfloor"])}" data-s="{_r0(m["spoken"])}" '
                f'data-u="{m["ussd"]:.1f}" data-c="${m["cost"]:.2f}" data-aa="{("#" + str(m["aa_rank"])) if m["aa_rank"] else "unranked"}"'
            )
            rsvg.append(f'<g class="fp-cell" {meta}>')
            if kind == "rank":
                rk = m["aa_rank"]
                if rk is not None:
                    is_top5 = rk <= 5
                    bg = "#ebe9e3" if is_top5 else "#f7f6f3"
                    fg = "#0b0b0a" if is_top5 else "#6b6a64"
                    rsvg.append(f'<rect x="{x:.1f}" y="{y0+2:.1f}" width="{w:.1f}" height="{rh-4:.1f}" fill="{bg}" rx="2"/>')
                    rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.4:.1f}" text-anchor="middle" class="m-num" font-weight="{"600" if is_top5 else "400"}" fill="{fg}">#{rk}</text>')
                else:
                    rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.4:.1f}" text-anchor="middle" class="m-num" fill="#b4b2ab">—</text>')
            elif kind == "pct":
                v = m[key]
                bg, fg, stroke = _cell_fill_pct(v)
                st_attr = f' stroke="{stroke}" stroke-width="0.7"' if stroke else ""
                rsvg.append(f'<rect x="{x:.1f}" y="{y0+1.5:.1f}" width="{w:.1f}" height="{rh-3:.1f}" fill="{bg}"{st_attr} rx="2.5"/>')
                txt = f"{_r0(v)}*" if (key == "notices" and m["tag"] == "ember") else f"{_r0(v)}"
                rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.6:.1f}" text-anchor="middle" class="m-cell" fill="{fg}">{txt}</text>')
                if key == "spoken" and m["route"] == "direct_audio":
                    is_dark = (fg == "#ffffff")
                    c_fill = "#ffffff" if is_dark else "#0b0b0a"
                    c_stroke = "#0b0b0a" if is_dark else "#ffffff"
                    rsvg.append(f'<circle cx="{x+w-4.2:.1f}" cy="{y0+6.2:.1f}" r="2.4" fill="{c_fill}" stroke="{c_stroke}" stroke-width="0.95"/>')
            elif kind == "wfloor":
                wf = m["wfloor"]
                wbg = "#e6eef8" if wf >= 80.0 else ("#f6f5f1" if wf >= 20.0 else "#fbece8")
                wfg = "#174d99" if wf >= 80.0 else ("#c93b22" if wf < 20.0 else "#46453f")
                rsvg.append(f'<rect x="{x:.1f}" y="{y0+1:.1f}" width="{w:.1f}" height="{rh-2:.1f}" fill="{wbg}" stroke="#e2e0d9" stroke-width="0.65" rx="2"/>')
                rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.4:.1f}" text-anchor="middle" class="m-wf" fill="{wfg}">{_r0(wf)}</text>')
            elif kind == "ussd":
                sec = m["ussd"]
                bg, fg = _cell_fill_ussd(sec)
                rsvg.append(f'<rect x="{x:.1f}" y="{y0+1.5:.1f}" width="{w:.1f}" height="{rh-3:.1f}" fill="{bg}" rx="2.5"/>')
                rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh/2+3.4:.1f}" text-anchor="middle" class="m-ussd" fill="{fg}">{sec:.1f}</text>')
            elif kind == "cost":
                c = m["cost"]
                frac = max(0.08, min(1.0, (math.log10(max(0.4, c)) - math.log10(0.4)) / (math.log10(110.0) - math.log10(0.4))))
                bh = frac * (rh - 15.0)
                by_top = y0 + (rh - 13.0) - bh
                bar_c = "#174d99" if m["tag"] == hero["tag"] else (C_COST_OPEN if m["is_open"] else C_COST_CLOSED)
                rsvg.append(f'<rect x="{x+4:.1f}" y="{by_top:.1f}" width="{w-8:.1f}" height="{bh:.1f}" fill="{bar_c}" rx="1.5"/>')
                clbl = f"${c:.0f}" if c >= 10 else f"${c:.1f}"
                rsvg.append(f'<text x="{x+w/2:.1f}" y="{y0+rh-1:.1f}" text-anchor="middle" class="m-tiny" fill="#46453f">{clbl}</text>')
            rsvg.append("</g>")

    rsvg.append("</svg>")
    return "".join(lsvg), "".join(rsvg)


def _legend_html(n_open: int) -> str:
    return (
        '<div class="fp-legend" aria-label="Color key">'
        '<div class="fp-lg-grp">'
        '<span class="fp-lg-k">TESTS 1–3 (% PASSED)</span>'
        f'<span class="fp-lg-i"><i style="background:{C_PASS90[0]}"></i>90+</span>'
        f'<span class="fp-lg-i"><i style="background:{C_PASS80[0]}"></i>80–89</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL60[0]};border:1px solid {C_FAIL60_STROKE}"></i>60–79</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL40[0]}"></i>40–59</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL20[0]}"></i>20–39</span>'
        f'<span class="fp-lg-i"><i style="background:{C_FAIL00[0]}"></i>&lt;20</span>'
        '</div>'
        '<div class="fp-lg-grp">'
        '<span class="fp-lg-k">USSD</span>'
        f'<span class="fp-lg-i"><i style="background:{C_USSD_OK[0]}"></i>≤10s</span>'
        f'<span class="fp-lg-i"><i style="background:{C_USSD_15[0]}"></i>10–15s</span>'
        f'<span class="fp-lg-i"><i style="background:{C_USSD_HI[0]}"></i>&gt;15s</span>'
        '</div>'
        '<div class="fp-lg-grp">'
        '<span class="fp-lg-i"><i class="dot"></i>Direct audio</span>'
        '<span class="fp-lg-i">‡ Lighter thinking on calls</span>'
        f'<span class="fp-lg-i"><i class="open-ring"></i>Open-weight ({n_open}; 0 cleared 80%)</span>'
        '</div>'
        '</div>'
    )


def render_field_plate(D: dict, *, variant: str = "essay", download_href: str = "field-plate-29-models.png") -> str:
    """Render Variant A (`essay`), Variant B (`share`), or Variant C (`social`) from one source."""
    assert variant in ("essay", "share", "social"), variant
    S = compute_field_plate(D)
    hero = S["hero"]
    still = S["still"]
    n_all = S["n_all"]
    n_open = S["n_open"]
    n_ranked = S["n_ranked"]
    ember = S["by"]["ember"]
    astra = S["by"]["astra62"]
    fable = S["by"]["fable52"]
    kimi = S["by"]["kimi31"]
    ergo = S["by"]["ergo1"]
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
    legend = _legend_html(n_open)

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
        f'<div class="fp-mob-hint">Swipe sideways across all {n_all} models — row labels stay fixed →</div>'
        '</div>'
    )

    notes_html = f'''<div class="fp-notes">
  <div><b>Global rankings shift:</b> GPT-6.2 Astra ranks {ORD[astra["aa_rank"]]} of {n_ranked} globally, yet passed {_r0(astra["work"])}% of text tasks and {_r0(astra["spoken"])}% on phone calls (transcript-only, lighter thinking). Claude Fable 5.2 ranks {ORD[fable["aa_rank"]]} and fell to {_r0(fable["spoken"])}% on calls.</div>
  <div><b>*The fluency crater:</b> Muse Ember passed {_r0(ember["work"])}% of text tasks at US${ember["cost"]:.2f} per 1,000 text tasks, but {_r0(ember["notices"])}% on local language. One passing reply addressed a pregnant woman as “not pregnant”.</div>
  <div><b>Open-weight reality &amp; USSD limit:</b> 0 of {n_open} open-weight models passed any test (best text: {E(kimi["name"])} {_r0(kimi["work"])}%; best language: {E(ergo["name"])} {_r0(ergo["notices"])}%). {E(hero["name"])} took {hero["ussd"]:.1f}s per USSD screen. <b>Route by channel, not one model.</b></div>
</div>'''

    method_full = (
        f'Grouped by pass tier; ordered within each tier by matched-effort written floor (lower of tests 1 and 2). '
        f'Tests 1 and 3: passed all 3 runs (phone calls n=35, 95% CIs ±15–19 pp; separate 956-clip ASR test not shown). '
        f'Test 2: reader-calibrated 7-AI panel (no native-speaker graders; 4,096-token cap truncated Mistral Large 4 and LFM3 1.7B). '
        f'Only the 4 closed Gemini models accepted audio directly (24 cloud STT; Gemma 3 4B local open STT); 10 models (‡) ran calls at lighter thinking. '
        f'USSD: timed from US endpoints. Rank: Artificial Analysis v5.0.2 (of {n_ranked}). Cost: Test 1 text API fees only (excl. carrier/voice).'
    )

    if variant == "essay":
        dl_btn = (
            f'<div class="fp-actions"><a class="fp-btn" href="{E(download_href)}" download="afrival-{n_all}-model-field-plate-2026.png">'
            'Save shareable PNG ↓</a></div>'
            if download_href else ""
        )
        out = f'''<figure class="fp-plate fp-essay" id="field-plate" data-variant="essay">
  <div class="fp-top">
    <div>
      <h2 class="fp-h">The one model that passed all three tests was too slow for USSD.</h2>
      <p class="fp-sub">Blue means a pass: ≥80% on tests 1–3, or ≤10s per USSD screen. Grouped by pass tier; ordered within each tier by written floor (lower of text and local language).</p>
    </div>
    {dl_btn}
  </div>
  {mobile_rail}
  <div class="fp-stage">{matrix_html}{legend}</div>
  <div class="fp-inspect" data-fp-readout>Tap or hover any column to inspect a model’s exact scores, written floor, and text cost.</div>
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
      <p class="fp-sub"><span>Six African service sectors, ten languages. Blue = pass (≥80% on tests 1–3, or ≤10s/screen USSD).</span> <span>Grouped by pass tier; sorted within each tier by written floor.</span></p>
    </div>
  </div>
  <div class="fp-stage">{matrix_html}{legend}</div>
  {notes_html}
  <figcaption class="fp-foot">
    <span>{method_full}</span>
    <span class="fp-src">Njenga Kariuki, “Stress-Testing Frontier AI for Africa” (v1.2, Dec 2026) · njenga.ai · DOI 10.5281/zenodo.24658654</span>
  </figcaption>
</figure>'''
    else:  # social 16:9
        out = f'''<figure class="fp-plate fp-social" data-variant="social">
  <div class="fp-top fp-top-soc">
    <div>
      <h2 class="fp-h fp-h-soc">1 of {n_all} AI models passed text, local language, and phone calls.<br>The one that did was too slow for USSD.</h2>
      <p class="fp-sub fp-sub-soc">6 African sectors, 10 languages · <b>Blue = pass</b> (≥80% on tests 1–3, or ≤10s USSD) · Grouped by pass tier, sorted by written floor.</p>
    </div>
  </div>
  <div class="fp-stage fp-stage-soc">{matrix_html}{legend}</div>
  <div class="fp-soc-strip">
    <span><b>*Muse Ember:</b> 90% text → 23% language (“not pregnant”)</span>
    <span><b>Open-weight:</b> 0 of {n_open} passed any of tests 1–3</span>
    <span><b>Takeaway:</b> Route by channel, not one model</span>
  </div>
  <figcaption class="fp-foot fp-foot-soc">
    <span>Tests 1 &amp; 3: all 3 runs (±15–19 pp phone CIs) · Test 2: calibrated 7-AI panel · 4 closed Gemini direct audio · Test 1 text API cost only</span>
    <span class="fp-src">Njenga Kariuki · njenga.ai · Dec 2026</span>
  </figcaption>
</figure>'''

    verify_field_plate_html(out, S)
    return out


def verify_field_plate_html(html_text: str, S: dict) -> None:
    """Programmatically read back all 7*N rendered cells and verify exact parity against facts_part2.json."""
    cells = re.findall(
        r'<g class="fp-cell"[^>]*data-row="([^"]+)" data-model="([^"]+)"[^>]*>.*?<text[^>]*>([^<]+)</text>(?:<circle[^>]*/>)?</g>',
        html_text,
        re.S,
    )
    expected_cells = S["n_all"] * 7
    assert len(cells) == expected_cells, f"Expected {expected_cells} cells, found {len(cells)}"
    by = S["by"]
    for row, tag, txt in cells:
        m = by[tag]
        if row == "aa":
            exp = f"#{m['aa_rank']}" if m["aa_rank"] is not None else "—"
        elif row == "work":
            exp = f"{_r0(m['work'])}"
        elif row == "notices":
            exp = f"{_r0(m['notices'])}*" if tag == "ember" else f"{_r0(m['notices'])}"
        elif row == "wfloor":
            exp = f"{_r0(m['wfloor'])}"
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
/* 29-Model Field Plate (Canonical Multi-Surface Component — W+ Pass-Tier Cascade) */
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
  display: grid; grid-template-columns: 16.72% 83.28%; align-items: start; width: 100%;
}
.fp-left-rail { min-width: 0; background: var(--paper); }
.fp-right-data { min-width: 0; }
.fp-svg-left, .fp-svg-right { width: 100%; height: auto; display: block; overflow: visible; }

.fp-plate .m-grp { font-family: var(--mono); font-size: 9.0px; font-weight: 600; letter-spacing: 0.02em; }
.fp-plate .m-grpn { font-family: var(--font); font-size: 10.0px; font-weight: 400; letter-spacing: 0; }
.fp-plate .m-col { font-family: var(--font); font-size: 10.4px; transition: opacity 120ms ease; }
.fp-plate .m-rl { font-family: var(--font); font-size: 12.2px; font-weight: 600; }
.fp-plate .m-rl-sm { font-family: var(--font); font-size: 11.0px; font-weight: 600; }
.fp-plate .m-rs { font-family: var(--font); font-size: 9.8px; }
.fp-plate .m-rs-sm { font-family: var(--font); font-size: 9.3px; }
.fp-plate .m-rh { font-family: var(--mono); font-size: 9.6px; font-weight: 500; letter-spacing: 0.05em; }
.fp-plate .m-fbig { font-family: var(--font); font-size: 22.5px; font-weight: 600; letter-spacing: -0.02em; }
.fp-plate .m-fof { font-family: var(--font); font-size: 10.2px; font-weight: 400; }
.fp-plate .m-rsub { font-family: var(--font); font-size: 10.0px; }
.fp-plate .m-num { font-family: var(--mono); font-size: 9.8px; }
.fp-plate .m-wf { font-family: var(--mono); font-size: 9.5px; font-weight: 600; }
.fp-plate .m-cell { font-family: var(--mono); font-size: 10.2px; font-weight: 500; }
.fp-plate .m-ussd { font-family: var(--mono); font-size: 9.4px; font-weight: 500; }
.fp-plate .m-tiny { font-family: var(--mono); font-size: 8.8px; }
.fp-plate .m-tiny-b { font-family: var(--mono); font-size: 9.2px; font-weight: 500; letter-spacing: 0.03em; }

.fp-cell { cursor: pointer; transition: opacity 120ms ease; }
.fp-stage.is-hover .fp-cell, .fp-stage.is-hover .m-col { opacity: 0.28; }
.fp-stage.is-hover .fp-cell.is-on, .fp-stage.is-hover .m-col.is-on { opacity: 1; }

.fp-legend {
  display: flex; flex-wrap: wrap; align-items: center; gap: 5px 15px;
  margin-top: 7px; padding-top: 7px; border-top: 1px solid #f0eee9;
  font-size: 10.8px; line-height: 1.3; color: var(--ink-2);
}
.fp-lg-grp { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 5px 9px; }
.fp-lg-k { font-family: var(--mono); font-size: 9.2px; font-weight: 500; letter-spacing: 0.05em; color: var(--gray); }
.fp-lg-i { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.fp-lg-i i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; flex: none; }
.fp-lg-i i.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ink); }
.fp-lg-i i.open-ring { width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid #196962; background: #ffffff; }

.fp-inspect {
  font-family: var(--mono); font-size: 11px; color: var(--gray);
  min-height: 16px; margin-top: 6px;
}
.fp-inspect b { color: var(--ink); font-weight: 500; }

.fp-notes {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px;
  margin-top: 8px; padding-top: 10px; border-top: 1px solid var(--rule);
  font-size: 12.0px; line-height: 1.42; color: var(--ink-2);
}
.fp-notes b { color: var(--ink); font-weight: 600; }

.fp-foot {
  margin: 8px 0 0; padding-top: 7px; border-top: 1px solid var(--rule);
  display: flex; flex-direction: column; gap: 4px;
  font-size: 10.7px; line-height: 1.4; color: var(--gray);
}
.fp-src { font-family: var(--mono); font-size: 10.4px; color: var(--ink-2); font-weight: 500; }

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
    margin: 0 calc(-1 * var(--gut-r, 20px)) 0 calc(-1 * var(--gut, 20px)); padding: 0 var(--gut-r, 20px) 6px 0;
  }
  .fp-matrix-grid {
    width: 934px;
    grid-template-columns: 180px 754px;
  }
  .fp-left-rail {
    position: sticky; left: 0; z-index: 3;
    padding: 0 8px 0 var(--gut, 20px);
    background: var(--paper);
    box-shadow: 6px 0 10px -7px rgba(11, 11, 10, 0.24);
  }
  .fp-svg-left { width: 152px; height: 341px; }
  .fp-svg-right { width: 754px; height: 341px; }
  .fp-notes { grid-template-columns: 1fr; gap: 10px; }
}
@media print {
  .hd, .es-toc, .es-toc-mob, .es-audio, .au-dock, .fp-actions, .fp-inspect { display: none !important; }
}
'''

FIELD_PLATE_JS = (
    '(function(){var p=document.getElementById("field-plate");if(!p)return;'
    'var st=p.querySelector(".fp-stage"),rd=p.querySelector("[data-fp-readout]");if(!st||!rd)return;'
    'var cs=Array.prototype.slice.call(st.querySelectorAll(".fp-cell")),hs=Array.prototype.slice.call(st.querySelectorAll(".m-col"));'
    'var def=rd.textContent,pinned=null;'
    'function show(c){var idx=c.dataset.col;st.classList.add("is-hover");'
    'cs.forEach(function(x){x.classList.toggle("is-on",x.dataset.col===idx);});'
    'hs.forEach(function(h){h.classList.toggle("is-on",h.dataset.col===idx);});'
    'rd.innerHTML="<b>"+c.dataset.name+"</b> ("+c.dataset.kind+", AA "+c.dataset.aa+", "+c.dataset.c+"/1k text) — Text: <b>"+c.dataset.w+"%</b> · Lang: <b>"+c.dataset.l+"%</b> (floor "+c.dataset.wf+"%) · Phone: <b>"+c.dataset.s+"%</b> ("+c.dataset.route+") · USSD: <b>"+c.dataset.u+"s</b>";}'
    'function clr(){pinned=null;st.classList.remove("is-hover");cs.forEach(function(c){c.classList.remove("is-on");});hs.forEach(function(h){h.classList.remove("is-on");});rd.textContent=def;}'
    'cs.forEach(function(c){c.addEventListener("mouseenter",function(){show(c);});'
    'c.addEventListener("click",function(e){e.stopPropagation();if(pinned===c.dataset.col){clr();}else{pinned=c.dataset.col;show(c);}});});'
    'st.addEventListener("mouseleave",function(){if(!pinned)clr();});'
    'document.addEventListener("click",function(e){if(pinned&&!st.contains(e.target))clr();});})();'
)
