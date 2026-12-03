"""Publication-grade Line 2.0 vector SVG figure suite for the Working Paper (v1.1).

Design grammar (Decisions D1, D2, D4):
- Pure Carbon Ink (#111316) for delivered / passing / primary signal.
- Survey Amber (#A85600) + 45° diagonal hatching for limits, stopped/failed runs,
  mirage drops, and timeout breaches (3.54:1 native grayscale contrast vs. Carbon,
  WCAG AA >= 4.5:1 text contrast asserted at build time, CVD-safe and 600 DPI B&W-safe).
- Redundant non-color encoding everywhere: solid vs. hatched bars, closed ● vs. open ◇,
  hollow origin rings → directional arrowheads → solid endpoints, and 95% CI whiskers.
- Every plotted coordinate is computed directly from `facts_part2.json` via `pub_data.load()`.
"""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP
from html import escape as E

# Canonical Line 2.0 C1 Publication Tokens
INK = "#111316"
INK2 = "#3C3F45"
INK3 = "#65686E"
SLATE = "#4E525A"
MUTED = "#7D7970"
RULE = "#DDD9D0"
RULE_S = "#B5B0A5"
STONE = "#E8E4DC"
PAPER2 = "#F3F1EC"
WHITE = "#FFFFFF"

AMBER = "#A85600"
AMBER_DEEP = "#7D3B00"
AMBER_MID = "#DF9B56"
AMBER_SOFT = "#F6E3CC"
AMBER_WASH = "#FBF2E6"
AMBER_LINE = "#DEC09A"
AMBER_DARK_TEXT = "#4D2600"

FONT_SANS = "'IBM Plex Sans', 'Noto Sans', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
FONT_MONO = "'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

# Shared SVG hatch patterns (unique IDs prefixed per figure to avoid DOM collisions)
def hatch_defs(prefix: str) -> str:
    h_pitch = 7 if prefix == "f1" else 6
    h_sw = "1.05" if prefix == "f1" else "1.6"
    return (
        "<defs>"
        f'<pattern id="{prefix}-hatch-amber" width="{h_pitch}" height="{h_pitch}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="{h_pitch}" height="{h_pitch}" fill="{AMBER_WASH}"/>'
        f'<line x1="0" y1="0" x2="0" y2="{h_pitch}" stroke="{AMBER}" stroke-width="{h_sw}"/>'
        "</pattern>"
        f'<pattern id="{prefix}-hatch-amber-dense" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="5" height="5" fill="{AMBER_DEEP}"/>'
        f'<line x1="0" y1="0" x2="0" y2="5" stroke="rgba(255,255,255,0.22)" stroke-width="1.2"/>'
        "</pattern>"
        f'<pattern id="{prefix}-hatch-slate" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="6" height="6" fill="{PAPER2}"/>'
        f'<line x1="0" y1="0" x2="0" y2="6" stroke="{RULE_S}" stroke-width="1.3"/>'
        "</pattern>"
        f'<marker id="{prefix}-arr-ink" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M0,1 L7,4 L0,7 z" fill="{INK}"/>'
        "</marker>"
        f'<marker id="{prefix}-arr-amber" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M0,1 L7,4 L0,7 z" fill="{AMBER}"/>'
        "</marker>"
        "</defs>"
    )


def r0(x: float) -> int:
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _rel_lum(hex_c: str) -> float:
    h = hex_c.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    lin = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast(c1: str, c2: str) -> float:
    l1, l2 = _rel_lum(c1), _rel_lum(c2)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _wrap_fig(num: int, svg: str, caption: str, cls: str = "") -> str:
    return (
        f'<figure class="pf {cls}" id="fig-{num}">'
        f'<div class="pf-plate" role="region" tabindex="0" aria-labelledby="fig-{num}-cap">{svg}</div>'
        f'<p class="pf-scroll-hint" aria-hidden="true">Swipe horizontally to inspect full figure →</p>'
        f'<figcaption class="pf-cap" id="fig-{num}-cap"><b>Figure {num}.</b> {caption}</figcaption>'
        "</figure>"
    )


def _aa_rank_map(models: list[dict]) -> dict[str, str]:
    scored = sorted([m for m in models if m["aa"] is not None], key=lambda m: (-m["aa"], m["name"]))
    out: dict[str, str] = {}
    for i, m in enumerate(scored):
        j = i
        while j > 0 and abs(scored[j - 1]["aa"] - m["aa"]) < 1e-9:
            j -= 1
        out[m["tag"]] = f"#{j + 1}"
    return out


# ============================================================================
# FIGURE 1 — THE 29-MODEL FIELD PLATE (W+ UNIFIED PASS-TIER CASCADE, LINE 2.0 C1)
# ============================================================================
def _cell_style_pct(v: float) -> tuple[str, str, str, bool, bool]:
    """Return (fill, text_color, stroke, bold, hatched) with strict Line 2.0 B&W monotonicity:
    ONLY passing (>=80%) cells are dark Carbon with white text; all failing (<80%) cells stay light/hatched with dark ink.
    """
    if v >= 90.0:
        bg, fg, st, bd, hat = INK, WHITE, INK, True, False
    elif v >= 80.0:
        bg, fg, st, bd, hat = "#363B42", WHITE, "#363B42", True, False
    elif v >= 60.0:
        bg, fg, st, bd, hat = STONE, INK, "#C5BEB2", False, False
    elif v >= 40.0:
        bg, fg, st, bd, hat = AMBER_SOFT, AMBER_DARK_TEXT, AMBER_LINE, False, False
    elif v >= 20.0:
        bg, fg, st, bd, hat = "#EAB77E", INK, "#C47520", False, False
    else:
        bg, fg, st, bd, hat = AMBER_WASH, AMBER_DEEP, AMBER, True, True
    assert _contrast(bg, fg) >= 4.5, f"Low contrast {bg}/{fg}: {_contrast(bg, fg):.2f}"
    return bg, fg, st, bd, hat


def _cell_style_ussd(s: float) -> tuple[str, str, str, bool, bool]:
    if s <= 10.0:
        bg, fg, st, bd, hat = PAPER2, INK, RULE_S, False, False
    elif s <= 15.0:
        bg, fg, st, bd, hat = "#EAB77E", INK, AMBER, True, False
    else:
        bg, fg, st, bd, hat = AMBER_WASH, AMBER_DEEP, AMBER_DEEP, True, True
    assert _contrast(bg, fg) >= 4.5, f"Low USSD contrast {bg}/{fg}: {_contrast(bg, fg):.2f}"
    return bg, fg, st, bd, hat


def _fmt_cost_short(c: float) -> str:
    if c >= 10.0:
        return f"${r0(c)}"
    return f"${c:.1f}"


def fig_field_plate(D: dict, num: int, cap: str) -> str:
    raw_master = D["facts"].get("master_models") or D["facts"]["master_28_models"]
    raw_name_by_tag = {r["model"]: r["name"] for r in raw_master}
    models = []
    for m in D["models"]:
        t, l, p = float(m["typed"]), float(m["notices"]), float(m["calls"])
        p1, p2, p3 = t >= 80.0, l >= 80.0, p >= 80.0
        models.append({
            **m,
            "name": raw_name_by_tag.get(m["tag"], m["name"]),
            "is_open": str(m["weights"]).lower() == "open",
            "wfloor": min(t, l),
            "p1": p1,
            "p2": p2,
            "p3": p3,
            "pcnt": int(p1) + int(p2) + int(p3),
        })

    aa_map = _aa_rank_map(models)
    n_ranked = len(aa_map)

    g_all3 = [m for m in models if m["pcnt"] == 3]
    g_two_12 = sorted([m for m in models if m["pcnt"] == 2 and m["p1"] and m["p2"]], key=lambda m: (-m["wfloor"], -m["typed"], m["name"]))
    g_two_13 = sorted([m for m in models if m["pcnt"] == 2 and not (m["p1"] and m["p2"])], key=lambda m: (-m["wfloor"], -m["typed"], m["name"]))
    g_two = g_two_12 + g_two_13
    g_t_only = sorted([m for m in models if m["pcnt"] == 1 and m["p1"]], key=lambda m: (-m["wfloor"], -m["typed"], m["name"]))
    g_l_only = sorted([m for m in models if m["pcnt"] == 1 and m["p2"]], key=lambda m: (-m["wfloor"], -m["notices"], m["name"]))
    g_zero = sorted([m for m in models if m["pcnt"] == 0], key=lambda m: (-m["wfloor"], -m["typed"], -m["notices"], m["name"]))

    ordered = g_all3 + g_two + g_t_only + g_l_only + g_zero
    n_all = len(ordered)
    n_closed = sum(1 for m in ordered if not m["is_open"])
    n_open = sum(1 for m in ordered if m["is_open"])

    for grp_name, grp in (("All 3", g_all3), ("Passed 2", g_two), ("Text only", g_t_only), ("Lang only", g_l_only), ("Passed 0", g_zero)):
        vals = [m["wfloor"] for m in grp]
        assert vals == sorted(vals, reverse=True), f"Non-monotonic wfloor in {grp_name}: {vals}"

    # Exact cumulative survivors at 80% / 10s
    s1 = sum(1 for m in ordered if m["p1"])
    s2 = sum(1 for m in ordered if m["p1"] and m["p2"])
    s3 = sum(1 for m in ordered if m["p1"] and m["p2"] and m["p3"])
    s4 = sum(1 for m in ordered if m["p1"] and m["p2"] and m["p3"] and m["ussd"] <= 10.0)
    assert (s1, s2, s3, s4) == (9, 4, 1, 0)
    assert all(m["p1"] and m["p2"] for m in ordered[:4])
    assert all(m["p1"] for m in ordered[:9])

    i0 = 0
    i1 = len(g_all3)
    i2 = i1 + len(g_two)
    i3 = i2 + len(g_t_only)
    i4 = i3 + len(g_l_only)
    n_zero_closed = sum(1 for m in g_zero if not m["is_open"])
    n_zero_open = sum(1 for m in g_zero if m["is_open"])
    groups = [
        (i0, i1 - 1, "All 3", "", INK),
        (i1, i2 - 1, f"Passed 2 ({len(g_two)})", "", INK),
        (i2, i3 - 1, f"Text only ({len(g_t_only)})", "", INK2),
        (i3, i4 - 1, f"Lang only ({len(g_l_only)})", "", INK2),
        (i4, n_all - 1, f"Passed 0 of 3 ({len(g_zero)})", f"{n_zero_closed} closed · all {n_zero_open} ○ open-weight", AMBER),
    ]

    W, H = 960, 496
    x_lbl = 4
    x0 = 160
    gap_x = 1.4
    group_gap = 7.5
    n_breaks = len(groups) - 1
    right_rail_w = 104.0
    usable_w = W - x0 - right_rail_w - n_breaks * group_gap - (n_all - 1) * gap_x
    cw = usable_w / float(n_all)

    break_starts = {g[0] for g in groups[1:]}
    col_x: list[float] = []
    cur = float(x0)
    for i in range(n_all):
        if i in break_starts:
            cur += group_gap
        col_x.append(cur)
        cur += cw + gap_x
    x_end = col_x[-1] + cw
    x_stand = x_end + 14.0

    y_grp = 16
    y_hdr = 132
    y_aa = 138
    aa_h = 19
    y_r1 = 163
    rh = 33
    rgap = 5.5
    y_r2 = y_r1 + rh + rgap
    y_wf = y_r2 + rh + 4.5
    wf_h = 20
    y_r3 = y_wf + wf_h + 6.5
    y_div_u = y_r3 + rh + 6.5
    y_r4 = y_div_u + 6.5
    y_cost_top = y_r4 + rh + 10
    cost_h = 30
    y_cost_bot = y_cost_top + cost_h
    y_leg = y_cost_bot + 48

    parts = [
        f'<svg class="pf-svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="f1-t" aria-describedby="f1-d" focusable="false" xmlns="http://www.w3.org/2000/svg">',
        f'<title id="f1-t">{n_all}-Model Field Plate across three accuracy tests and USSD speed</title>',
        f'<desc id="f1-d">Unified matrix of {n_closed} closed and {n_open} open-weight AI models grouped into five pass tiers and ordered within each tier by written floor (lower of text tasks and local-language notices), showing Global AA rank, 180 text tasks, 90 reader-calibrated notices, written floor, 35 phone-call tasks, median USSD screen speed, and log Test 1 text API cost per 1,000 tasks. Survivors drop {s1} to {s2} to {s3} across tests 1 to 3, and {s4} of {n_all} also stay within 10 seconds on USSD.</desc>',
        hatch_defs("f1"),
        f'<rect width="{W}" height="{H}" fill="{WHITE}"/>',
    ]

    # 5-bracket pass-tier header rules and dashed vertical separators
    for gi, (g0_i, g1_i, glbl, gsub, gcol) in enumerate(groups):
        gx0 = col_x[g0_i]
        gx1 = col_x[g1_i] + cw
        parts.append(f'<line x1="{gx0:.1f}" y1="{y_grp + 7.5}" x2="{gx1:.1f}" y2="{y_grp + 7.5}" stroke="{gcol}" stroke-width="1.5"/>')
        sub_part = f' <tspan font-weight="400" fill="{INK3}">{E(gsub)}</tspan>' if gsub else ""
        parts.append(f'<text x="{gx0:.1f}" y="{y_grp}" font-family="{FONT_SANS}" font-size="9.2" font-weight="600" fill="{gcol}">{E(glbl)}{sub_part}</text>')
        if gi > 0:
            prev_end = col_x[g0_i - 1] + cw
            x_mid = (prev_end + gx0) / 2.0
            parts.append(f'<line x1="{x_mid:.1f}" y1="{y_aa}" x2="{x_mid:.1f}" y2="{y_cost_bot + 13}" stroke="{RULE_S}" stroke-width="0.9" stroke-dasharray="3,3"/>')

    # Horizontal dashed split separating the 3 accuracy tests from the added USSD speed limit
    parts.append(f'<line x1="{x_lbl}" y1="{y_div_u:.1f}" x2="{W - 6}" y2="{y_div_u:.1f}" stroke="{RULE_S}" stroke-width="1" stroke-dasharray="3,3"/>')

    # Right-hand Cumulative pass header
    parts.append(f'<text x="{x_stand:.1f}" y="{y_aa + 13}" font-family="{FONT_SANS}" font-size="9.0" font-weight="600" fill="{INK3}">Cumulative pass</text>')

    # Angled column labels + hollow ○ open-weight markers + ‡ lighter-thinking daggers
    hi_bold = {"neon4", "fable52", "astra62", "kimi31", "ergo1"}
    for i, m in enumerate(ordered):
        cx = col_x[i] + cw / 2.0
        fill = AMBER if m["tag"] == "ember" else (SLATE if m["is_open"] else INK)
        fw = "600" if (m["tag"] in hi_bold or m["tag"] == "ember") else "400"
        disp_name = m["name"] + ("‡" if m.get("spoken_effort_mismatch") else "")
        if m["is_open"]:
            parts.append(f'<circle cx="{cx:.1f}" cy="{y_hdr - 2.0:.1f}" r="2.8" fill="{WHITE}" stroke="{SLATE}" stroke-width="1.35"/>')
            name_y = y_hdr - 7.8
        else:
            name_y = y_hdr - 2.2
        parts.append(
            f'<text x="{cx + 2.0:.1f}" y="{name_y:.1f}" font-family="{FONT_SANS}" font-size="9.8" font-weight="{fw}" fill="{fill}" '
            f'transform="rotate(-48 {cx + 2.0:.1f} {name_y:.1f})">{E(disp_name)}</text>'
        )

    # Row labels on left
    def row_label(y_top: float, h: float, title: str, sub: str) -> None:
        cy = y_top + h / 2.0
        parts.append(f'<text x="{x_lbl}" y="{cy - 2.5:.1f}" font-family="{FONT_SANS}" font-size="10.6" font-weight="600" fill="{INK}">{E(title)}</text>')
        parts.append(f'<text x="{x_lbl}" y="{cy + 9.8:.1f}" font-family="{FONT_SANS}" font-size="8.8" fill="{INK3}">{E(sub)}</text>')

    parts.append(f'<text x="{x_lbl}" y="{y_aa + 8.5}" font-family="{FONT_SANS}" font-size="9.8" font-weight="600" fill="{INK2}">Global rank</text>')
    parts.append(f'<text x="{x_lbl}" y="{y_aa + 18.5}" font-family="{FONT_SANS}" font-size="8.6" fill="{INK3}">Artificial Analysis · of {n_ranked}</text>')
    row_label(y_r1, rh, "1. Text tasks", "180 tasks · automated only")
    row_label(y_r2, rh, "2. Local language", "90 notices (am, yo, rw; cal.)")
    parts.append(f'<text x="{x_lbl}" y="{y_wf + 8.5}" font-family="{FONT_SANS}" font-size="9.4" font-weight="600" fill="{INK2}">Written floor <tspan font-weight="400" font-size="8.4" fill="{INK3}">(sort key)</tspan></text>')
    parts.append(f'<text x="{x_lbl}" y="{y_wf + 18.0}" font-family="{FONT_SANS}" font-size="8.3" fill="{INK3}">min(tests 1 &amp; 2)</text>')
    row_label(y_r3, rh, "3. Phone calls", "35 calls (ha, sw; ±15–19 pp)")
    row_label(y_r4, rh, "+ USSD speed", "median s/screen (≤10 s)")
    parts.append(f'<text x="{x_lbl}" y="{y_cost_top + 12}" font-family="{FONT_SANS}" font-size="10.0" font-weight="600" fill="{INK}">Text cost / 1k</text>')
    parts.append(f'<text x="{x_lbl}" y="{y_cost_top + 23}" font-family="{FONT_SANS}" font-size="8.6" fill="{INK3}">API fee only (US$, log)</text>')

    # Cost log scale bounds
    min_c, max_c = 0.45, 110.0
    log_min, log_max = math.log10(min_c), math.log10(max_c)

    # Draw all 29 columns
    for i, m in enumerate(ordered):
        x = col_x[i]
        cx = x + cw / 2.0
        # Row 0: AA rank
        rk = aa_map.get(m["tag"], "—")
        rk_fw = "600" if rk in ("#1", "#2", "#3") else "400"
        rk_fill = INK if rk in ("#1", "#2", "#3") else INK3
        parts.append(f'<rect x="{x:.1f}" y="{y_aa}" width="{cw:.2f}" height="{aa_h}" rx="2" fill="{PAPER2}"/>')
        parts.append(f'<text x="{cx:.1f}" y="{y_aa + 13.0}" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.6" font-weight="{rk_fw}" fill="{rk_fill}">{rk}</text>')

        # Rows 1 & 2: Text & Local language
        for row_idx, (y_row, val) in enumerate(((y_r1, m["typed"]), (y_r2, m["notices"])), 1):
            bg, fg, st, bd, hat = _cell_style_pct(val)
            fill_use = "url(#f1-hatch-amber)" if hat else bg
            sw_use = "1.1" if hat else "0.7"
            parts.append(f'<rect x="{x:.1f}" y="{y_row:.1f}" width="{cw:.2f}" height="{rh}" rx="2.5" fill="{fill_use}" stroke="{st}" stroke-width="{sw_use}"/>')
            lbl = f"{r0(val)}" + ("*" if (row_idx == 2 and m["tag"] == "ember") else "")
            if hat:
                parts.append(
                    f'<text x="{cx:.1f}" y="{y_row + rh / 2 + 3.6:.1f}" text-anchor="middle" '
                    f'font-family="{FONT_MONO}" font-size="9.4" font-weight="600" fill="{fg}" '
                    f'paint-order="stroke" stroke="{AMBER_WASH}" stroke-width="3.0">{lbl}</text>'
                )
            else:
                parts.append(
                    f'<text x="{cx:.1f}" y="{y_row + rh / 2 + 3.6:.1f}" text-anchor="middle" '
                    f'font-family="{FONT_MONO}" font-size="9.4" font-weight="{600 if bd else 500}" fill="{fg}">{lbl}</text>'
                )

        # Quiet Written Floor strip (strictly B&W-safe Line 2.0 C1)
        wf = m["wfloor"]
        wbg = "#E4E6EA" if wf >= 80.0 else (AMBER_WASH if wf < 20.0 else PAPER2)
        wst = "#363B42" if wf >= 80.0 else (AMBER_LINE if wf < 20.0 else RULE_S)
        wfg = INK if wf >= 80.0 else (AMBER_DEEP if wf < 20.0 else INK2)
        parts.append(f'<rect x="{x:.1f}" y="{y_wf:.1f}" width="{cw:.2f}" height="{wf_h}" rx="2" fill="{wbg}" stroke="{wst}" stroke-width="0.65"/>')
        parts.append(f'<text x="{cx:.1f}" y="{y_wf + 13.4:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.6" font-weight="600" fill="{wfg}">{r0(wf)}</text>')

        # Row 3: Phone calls
        bg, fg, st, bd, hat = _cell_style_pct(m["calls"])
        fill_use = "url(#f1-hatch-amber)" if hat else bg
        sw_use = "1.1" if hat else "0.7"
        parts.append(f'<rect x="{x:.1f}" y="{y_r3:.1f}" width="{cw:.2f}" height="{rh}" rx="2.5" fill="{fill_use}" stroke="{st}" stroke-width="{sw_use}"/>')
        if hat:
            parts.append(
                f'<text x="{cx:.1f}" y="{y_r3 + rh / 2 + 3.6:.1f}" text-anchor="middle" '
                f'font-family="{FONT_MONO}" font-size="9.4" font-weight="600" fill="{fg}" '
                f'paint-order="stroke" stroke="{AMBER_WASH}" stroke-width="3.0">{r0(m["calls"])}</text>'
            )
        else:
            parts.append(
                f'<text x="{cx:.1f}" y="{y_r3 + rh / 2 + 3.6:.1f}" text-anchor="middle" '
                f'font-family="{FONT_MONO}" font-size="9.4" font-weight="{600 if bd else 500}" fill="{fg}">{r0(m["calls"])}</text>'
            )
        if m["route"] == "direct_audio":
            dot_c = WHITE if m["calls"] >= 80.0 else INK
            parts.append(f'<circle cx="{x + cw - 4.2:.1f}" cy="{y_r3 + 5.2:.1f}" r="2.0" fill="{dot_c}"/>')

        # Row 4: USSD speed
        ubg, ufg, ust, ubd, uhat = _cell_style_ussd(m["ussd"])
        ufill = "url(#f1-hatch-amber)" if uhat else ubg
        usw = "1.2" if (m["ussd"] > 10.0) else "0.7"
        ufs = "7.5" if m["ussd"] >= 10.0 else "8.3"
        parts.append(f'<rect x="{x:.1f}" y="{y_r4:.1f}" width="{cw:.2f}" height="{rh}" rx="2.5" fill="{ufill}" stroke="{ust}" stroke-width="{usw}"/>')
        if uhat:
            parts.append(
                f'<text x="{cx:.1f}" y="{y_r4 + rh / 2 + 3.2:.1f}" text-anchor="middle" '
                f'font-family="{FONT_MONO}" font-size="{ufs}" font-weight="600" fill="{ufg}" '
                f'paint-order="stroke" stroke="{AMBER_WASH}" stroke-width="3.2">{m["ussd"]:.1f}</text>'
            )
        else:
            parts.append(
                f'<text x="{cx:.1f}" y="{y_r4 + rh / 2 + 3.2:.1f}" text-anchor="middle" '
                f'font-family="{FONT_MONO}" font-size="{ufs}" font-weight="{600 if ubd else 500}" fill="{ufg}">{m["ussd"]:.1f}</text>'
            )

        # Row 5: Log Test 1 text API cost bar + label (hollow-stroked bar for open-weight so 600 DPI B&W stays unmistakable)
        frac = max(0.08, min(1.0, (math.log10(max(m["cost"], min_c)) - log_min) / (log_max - log_min)))
        bh = frac * (cost_h - 4)
        by = y_cost_bot - bh
        if m["is_open"]:
            parts.append(f'<rect x="{x + 3.8:.1f}" y="{by:.1f}" width="{cw - 7.6:.1f}" height="{bh:.1f}" rx="1.5" fill="{PAPER2}" stroke="{SLATE}" stroke-width="1.0"/>')
        else:
            bar_c = INK if m["tag"] == "neon4" else SLATE
            parts.append(f'<rect x="{x + 3.8:.1f}" y="{by:.1f}" width="{cw - 7.6:.1f}" height="{bh:.1f}" rx="1.5" fill="{bar_c}"/>')
        parts.append(
            f'<text x="{cx:.1f}" y="{y_cost_bot + 10.5:.1f}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="7.4" fill="{INK3}">{_fmt_cost_short(m["cost"])}</text>'
        )

    # Highlight frame around Gemini 4 Neon (sole 3-gate survivor)
    nx = col_x[0] - 2.3
    parts.append(
        f'<rect x="{nx:.1f}" y="{y_aa - 3}" width="{cw + 4.6:.2f}" height="{y_cost_bot - y_aa + 17:.1f}" '
        f'rx="3.5" fill="none" stroke="{INK}" stroke-width="1.4"/>'
    )
    parts.append(
        f'<text x="{col_x[0]:.1f}" y="{y_cost_bot + 24.5:.1f}" font-family="{FONT_SANS}" font-size="8.6" font-weight="600" fill="{INK}">'
        f'▲ Sole model passing tests 1–3 ({ordered[0]["ussd"]:.1f} s on USSD, over 10 s limit)</text>'
    )

    # Right-hand STILL STANDING counts
    for y_row, cnt, sub, is_zero in (
        (y_r1, s1, "passed test 1", False),
        (y_r2, s2, "passed tests 1–2", False),
        (y_r3, s3, "passed all 3", False),
        (y_r4, s4, "also ≤10s on USSD", True),
    ):
        num_c = AMBER if is_zero else INK
        parts.append(
            f'<text x="{x_stand:.1f}" y="{y_row + 16.5:.1f}" font-family="{FONT_MONO}" font-size="15.5" font-weight="600" fill="{num_c}">'
            f'{cnt}<tspan font-family="{FONT_SANS}" font-size="9.5" font-weight="400" fill="{INK3}"> of {n_all}</tspan></text>'
        )
        parts.append(f'<text x="{x_stand:.1f}" y="{y_row + 29.0:.1f}" font-family="{FONT_SANS}" font-size="9.0" font-weight="{600 if is_zero else 400}" fill="{AMBER if is_zero else INK3}">{sub}</text>')

    # Two-line compact Legend strip at bottom (zero horizontal overflow at W=960)
    parts.append(f'<line x1="{x_lbl}" y1="{y_leg - 10}" x2="{W - 6}" y2="{y_leg - 10}" stroke="{RULE}" stroke-width="1"/>')
    lx = float(x_lbl)
    parts.append(f'<text x="{lx:.1f}" y="{y_leg + 4}" font-family="{FONT_SANS}" font-size="9.0" font-weight="600" fill="{INK2}">Tests 1–3 (%):</text>')
    lx += 70.0
    for bg, st, lbl, hat in (
        (INK, INK, "90+ pass", False),
        ("#363B42", "#363B42", "80–89 pass", False),
        (STONE, "#C5BEB2", "60–79", False),
        (AMBER_SOFT, AMBER_LINE, "40–59", False),
        ("#EAB77E", "#C47520", "20–39", False),
        ("url(#f1-hatch-amber)", AMBER, "<20", True),
    ):
        parts.append(f'<rect x="{lx:.1f}" y="{y_leg - 5}" width="9.5" height="9.5" rx="1.5" fill="{bg}" stroke="{st}" stroke-width="{"1.1" if hat else "0.7"}"/>')
        parts.append(f'<text x="{lx + 12.5:.1f}" y="{y_leg + 3.5}" font-family="{FONT_SANS}" font-size="8.8" fill="{INK2}">{lbl}</text>')
        lx += 15.0 + len(lbl) * 5.4 + 8.0
    lx += 8.0
    parts.append(f'<text x="{lx:.1f}" y="{y_leg + 4}" font-family="{FONT_SANS}" font-size="9.0" font-weight="600" fill="{INK2}">USSD:</text>')
    lx += 34.0
    for bg, st, lbl, hat in ((PAPER2, RULE_S, "≤10s", False), ("#EAB77E", AMBER, "10–15s", False), ("url(#f1-hatch-amber)", AMBER_DEEP, ">15s", True)):
        parts.append(f'<rect x="{lx:.1f}" y="{y_leg - 5}" width="9.5" height="9.5" rx="1.5" fill="{bg}" stroke="{st}" stroke-width="{"1.1" if hat else "0.7"}"/>')
        parts.append(f'<text x="{lx + 12.5:.1f}" y="{y_leg + 3.5}" font-family="{FONT_SANS}" font-size="8.8" fill="{INK2}">{lbl}</text>')
        lx += 14.5 + len(lbl) * 5.4 + 7.0

    # Legend Row 2: markers (Direct audio, lighter thinking, open-weight)
    y_leg2 = y_leg + 18
    lx2 = float(x_lbl)
    parts.append(f'<circle cx="{lx2 + 4.5:.1f}" cy="{y_leg2 - 0.5}" r="2.5" fill="{INK}"/>')
    parts.append(f'<text x="{lx2 + 12:.1f}" y="{y_leg2 + 3}" font-family="{FONT_SANS}" font-size="8.8" fill="{INK2}">Direct audio (4 Gemini; 25 cloud STT, Gemma 3 4B 0% both)</text>')
    lx2 += 332.0
    parts.append(f'<text x="{lx2:.1f}" y="{y_leg2 + 3}" font-family="{FONT_SANS}" font-size="8.8" fill="{INK2}">‡ Lighter thinking on phone calls (10 models)</text>')
    lx2 += 206.0
    parts.append(f'<circle cx="{lx2 + 4.5:.1f}" cy="{y_leg2 - 0.5}" r="2.8" fill="{WHITE}" stroke="{SLATE}" stroke-width="1.35"/>')
    parts.append(f'<text x="{lx2 + 12:.1f}" y="{y_leg2 + 3}" font-family="{FONT_SANS}" font-size="8.8" fill="{INK2}">Open-weight ({n_open} models; 0 cleared 80%; outlined cost bar)</text>')

    # Footnote for *Muse Ember
    parts.append(
        f'<text x="{x_lbl}" y="{y_leg2 + 20}" font-family="{FONT_SANS}" font-size="8.5" fill="{INK3}">'
        f'*Muse Ember passed 90% of text tasks at US$1.64/1k (Test 1 text API only) but 23% of local-language notices (and 7% after language audit of its passing text replies).</text>'
    )
    parts.append("</svg>")
    return _wrap_fig(num, "".join(parts), cap, cls="wide")


# ============================================================================
# FIGURE 2 — LANGUAGE AUDIT COLLAPSE WITH MODEL COST (LINE 2.0 CAL LINE-BARS)
# ============================================================================
def fig_language_audit(D: dict, num: int, cap: str) -> str:
    by = D["by"]
    rows = sorted(D["fluency"], key=lambda r: -r["before"])
    W = 740
    x_lbl = 4
    x0, x1 = 198, 608
    pw = x1 - x0
    y_hdr = 15
    y_leg = 34
    y_top = 56
    row_h = 36
    H = y_top + len(rows) * row_h + 32

    def sx(v: float) -> float:
        return x0 + (v / 45.0) * pw

    parts = [
        f'<svg class="pf-svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="f2-t" aria-describedby="f2-d" focusable="false" xmlns="http://www.w3.org/2000/svg">',
        '<title id="f2-t">Language audit of passing replies in Amharic, Yoruba, and Kinyarwanda</title>',
        '<desc id="f2-d">Six audited models comparing 3-run text passes before and after the reader-panel language audit alongside model cost per 1,000 tasks.</desc>',
        hatch_defs("f2"),
        f'<rect width="{W}" height="{H}" fill="{WHITE}"/>',
    ]

    # Visible scope header + Legend
    parts.append(f'<text x="{x_lbl}" y="{y_hdr}" font-family="{FONT_SANS}" font-size="10.8" font-weight="600" fill="{INK}">Amharic, Yoruba, and Kinyarwanda <tspan font-weight="400" fill="{INK3}">(45 tasks · 6 audited models · exact 3-run pass³)</tspan></text>')
    parts.append(f'<rect x="{x0}" y="{y_leg - 9}" width="12" height="10" rx="1.5" fill="{INK}"/>')
    parts.append(f'<text x="{x0 + 17}" y="{y_leg}" font-family="{FONT_SANS}" font-size="10.2" fill="{INK2}">Passed automated checks &amp; language audit</text>')
    parts.append(f'<rect x="{x0 + 245}" y="{y_leg - 9}" width="12" height="10" rx="1.5" fill="url(#f2-hatch-amber)" stroke="{AMBER}" stroke-width="1"/>')
    parts.append(f'<text x="{x0 + 262}" y="{y_leg}" font-family="{FONT_SANS}" font-size="10.2" fill="{INK2}">Passed automated checks only (failed audit)</text>')

    # Gridlines
    y_bot = y_top + len(rows) * row_h - 4
    for tk in (0, 15, 30, 45):
        gx = sx(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_top - 4}" x2="{gx:.1f}" y2="{y_bot}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_bot + 16}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" fill="{INK3}">{tk}</text>')
    parts.append(f'<text x="{sx(22.5):.1f}" y="{y_bot + 28}" text-anchor="middle" font-family="{FONT_SANS}" font-size="9.5" fill="{INK3}">Tasks passed on all three runs (of 45)</text>')

    # Rows
    for i, r in enumerate(rows):
        yc = y_top + i * row_h + row_h / 2 - 2
        cost = by[r["tag"]]["cost"]
        before, after = r["before"], r["after"]
        is_ember = r["tag"] == "ember"
        # Label + cost
        parts.append(f'<text x="{x_lbl}" y="{yc - 1:.1f}" font-family="{FONT_SANS}" font-size="11.5" font-weight="{600 if is_ember else 500}" fill="{AMBER if is_ember else INK}">{E(r["name"])}</text>')
        parts.append(f'<text x="{x_lbl}" y="{yc + 12:.1f}" font-family="{FONT_MONO}" font-size="9.2" fill="{INK3}">{E(r["maker"])} · US${cost:.2f}/1k</text>')

        bh = 14
        by_top = yc - bh / 2
        # Solid Carbon (passed audit)
        if after > 0:
            w_ok = sx(after) - x0
            parts.append(f'<rect x="{x0:.1f}" y="{by_top:.1f}" width="{w_ok:.1f}" height="{bh}" fill="{INK}"/>')
        # Hatched Amber (failed audit)
        if before > after:
            x_fail = sx(after)
            w_fail = sx(before) - x_fail
            parts.append(f'<rect x="{x_fail:.1f}" y="{by_top:.1f}" width="{w_fail:.1f}" height="{bh}" fill="url(#f2-hatch-amber)" stroke="{AMBER}" stroke-width="1"/>')
        # 2px Survey Amber datum line at split
        if after > 0 and before > after:
            x_sp = sx(after)
            parts.append(f'<line x1="{x_sp:.1f}" y1="{by_top - 3:.1f}" x2="{x_sp:.1f}" y2="{by_top + bh + 3:.1f}" stroke="{AMBER}" stroke-width="2"/>')

        # Right readout
        pct_after = (after / 45.0) * 100.0
        parts.append(
            f'<text x="{W - 4}" y="{yc + 4:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="11" '
            f'font-weight="{600 if is_ember else 500}" fill="{AMBER if is_ember else INK}">'
            f'{before} → {after} <tspan font-weight="400" fill="{INK3}">({pct_after:.1f}%)</tspan></text>'
        )

    parts.append("</svg>")
    return _wrap_fig(num, "".join(parts), cap)


# ============================================================================
# FIGURE 3 — 2D COST VS. WEAKEST-LINK RELIABILITY FRONTIER (ALL 28 MODELS)
# ============================================================================
def fig_cost_frontier(D: dict, num: int, cap: str) -> str:
    models = D["models"]
    n_all = len(models)
    n_ge80 = sum(1 for m in models if m["weakest"] >= 80.0)
    n_lt50 = sum(1 for m in models if m["weakest"] < 50.0)
    aa_map = _aa_rank_map(models)
    W, H = 740, 392
    x0, x1 = 56, 718
    y0, y1 = 36, 336
    pw, ph = x1 - x0, y1 - y0
    c_min, c_max = 0.42, 130.0
    lmin, lmax = math.log10(c_min), math.log10(c_max)

    def sx(cost: float) -> float:
        return x0 + ((math.log10(cost) - lmin) / (lmax - lmin)) * pw

    def sy(pct: float) -> float:
        return y1 - (pct / 100.0) * ph

    parts = [
        f'<svg class="pf-svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="f3-t" aria-describedby="f3-d" focusable="false" xmlns="http://www.w3.org/2000/svg">',
        f'<title id="f3-t">Cost per 1,000 text tasks against weakest-link reliability across all {n_all} models</title>',
        f'<desc id="f3-d">Log-scale scatter of all {n_all} closed and open-weight models plotting model cost against weakest result across text, notices, and phone calls, with vertical drop arrows from unaudited text accuracy for key mirage models and Artificial Analysis global ranks.</desc>',
        hatch_defs("f3"),
        f'<rect width="{W}" height="{H}" fill="{WHITE}"/>',
    ]

    # Subtle open-weight ceiling band + 50% / 80% reference lines
    y80 = sy(80)
    y50 = sy(50)
    y_open_max = sy(max(m["weakest"] for m in models if m["weights"] == "open"))
    # Horizontal grid
    for tk in (0, 20, 40, 60, 80, 100):
        gy = sy(tk)
        if tk == 80:
            parts.append(f'<line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" stroke="{AMBER}" stroke-width="1.3" stroke-dasharray="5,3"/>')
            parts.append(
                f'<text x="{sx(2.0):.1f}" y="{gy - 5:.1f}" font-family="{FONT_SANS}" font-size="9.4" font-weight="600" '
                f'fill="{AMBER}" paint-order="stroke" stroke="{WHITE}" stroke-width="3">80% reliability horizon ({n_ge80} of {n_all} clears)</text>'
            )
        elif tk == 0:
            parts.append(f'<line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" stroke="{RULE_S}" stroke-width="1"/>')
        else:
            parts.append(f'<line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" stroke="{RULE}" stroke-width="0.9"/>')
        parts.append(f'<text x="{x0 - 8}" y="{gy + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{AMBER if tk == 80 else INK3}">{tk}%</text>')

    # 50% threshold annotation (placed right of Ember's $1.64 vertical drop arrow)
    parts.append(f'<line x1="{x0}" y1="{y50:.1f}" x2="{x1}" y2="{y50:.1f}" stroke="{RULE_S}" stroke-width="0.9" stroke-dasharray="2,3"/>')
    parts.append(f'<text x="{sx(2.0):.1f}" y="{y50 - 4:.1f}" font-family="{FONT_SANS}" font-size="8.6" fill="{INK3}" paint-order="stroke" stroke="{WHITE}" stroke-width="3">50% · {n_lt50} of {n_all} models fall below</text>')

    # Open-weight ceiling line (placed in clear whitespace around $2–$8)
    parts.append(f'<line x1="{x0}" y1="{y_open_max:.1f}" x2="{x1}" y2="{y_open_max:.1f}" stroke="{SLATE}" stroke-width="0.8" stroke-dasharray="1.5,3" opacity="0.65"/>')
    parts.append(f'<text x="{sx(2.0):.1f}" y="{y_open_max - 4:.1f}" font-family="{FONT_SANS}" font-size="8.4" fill="{SLATE}" paint-order="stroke" stroke="{WHITE}" stroke-width="3">Open-weight ceiling (37.1%)</text>')

    # Vertical log-cost grid
    for tk, lbl in ((0.5, "$0.50"), (1, "$1"), (2, "$2"), (5, "$5"), (10, "$10"), (25, "$25"), (50, "$50"), (100, "$100")):
        gx = sx(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y0}" x2="{gx:.1f}" y2="{y1}" stroke="{RULE}" stroke-width="0.8"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y1 + 15}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" fill="{INK3}">{lbl}</text>')
    parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{y1 + 31}" text-anchor="middle" font-family="{FONT_SANS}" font-size="10" fill="{INK2}">Model API fee per 1,000 text tasks (US$, log scale)</text>')
    parts.append(f'<text x="14" y="{(y0 + y1) / 2:.1f}" text-anchor="middle" font-family="{FONT_SANS}" font-size="10" fill="{INK2}" transform="rotate(-90 14 {(y0 + y1) / 2:.1f})">Weakest result across 3 measures (%)</text>')

    # Pareto frontier step-line (non-dominated by lower cost and higher/equal weakest link)
    by_cost = sorted(models, key=lambda m: (m["cost"], -m["weakest"]))
    pareto: list[dict] = []
    best_w = -1.0
    for m in by_cost:
        if m["weakest"] > best_w + 1e-6:
            pareto.append(m)
            best_w = m["weakest"]
    p_pts = []
    for i, m in enumerate(pareto):
        px, py = sx(m["cost"]), sy(m["weakest"])
        if i > 0:
            p_pts.append(f"L {px:.1f} {sy(pareto[i - 1]['weakest']):.1f}")
        p_pts.append(f"{'M' if i == 0 else 'L'} {px:.1f} {py:.1f}")
    parts.append(f'<path d="{" ".join(p_pts)}" fill="none" stroke="{INK}" stroke-width="1.2" stroke-dasharray="4,3" opacity="0.55"/>')

    # Mirage drop vectors (Text -> Weakest) for 6 dramatic drops
    mirage_tags = ["ember", "fable52", "hydro4", "grok47", "qwen4max", "qwen27"]
    for t in mirage_tags:
        m = D["by"][t]
        mx = sx(m["cost"])
        y_txt = sy(m["typed"])
        y_wk = sy(m["weakest"])
        parts.append(
            f'<line x1="{mx:.1f}" y1="{y_txt + 4.5:.1f}" x2="{mx:.1f}" y2="{y_wk - 7:.1f}" '
            f'stroke="{AMBER}" stroke-width="1.35" stroke-dasharray="3,2" marker-end="url(#f3-arr-amber)"/>'
        )
        parts.append(f'<circle cx="{mx:.1f}" cy="{y_txt:.1f}" r="3.6" fill="{WHITE}" stroke="{AMBER}" stroke-width="1.4"/>')

    # Plot all 28 models
    for m in models:
        mx, my = sx(m["cost"]), sy(m["weakest"])
        is_open = m["weights"] == "open"
        is_ember = m["tag"] == "ember"
        is_neon = m["tag"] == "neon4"
        if is_open:
            r = 5.0
            pts = f"{mx:.1f},{my - r:.1f} {mx + r:.1f},{my:.1f} {mx:.1f},{my + r:.1f} {mx - r:.1f},{my:.1f}"
            parts.append(f'<polygon points="{pts}" fill="{WHITE}" stroke="{INK}" stroke-width="1.6"/>')
        else:
            fill = AMBER if is_ember else INK
            r = 5.4 if is_neon else 4.4
            if m["route"] == "direct_audio":
                parts.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{r + 3:.1f}" fill="none" stroke="{INK}" stroke-width="1" opacity="0.45"/>')
            parts.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{r:.1f}" fill="{fill}" stroke="{WHITE}" stroke-width="1.3"/>')

    # Collision-free direct labels with optional crisp leader hairlines for dense clusters:
    # (tag, lx_cost, ly_pct, anchor, custom_label, color, use_leader)
    labels = [
        ("neon4", 57.42, 96.4, "middle", "Gemini 4 Neon (AA #3)", INK, False),
        ("carbon4", 29.0, 74.5, "end", "Gemini 4 Carbon (AA #4)", INK, True),
        ("flash38", 20.5, 64.5, "end", "Gemini 3.8 Flash", INK2, False),
        ("hydro4", 27.5, 54.0, "end", "Gemini 4 Hydrogen (· calls)", INK2, False),
        ("fable52", 116.0, 45.2, "end", "Claude Fable 5.2 (AA #1 · calls)", INK, True),
        ("opus55", 66.0, 38.0, "start", "Claude Opus 5.5", INK2, True),
        ("astra62", 42.5, 29.5, "start", "GPT-6.2 Astra (AA #2 · calls)", INK, True),
        ("kimi31", 28.0, 43.0, "end", "Kimi K3.1 Pro (open)", SLATE, True),
        ("dsflash", 0.50, 41.5, "start", "DeepSeek V4.1 Flash (open)", SLATE, True),
        ("ember", 2.05, 22.8, "start", f"Muse Ember (AA {aa_map['ember']}: 90%→23% · lang)", AMBER, False),
        ("grok47", 41.0, 19.8, "start", "Grok 4.7 (83%→20% · calls)", AMBER, False),
        ("qwen4max", 13.8, 12.5, "start", "Qwen4 Max (84%→31% · calls)", INK2, True),
        ("qwen27", 15.2, 2.2, "start", "Qwen3.8 27B (62%→0% · lang)", AMBER, False),
        ("sol62", 8.8, 41.5, "end", "GPT-6.2 Sol", INK3, True),
        ("terra61", 4.8, 27.6, "end", "GPT-6.1 Terra", INK3, True),
    ]
    for tag, lc, lp, anc, txt, col, use_ldr in labels:
        m = D["by"][tag]
        mx, my = sx(m["cost"]), sy(m["weakest"])
        lx, ly = sx(lc), sy(lp)
        if use_ldr:
            lx_end = lx - 3 if anc == "start" else (lx + 3 if anc == "end" else lx)
            parts.append(f'<line x1="{mx:.1f}" y1="{my:.1f}" x2="{lx_end:.1f}" y2="{ly - 2.5:.1f}" stroke="{RULE_S}" stroke-width="0.85"/>')
        fw = "600" if tag in ("neon4", "fable52", "astra62", "ember") else "400"
        parts.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anc}" font-family="{FONT_SANS}" font-size="9" font-weight="{fw}" fill="{col}" '
            f'paint-order="stroke" stroke="{WHITE}" stroke-width="3">{E(txt)}</text>'
        )

    # Re-spaced Top Legend (zero collision across x=56..718, >=20px air between every item)
    ly = 15.5
    parts.append(f'<circle cx="{x0 + 5}" cy="{ly - 3}" r="4.0" fill="{INK}"/>')
    parts.append(f'<text x="{x0 + 13}" y="{ly}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Closed</text>')
    px = x0 + 68
    parts.append(f'<polygon points="{px},{ly - 7.5} {px + 4.8},{ly - 3} {px},{ly + 1.5} {px - 4.8},{ly - 3}" fill="{WHITE}" stroke="{INK}" stroke-width="1.5"/>')
    parts.append(f'<text x="{px + 9}" y="{ly}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Open-weight</text>')
    px = x0 + 158
    parts.append(f'<circle cx="{px}" cy="{ly - 3}" r="6.2" fill="none" stroke="{INK}" stroke-width="1" opacity="0.45"/>')
    parts.append(f'<circle cx="{px}" cy="{ly - 3}" r="3.6" fill="{INK}"/>')
    parts.append(f'<text x="{px + 10}" y="{ly}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Direct audio (4 Gemini)</text>')
    px = x0 + 308
    parts.append(f'<circle cx="{px}" cy="{ly - 3}" r="3.3" fill="{WHITE}" stroke="{AMBER}" stroke-width="1.4"/>')
    parts.append(f'<line x1="{px + 4}" y1="{ly - 3}" x2="{px + 20}" y2="{ly - 3}" stroke="{AMBER}" stroke-width="1.3" stroke-dasharray="3,2"/>')
    parts.append(f'<text x="{px + 25}" y="{ly}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Drop from unaudited text score</text>')
    px = x0 + 506
    parts.append(f'<line x1="{px}" y1="{ly - 3}" x2="{px + 18}" y2="{ly - 3}" stroke="{INK}" stroke-width="1.2" stroke-dasharray="4,3" opacity="0.6"/>')
    parts.append(f'<text x="{px + 23}" y="{ly}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Cost frontier</text>')

    parts.append("</svg>")
    return _wrap_fig(num, "".join(parts), cap)


# ============================================================================
# FIGURE 4 — SPEECH RECOGNITION WER (3 MARKERS + NER, LOCKED TO TABLE 5 ORDER)
# ============================================================================
def fig_speech_wer(D: dict, num: int, cap: str) -> str:
    # Exact same sort order as Table 5: best WER descending
    ordered = sorted(D["hear"], key=lambda h: -h["best"])
    W = 740
    x_lbl = 4
    x0, x1 = 176, 540
    pw = x1 - x0
    x_ner = 594
    x_mms = 656
    x_wh = 734
    y_leg = 15
    y_colh = 38
    y_top = 48
    row_h = 28
    H = y_top + len(ordered) * row_h + 30

    def sx(v: float) -> float:
        return x0 + (min(100.0, v) / 100.0) * pw

    parts = [
        f'<svg class="pf-svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="f4-t" aria-describedby="f4-d" focusable="false" xmlns="http://www.w3.org/2000/svg">',
        '<title id="f4-t">Word error rate on 956 real African speech recordings</title>',
        '<desc id="f4-d">Three-marker dot plot comparing Best system tested, open-weight MMS-1B, and Whisper large-v3 across ten languages in Table 5 order, paired with best number error rate.</desc>',
        f'<rect width="{W}" height="{H}" fill="{WHITE}"/>',
    ]

    # Legend
    parts.append(f'<circle cx="{x0 + 5}" cy="{y_leg - 3}" r="4.5" fill="{INK}"/>')
    parts.append(f'<text x="{x0 + 14}" y="{y_leg}" font-family="{FONT_SANS}" font-size="10" fill="{INK2}">Best system tested</text>')
    lx = x0 + 128
    parts.append(f'<polygon points="{lx},{y_leg - 8} {lx + 5},{y_leg - 3} {lx},{y_leg + 2} {lx - 5},{y_leg - 3}" fill="{WHITE}" stroke="{SLATE}" stroke-width="1.6"/>')
    parts.append(f'<text x="{lx + 10}" y="{y_leg}" font-family="{FONT_SANS}" font-size="10" fill="{INK2}">Open-weight MMS-1B</text>')
    lx = x0 + 258
    parts.append(f'<path d="M{lx - 4},{y_leg - 7} L{lx + 4},{y_leg + 1} M{lx + 4},{y_leg - 7} L{lx - 4},{y_leg + 1}" stroke="{AMBER}" stroke-width="2"/>')
    parts.append(f'<text x="{lx + 9}" y="{y_leg}" font-family="{FONT_SANS}" font-size="10" fill="{INK2}">Whisper large-v3</text>')

    # Column headers (including Best WER left of plot)
    parts.append(f'<text x="{x0 - 8}" y="{y_colh}" text-anchor="end" font-family="{FONT_SANS}" font-size="9" font-weight="600" fill="{INK3}">Best WER</text>')
    parts.append(f'<text x="{x_ner}" y="{y_colh}" text-anchor="end" font-family="{FONT_SANS}" font-size="9" font-weight="600" fill="{INK3}">Best NER</text>')
    parts.append(f'<text x="{x_mms}" y="{y_colh}" text-anchor="end" font-family="{FONT_SANS}" font-size="9" font-weight="600" fill="{INK3}">MMS-1B</text>')
    parts.append(f'<text x="{x_wh}" y="{y_colh}" text-anchor="end" font-family="{FONT_SANS}" font-size="9" font-weight="600" fill="{AMBER}">Whisper</text>')

    y_bot = y_top + len(ordered) * row_h - 4
    for tk in (0, 25, 50, 75, 100):
        gx = sx(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_top - 4}" x2="{gx:.1f}" y2="{y_bot}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_bot + 15}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.2" fill="{INK3}">{tk}%</text>')
    parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{y_bot + 27}" text-anchor="middle" font-family="{FONT_SANS}" font-size="9.2" fill="{INK3}">Word error rate (%, lower is better)</text>')

    for i, h in enumerate(ordered):
        yc = y_top + i * row_h + row_h / 2 - 2
        if i % 2 == 1:
            parts.append(f'<rect x="0" y="{y_top + i * row_h - 1}" width="{W}" height="{row_h}" fill="{PAPER2}" opacity="0.45"/>')
        disp = "Kenyan Swahili" if h["code"] == "sw" else ("French (W./C. Africa)" if h["code"] == "fr" else h["name"])
        parts.append(f'<text x="{x_lbl}" y="{yc + 3:.1f}" font-family="{FONT_SANS}" font-size="10.5" font-weight="500" fill="{INK}">{E(disp)}</text>')
        parts.append(f'<text x="{x0 - 8}" y="{yc + 3:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9" fill="{INK3}">{h["best"]:.1f}%</text>')

        xb = sx(h["best"])
        xm = sx(h["mms"])
        x_hi = max(xm, sx(h["whisper"])) if h["whisper"] is not None else xm
        parts.append(f'<line x1="{xb:.1f}" y1="{yc:.1f}" x2="{x_hi:.1f}" y2="{yc:.1f}" stroke="{RULE_S}" stroke-width="1.4"/>')
        # MMS-1B hollow diamond
        r = 4.6
        parts.append(f'<polygon points="{xm:.1f},{yc - r:.1f} {xm + r:.1f},{yc:.1f} {xm:.1f},{yc + r:.1f} {xm - r:.1f},{yc:.1f}" fill="{WHITE}" stroke="{SLATE}" stroke-width="1.6"/>')
        # Whisper X
        if h["whisper"] is not None:
            xw = sx(h["whisper"])
            parts.append(f'<path d="M{xw - 4:.1f},{yc - 4:.1f} L{xw + 4:.1f},{yc + 4:.1f} M{xw + 4:.1f},{yc - 4:.1f} L{xw - 4:.1f},{yc + 4:.1f}" stroke="{AMBER}" stroke-width="2.1"/>')
        # Best solid Carbon circle
        parts.append(f'<circle cx="{xb:.1f}" cy="{yc:.1f}" r="4.5" fill="{INK}" stroke="{WHITE}" stroke-width="1.2"/>')

        # Right readouts
        parts.append(f'<text x="{x_ner}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{INK2}">{h["best_stt_ner"]:.1f}%</text>')
        parts.append(f'<text x="{x_mms}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{SLATE}">{h["mms"]:.1f}%</text>')
        w_txt = f'{h["whisper"]:.1f}%' if h["whisper"] is not None else "n/a"
        w_col = AMBER if (h["whisper"] is not None and h["whisper"] >= 40) else INK3
        parts.append(f'<text x="{x_wh}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" font-weight="{600 if h["whisper"] and h["whisper"] >= 90 else 400}" fill="{w_col}">{w_txt}</text>')

    parts.append("</svg>")
    return _wrap_fig(num, "".join(parts), cap)


# ============================================================================
# FIGURE 5 — PHONE-CALL TASKS (n=35) WITH ARROWHEADS, 95% CIs & OPEN MODELS
# ============================================================================
def fig_phone_calls(D: dict, num: int, cap: str) -> str:
    sp = {(r["model"], r["route"]): r for r in D["facts"]["spoken_top_15"]}
    by = D["by"]

    # Panel A: 4 audio-capable Google models
    top_rows = []
    for t in ("neon4", "carbon4", "flash38", "hydro4"):
        da = sp[(t, "direct_audio")]
        cs = sp[(t, "cloud_stt")]
        top_rows.append(dict(
            name=by[t]["name"],
            a=cs["pass3_pct"],
            b=da["pass3_pct"],
            ci=da["pass3_ci_95"],
            is_open=False,
        ))
    top_rows.sort(key=lambda r: -r["b"])

    # Panel B: 8 strong transcript models (6 closed + top 2 open-weight!)
    bot_tags = ["fable52", "opus55", "ember", "astra62", "kimi31", "wonder", "dsflash", "qwen4max"]
    bot_rows = []
    for t in bot_tags:
        m = by[t]
        typed35 = round(m["calls"] - m["sp_minus_typed"], 2)
        bot_rows.append(dict(
            name=m["name"],
            a=typed35,
            b=m["calls"],
            ci=m["calls_ci"],
            is_open=(m["weights"] == "open"),
        ))
    bot_rows.sort(key=lambda r: (-r["b"], -r["a"]))

    W = 740
    x_lbl = 4
    x0, x1 = 186, 588
    pw = x1 - x0
    row_h = 27

    y_pa_h = 16
    y_pa_leg = 34
    y_pa_top = 46
    y_pa_bot = y_pa_top + len(top_rows) * row_h

    y_pb_h = y_pa_bot + 34
    y_pb_leg = y_pb_h + 18
    y_pb_top = y_pb_leg + 12
    y_pb_bot = y_pb_top + len(bot_rows) * row_h
    H = y_pb_bot + 46

    def sx(v: float) -> float:
        return x0 + (max(0.0, min(100.0, v)) / 100.0) * pw

    parts = [
        f'<svg class="pf-svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="f5-t" aria-describedby="f5-d" focusable="false" xmlns="http://www.w3.org/2000/svg">',
        '<title id="f5-t">Phone-call task accuracy: direct audio vs. transcripts and text vs. phone calls</title>',
        '<desc id="f5-d">Two-panel directional dumbbell plot with 95% bootstrap confidence intervals for n=35 Hausa and Swahili phone-call tasks.</desc>',
        hatch_defs("f5"),
        f'<rect width="{W}" height="{H}" fill="{WHITE}"/>',
    ]

    # Panel A header + legend
    parts.append(f'<text x="{x_lbl}" y="{y_pa_h}" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{INK}">a. Same model, listening two ways (4 closed Gemini models)</text>')
    parts.append(f'<circle cx="{x0 + 5}" cy="{y_pa_leg - 3}" r="4.2" fill="{WHITE}" stroke="{INK2}" stroke-width="1.6"/>')
    parts.append(f'<text x="{x0 + 14}" y="{y_pa_leg}" font-family="{FONT_SANS}" font-size="9.6" fill="{INK2}">Cloud transcript</text>')
    parts.append(f'<circle cx="{x0 + 114}" cy="{y_pa_leg - 3}" r="4.5" fill="{INK}"/>')
    parts.append(f'<text x="{x0 + 123}" y="{y_pa_leg}" font-family="{FONT_SANS}" font-size="9.6" fill="{INK2}">Direct audio (with 95% CI)</text>')

    for tk in (0, 25, 50, 75, 100):
        gx = sx(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_pa_top - 4}" x2="{gx:.1f}" y2="{y_pa_bot - 2}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_pa_bot + 12}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{INK3}">{tk}%</text>')

    for i, r in enumerate(top_rows):
        yc = y_pa_top + i * row_h + row_h / 2 - 2
        xa, xb = sx(r["a"]), sx(r["b"])
        c0, c1 = sx(r["ci"][0]), sx(r["ci"][1])
        parts.append(f'<text x="{x_lbl}" y="{yc + 3.5:.1f}" font-family="{FONT_SANS}" font-size="10.8" font-weight="500" fill="{INK}">{E(r["name"])}</text>')
        # 95% CI bracket underneath
        parts.append(f'<line x1="{c0:.1f}" y1="{yc + 7:.1f}" x2="{c1:.1f}" y2="{yc + 7:.1f}" stroke="{MUTED}" stroke-width="1.1"/>')
        parts.append(f'<line x1="{c0:.1f}" y1="{yc + 5:.1f}" x2="{c0:.1f}" y2="{yc + 9:.1f}" stroke="{MUTED}" stroke-width="1.1"/>')
        parts.append(f'<line x1="{c1:.1f}" y1="{yc + 5:.1f}" x2="{c1:.1f}" y2="{yc + 9:.1f}" stroke="{MUTED}" stroke-width="1.1"/>')
        # Arrow shaft
        parts.append(f'<line x1="{xa + 5:.1f}" y1="{yc:.1f}" x2="{xb - 7:.1f}" y2="{yc:.1f}" stroke="{INK}" stroke-width="1.8" marker-end="url(#f5-arr-ink)"/>')
        parts.append(f'<circle cx="{xa:.1f}" cy="{yc:.1f}" r="4.2" fill="{WHITE}" stroke="{INK2}" stroke-width="1.6"/>')
        parts.append(f'<circle cx="{xb:.1f}" cy="{yc:.1f}" r="4.6" fill="{INK}" stroke="{WHITE}" stroke-width="1.1"/>')
        diff = r["b"] - r["a"]
        parts.append(
            f'<text x="{W - 4}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="{INK}">'
            f'{r0(r["a"])}% → {r0(r["b"])}% <tspan fill="{INK3}">(+{r0(diff)})</tspan></text>'
        )

    # Panel B header + legend
    parts.append(f'<line x1="{x_lbl}" y1="{y_pb_h - 15}" x2="{W - 4}" y2="{y_pb_h - 15}" stroke="{RULE}" stroke-width="1"/>')
    parts.append(f'<text x="{x_lbl}" y="{y_pb_h}" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{INK}">b. Same 35 tasks in text vs. noisy phone call from transcript (matched reasoning setting)</text>')
    parts.append(f'<circle cx="{x0 + 5}" cy="{y_pb_leg - 3}" r="4.2" fill="{WHITE}" stroke="{INK2}" stroke-width="1.6"/>')
    parts.append(f'<text x="{x0 + 14}" y="{y_pb_leg}" font-family="{FONT_SANS}" font-size="9.6" fill="{INK2}">Text</text>')
    parts.append(f'<circle cx="{x0 + 56}" cy="{y_pb_leg - 3}" r="4.5" fill="{AMBER}"/>')
    parts.append(f'<text x="{x0 + 65}" y="{y_pb_leg}" font-family="{FONT_SANS}" font-size="9.6" fill="{INK2}">Phone (closed, 95% CI)</text>')
    px = x0 + 204
    parts.append(f'<polygon points="{px},{y_pb_leg - 8} {px + 5},{y_pb_leg - 3} {px},{y_pb_leg + 2} {px - 5},{y_pb_leg - 3}" fill="{AMBER}"/>')
    parts.append(f'<text x="{px + 10}" y="{y_pb_leg}" font-family="{FONT_SANS}" font-size="9.6" fill="{INK2}">Phone (open-weight, 95% CI)</text>')

    for tk in (0, 25, 50, 75, 100):
        gx = sx(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_pb_top - 4}" x2="{gx:.1f}" y2="{y_pb_bot - 2}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_pb_bot + 12}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{INK3}">{tk}%</text>')

    for i, r in enumerate(bot_rows):
        yc = y_pb_top + i * row_h + row_h / 2 - 2
        xa, xb = sx(r["a"]), sx(r["b"])
        c0, c1 = sx(r["ci"][0]), sx(r["ci"][1])
        lbl = r["name"] + (" (open)" if r["is_open"] else "")
        parts.append(f'<text x="{x_lbl}" y="{yc + 3.5:.1f}" font-family="{FONT_SANS}" font-size="10.5" font-weight="500" fill="{SLATE if r["is_open"] else INK}">{E(lbl)}</text>')
        # 95% CI bracket underneath
        parts.append(f'<line x1="{c0:.1f}" y1="{yc + 7:.1f}" x2="{c1:.1f}" y2="{yc + 7:.1f}" stroke="{AMBER_LINE}" stroke-width="1.2"/>')
        parts.append(f'<line x1="{c0:.1f}" y1="{yc + 5:.1f}" x2="{c0:.1f}" y2="{yc + 9:.1f}" stroke="{AMBER}" stroke-width="1"/>')
        parts.append(f'<line x1="{c1:.1f}" y1="{yc + 5:.1f}" x2="{c1:.1f}" y2="{yc + 9:.1f}" stroke="{AMBER}" stroke-width="1"/>')
        # Arrow pointing left (drop)
        parts.append(f'<line x1="{xa - 5:.1f}" y1="{yc:.1f}" x2="{xb + 7:.1f}" y2="{yc:.1f}" stroke="{AMBER}" stroke-width="1.8" marker-end="url(#f5-arr-amber)"/>')
        parts.append(f'<circle cx="{xa:.1f}" cy="{yc:.1f}" r="4.2" fill="{WHITE}" stroke="{INK2}" stroke-width="1.6"/>')
        if r["is_open"]:
            rad = 5.2
            parts.append(f'<polygon points="{xb:.1f},{yc - rad:.1f} {xb + rad:.1f},{yc:.1f} {xb:.1f},{yc + rad:.1f} {xb - rad:.1f},{yc:.1f}" fill="{AMBER}" stroke="{WHITE}" stroke-width="1"/>')
        else:
            parts.append(f'<circle cx="{xb:.1f}" cy="{yc:.1f}" r="4.6" fill="{AMBER}" stroke="{WHITE}" stroke-width="1.1"/>')
        diff = r["b"] - r["a"]
        parts.append(
            f'<text x="{W - 4}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="{INK}">'
            f'{r0(r["a"])}% → {r0(r["b"])}% <tspan fill="{AMBER}">(−{r0(abs(diff))})</tspan></text>'
        )

    # Local open-weight 0% footer callout
    n_open_v = sum(1 for m in D["models"] if m["weights"] == "open")
    parts.append(f'<rect x="{x_lbl}" y="{y_pb_bot + 21}" width="{W - 8}" height="20" rx="2.5" fill="{PAPER2}"/>')
    parts.append(
        f'<text x="{x_lbl + 8}" y="{y_pb_bot + 34}" font-family="{FONT_SANS}" font-size="9.3" fill="{INK2}">'
        f'<tspan font-weight="600" fill="{INK}">Fully local open-weight voice stack ({n_open_v} models + MMS-1B):</tspan> '
        f'<tspan font-family="{FONT_MONO}" font-weight="600" fill="{AMBER}">0.0%</tspan> (0 of 35 phone-call tasks passed).</text>'
    )
    parts.append("</svg>")
    return _wrap_fig(num, "".join(parts), cap)


# ============================================================================
# FIGURE 6 — UNIFIED 2-PANEL CHANNEL ECONOMICS (ACTUAL US$) & USSD LATENCY
# ============================================================================
def fig_channel_econ_ussd(D: dict, num: int, cap: str) -> str:
    by = D["by"]
    sms_tags = sorted(["fable52", "neon4", "hydro4", "sol62", "terra61", "dsflash", "ember"], key=lambda t: -by[t]["sms_total"])
    ussd_models = sorted([m for m in D["models"] if m["typed"] >= 70.0], key=lambda m: -m["ussd"])
    max_ussd_val = max(max(m["ussd_p90"], m["ussd_ep"]) for m in ussd_models)
    assert max_ussd_val <= 55.0, f"USSD value {max_ussd_val:.1f}s exceeds 55s axis; widen axis instead of clamping"

    W = 740
    x_lbl = 4
    x0, x1 = 162, 574
    pw = x1 - x0

    # Panel A geometry (Actual US$ 0..120)
    y_a_h = 16
    y_a_leg = 34
    y_a_top = 46
    rh_a = 24
    y_a_bot = y_a_top + len(sms_tags) * rh_a

    # Panel B geometry (USSD 0..55 s)
    y_b_h = y_a_bot + 40
    y_b_leg = y_b_h + 18
    y_b_top = y_b_leg + 12
    rh_b = 22
    y_b_bot = y_b_top + len(ussd_models) * rh_b
    H = y_b_bot + 30

    def sx_usd(v: float) -> float:
        return x0 + (v / 120.0) * pw

    def sx_s(v: float) -> float:
        return x0 + (v / 55.0) * pw

    parts = [
        f'<svg class="pf-svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="f6-t" aria-describedby="f6-d" focusable="false" xmlns="http://www.w3.org/2000/svg">',
        '<title id="f6-t">SMS all-in dollar cost breakdown and USSD latency per screen vs. full exchange</title>',
        '<desc id="f6-d">Top: actual US dollars per 1,000 SMS conversations split into carrier fee and model API fee. Bottom: median and p90 USSD wait per screen plus full-exchange median against the 10 to 15 second operator timeout band.</desc>',
        hatch_defs("f6"),
        f'<rect width="{W}" height="{H}" fill="{WHITE}"/>',
    ]

    # --- Panel A: SMS actual dollars ---
    parts.append(f'<text x="{x_lbl}" y="{y_a_h}" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{INK}">a. All-in cost per 1,000 SMS exchanges (actual US$, carrier fee + model API fee)</text>')
    parts.append(f'<rect x="{x0}" y="{y_a_leg - 9}" width="11" height="9" rx="1.5" fill="{INK}"/>')
    parts.append(f'<text x="{x0 + 16}" y="{y_a_leg}" font-family="{FONT_SANS}" font-size="9.6" fill="{INK2}">Carrier SMS fee (US$9–11 for concise GSM-7)</text>')
    parts.append(f'<rect x="{x0 + 252}" y="{y_a_leg - 9}" width="11" height="9" rx="1.5" fill="{STONE}" stroke="{MUTED}" stroke-width="0.9"/>')
    parts.append(f'<text x="{x0 + 268}" y="{y_a_leg}" font-family="{FONT_SANS}" font-size="9.6" fill="{INK2}">Model API fee</text>')

    for tk in (0, 20, 40, 60, 80, 100, 120):
        gx = sx_usd(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_a_top - 4}" x2="{gx:.1f}" y2="{y_a_bot - 2}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_a_bot + 13}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{INK3}">${tk}</text>')

    # ~US$10 carrier floor dashed marker
    gx10 = sx_usd(10)
    parts.append(f'<line x1="{gx10:.1f}" y1="{y_a_top - 4}" x2="{gx10:.1f}" y2="{y_a_bot - 2}" stroke="{AMBER}" stroke-width="1" stroke-dasharray="2.5,2.5"/>')

    for i, t in enumerate(sms_tags):
        m = by[t]
        yc = y_a_top + i * rh_a + rh_a / 2 - 2
        carr = m["sms_total"] - m["sms_model"]
        wc = sx_usd(carr) - x0
        wm = sx_usd(m["sms_total"]) - sx_usd(carr)
        bh = 12
        parts.append(f'<text x="{x_lbl}" y="{yc + 3.5:.1f}" font-family="{FONT_SANS}" font-size="10.4" font-weight="500" fill="{INK}">{E(m["name"])}</text>')
        parts.append(f'<rect x="{x0:.1f}" y="{yc - bh / 2:.1f}" width="{wc:.1f}" height="{bh}" fill="{INK}"/>')
        if wm > 0.6:
            parts.append(f'<rect x="{x0 + wc:.1f}" y="{yc - bh / 2:.1f}" width="{wm:.1f}" height="{bh}" fill="{STONE}" stroke="{MUTED}" stroke-width="0.8"/>')
        hi_share = m["sms_share"] >= 80
        parts.append(
            f'<text x="646" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.8" fill="{INK}">US${r0(m["sms_total"])}</text>'
        )
        parts.append(
            f'<text x="{W - 4}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.4" '
            f'font-weight="{600 if hi_share else 400}" fill="{AMBER if hi_share else INK3}">({r0(m["sms_share"])}% carrier)</text>'
        )

    # --- Panel B: USSD p50, p90, full-exchange median ---
    parts.append(f'<line x1="{x_lbl}" y1="{y_b_h - 15}" x2="{W - 4}" y2="{y_b_h - 15}" stroke="{RULE}" stroke-width="1"/>')
    parts.append(f'<text x="{x_lbl}" y="{y_b_h}" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{INK}">b. USSD wait per screen (p50 &amp; p90) and full-exchange median (13 models ≥ 70% text)</text>')

    lx = x0
    parts.append(f'<rect x="{lx}" y="{y_b_leg - 9}" width="11" height="9" rx="1.5" fill="url(#f6-hatch-amber)" stroke="{AMBER}" stroke-width="1"/>')
    parts.append(f'<text x="{lx + 15}" y="{y_b_leg}" font-family="{FONT_SANS}" font-size="9.3" fill="{INK2}">Median &gt; 10 s</text>')
    lx += 94
    parts.append(f'<rect x="{lx}" y="{y_b_leg - 9}" width="11" height="9" rx="1.5" fill="{MUTED}"/>')
    parts.append(f'<text x="{lx + 15}" y="{y_b_leg}" font-family="{FONT_SANS}" font-size="9.3" fill="{INK2}">Median ≤ 10 s</text>')
    lx += 94
    parts.append(f'<line x1="{lx}" y1="{y_b_leg - 4}" x2="{lx + 14}" y2="{y_b_leg - 4}" stroke="{INK2}" stroke-width="1.3"/>')
    parts.append(f'<line x1="{lx + 14}" y1="{y_b_leg - 7}" x2="{lx + 14}" y2="{y_b_leg - 1}" stroke="{INK2}" stroke-width="1.3"/>')
    parts.append(f'<text x="{lx + 19}" y="{y_b_leg}" font-family="{FONT_SANS}" font-size="9.3" fill="{INK2}">p90 / screen</text>')
    lx += 88
    parts.append(f'<polygon points="{lx + 5},{y_b_leg - 9} {lx + 10},{y_b_leg - 4} {lx + 5},{y_b_leg + 1} {lx},{y_b_leg - 4}" fill="{WHITE}" stroke="{INK}" stroke-width="1.5"/>')
    parts.append(f'<text x="{lx + 15}" y="{y_b_leg}" font-family="{FONT_SANS}" font-size="9.3" fill="{INK2}">Full-exchange median</text>')

    # Timeout band 10..15 s
    x10, x15 = sx_s(10), sx_s(15)
    parts.append(f'<rect x="{x10:.1f}" y="{y_b_top - 4}" width="{x15 - x10:.1f}" height="{y_b_bot - y_b_top + 2}" fill="{AMBER_WASH}"/>')
    for tk in (0, 10, 20, 30, 40, 50):
        gx = sx_s(tk)
        st = AMBER if tk == 10 else (RULE_S if tk == 0 else RULE)
        sw = "1.5" if tk == 10 else "1"
        parts.append(f'<line x1="{gx:.1f}" y1="{y_b_top - 4}" x2="{gx:.1f}" y2="{y_b_bot - 2}" stroke="{st}" stroke-width="{sw}"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_b_bot + 13}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" font-weight="{600 if tk == 10 else 400}" fill="{AMBER if tk == 10 else INK3}">{tk} s</text>')
    parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{y_b_bot + 26}" text-anchor="middle" font-family="{FONT_SANS}" font-size="9.0" fill="{INK3}">Seconds (shaded band: 10–15 s Kenyan operator timeout; excludes mobile-network and backend lookup delay)</text>')

    for i, m in enumerate(ussd_models):
        yc = y_b_top + i * rh_b + rh_b / 2 - 2
        over = m["ussd"] > 10.0
        xp50 = sx_s(m["ussd"])
        xp90 = sx_s(m["ussd_p90"])
        xep = sx_s(m["ussd_ep"])
        bh = 10
        parts.append(f'<text x="{x_lbl}" y="{yc + 3.5:.1f}" font-family="{FONT_SANS}" font-size="10.2" font-weight="{600 if m["tag"] in ("neon4", "fable52") else 400}" fill="{INK}">{E(m["name"])}</text>')
        if over:
            parts.append(f'<rect x="{x0:.1f}" y="{yc - bh / 2:.1f}" width="{xp50 - x0:.1f}" height="{bh}" fill="url(#f6-hatch-amber)" stroke="{AMBER}" stroke-width="1"/>')
        else:
            parts.append(f'<rect x="{x0:.1f}" y="{yc - bh / 2:.1f}" width="{xp50 - x0:.1f}" height="{bh}" fill="{MUTED}"/>')
        # p90 whisker
        parts.append(f'<line x1="{xp50:.1f}" y1="{yc:.1f}" x2="{xp90:.1f}" y2="{yc:.1f}" stroke="{AMBER if over else INK2}" stroke-width="1.2"/>')
        parts.append(f'<line x1="{xp90:.1f}" y1="{yc - 3.5:.1f}" x2="{xp90:.1f}" y2="{yc + 3.5:.1f}" stroke="{AMBER if over else INK2}" stroke-width="1.2"/>')
        # Full-exchange median diamond
        rd = 4.2
        parts.append(f'<polygon points="{xep:.1f},{yc - rd:.1f} {xep + rd:.1f},{yc:.1f} {xep:.1f},{yc + rd:.1f} {xep - rd:.1f},{yc:.1f}" fill="{WHITE}" stroke="{INK}" stroke-width="1.4"/>')
        # Right telemetry
        parts.append(
            f'<text x="{W - 4}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.4" fill="{AMBER if over else INK}">'
            f'{m["ussd"]:.1f} s <tspan fill="{INK3}">(exch. {m["ussd_ep"]:.1f} s)</tspan></text>'
        )

    parts.append("</svg>")
    return _wrap_fig(num, "".join(parts), cap)


# ============================================================================
# FIGURE 7 — ADAPTATION STUDY (3 SEEDS + FARMING & GEMMA 4 E4B + LANGUAGE AUDIT)
# ============================================================================
def fig_adaptation(D: dict, num: int, cap: str) -> str:
    s = D["study"]
    by = D["by"]
    f = D["facts"]
    a3 = f["study1_summary"]["wave3_system_a_3seed"]
    pc = f["study1_summary"]["paired_contrasts"]

    # Exact 3 individual seeds recovered cleanly from min/mean/max in facts_part2.json
    def three_seeds(block: dict) -> list[float]:
        lo, hi, mu = block["min"], block["max"], block["mean"]
        mid = round(3.0 * mu - lo - hi, 2)
        return sorted([lo, mid, hi])

    rl_seeds = three_seeds(a3["A_S2c_3seed|default"]["all_180_pass3"])
    rl_s1_seeds = three_seeds(a3["A_S2c_3seed+S1|default"]["all_180_pass3"])
    farm_rl_mean = a3["A_S2c_3seed|default"]["holdout_farming_pass3"]["mean"]
    farm_rl_seeds = three_seeds(a3["A_S2c_3seed|default"]["holdout_farming_pass3"])
    farm_both_seeds = three_seeds(a3["A_S2c_3seed+S1|default"]["holdout_farming_pass3"])

    # Gemma 4 E4B numbers from paired_contrasts
    g_base = pc["B_S2c - B_S0 (default)"]["all_180_pass3"]["base"]
    g_rl = pc["B_S2c - B_S0 (default)"]["all_180_pass3"]["cand"]
    g_both = pc["B_S2c+S1 - B_S0 (default)"]["all_180_pass3"]["cand"]

    W = 740
    x_lbl = 4
    x0, x1 = 226, 596
    pw = x1 - x0

    # Panel A: Inkling 2 Mini all 180
    items_a = [
        ("Inkling 2 Mini, untrained", s["base"], "base", None, ""),
        ("Optimized prompt only (GEPA)", s["prompt"], "base", None, ""),
        ("Qwen3.8 27B (untrained ref.)", by["qwen27"]["typed"], "ref", None, ""),
        ("Reinforcement learning (3 seeds)", s["trained"], "trained", rl_seeds, f"US${s['seed_cost']:.2f}/seed"),
        ("DeepSeek V4.1 Flash (untrained ref.)", by["dsflash"]["typed"], "ref", None, ""),
        ("RL + optimized prompt (3 seeds)", s["both"], "trained", rl_s1_seeds, ""),
        ("Gemini 4 Neon (untrained ref.)", by["neon4"]["typed"], "ref", None, ""),
    ]

    # Panel B: Hold-out farming (Inkling 2 Mini, n=30) + second family Gemma 4 E4B (n=180)
    items_b_farm = [
        ("Inkling 2 Mini · farming untrained (n=30)", s["farm_base"], "base", None),
        ("Inkling 2 Mini · farming RL only (3 seeds)", farm_rl_mean, "trained", farm_rl_seeds),
        ("Inkling 2 Mini · farming RL + prompt", s["farm_both"], "trained", farm_both_seeds),
    ]
    items_b_gemma = [
        ("Gemma 4 E4B · untrained (n=180)", g_base, "base", None),
        ("Gemma 4 26B · untrained ref.", by["gemma26"]["typed"], "ref", None),
        ("Gemma 4 E4B · RFT + GSPO + prompt", g_both, "trained", None),
    ]

    # Panel C: 45-task Language Audit
    sf = D["study_fluency"]
    items_c = [("Inkling 2 Mini, untrained", sf["base"][0], sf["base"][1])] + [
        (f"RL + optimized prompt (seed {i})", b_n, a_n) for i, (b_n, a_n) in enumerate(sf["tuned"], 1)
    ]

    rh_a = 24
    rh_b = 22
    rh_c = 24
    y_a_h = 15
    y_a_leg = 32
    y_a_top = 44
    y_a_bot = y_a_top + len(items_a) * rh_a

    y_b_h = y_a_bot + 30
    y_b_top = y_b_h + 12
    b_div_gap = 10
    y_b_gemma_top = y_b_top + len(items_b_farm) * rh_b + b_div_gap
    y_b_bot = y_b_gemma_top + len(items_b_gemma) * rh_b

    y_c_h = y_b_bot + 32
    y_c_leg = y_c_h + 17
    y_c_top = y_c_leg + 11
    y_c_bot = y_c_top + len(items_c) * rh_c
    H = y_c_bot + 26

    def sx100(v: float) -> float:
        return x0 + (v / 100.0) * pw

    def sx45(v: float) -> float:
        return x0 + (v / 45.0) * pw

    parts = [
        f'<svg class="pf-svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="f7-t" aria-describedby="f7-d" focusable="false" xmlns="http://www.w3.org/2000/svg">',
        '<title id="f7-t">Adaptation study results across text tasks, held-out farming, Gemma 4 E4B, and language audit</title>',
        '<desc id="f7-d">Three-panel chart showing Inkling 2 Mini RL gains with individual seed points, generalization to unseen farming and Gemma 4 E4B, and local-language audit failure.</desc>',
        hatch_defs("f7"),
        f'<rect width="{W}" height="{H}" fill="{WHITE}"/>',
    ]

    # Panel A
    parts.append(f'<text x="{x_lbl}" y="{y_a_h}" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{INK}">a. Inkling 2 Mini on all 180 private text tasks (three-run pass³)</text>')
    lx = x0
    parts.append(f'<rect x="{lx}" y="{y_a_leg - 9}" width="11" height="9" rx="1.5" fill="{SLATE}"/>')
    parts.append(f'<text x="{lx + 15}" y="{y_a_leg}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Before training</text>')
    lx += 98
    parts.append(f'<rect x="{lx}" y="{y_a_leg - 9}" width="11" height="9" rx="1.5" fill="{INK}"/>')
    parts.append(f'<text x="{lx + 15}" y="{y_a_leg}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">After RL (○ individual seeds)</text>')
    lx += 162
    parts.append(f'<rect x="{lx}" y="{y_a_leg - 9}" width="11" height="9" rx="1.5" fill="{STONE}" stroke="{RULE_S}" stroke-width="0.8"/>')
    parts.append(f'<text x="{lx + 15}" y="{y_a_leg}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Untrained reference model</text>')

    for tk in (0, 25, 50, 75, 100):
        gx = sx100(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_a_top - 4}" x2="{gx:.1f}" y2="{y_a_bot - 2}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_a_bot + 12}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{INK3}">{tk}%</text>')

    for i, (lbl, val, kind, seeds, note) in enumerate(items_a):
        yc = y_a_top + i * rh_a + rh_a / 2 - 2
        bh = 12
        parts.append(f'<text x="{x_lbl}" y="{yc + 3.5:.1f}" font-family="{FONT_SANS}" font-size="10.2" font-weight="{600 if kind == "trained" else 400}" fill="{INK if kind != "ref" else INK3}">{E(lbl)}</text>')
        bar_fill = INK if kind == "trained" else (SLATE if kind == "base" else STONE)
        bar_st = RULE_S if kind == "ref" else bar_fill
        parts.append(f'<rect x="{x0:.1f}" y="{yc - bh / 2:.1f}" width="{sx100(val) - x0:.1f}" height="{bh}" fill="{bar_fill}" stroke="{bar_st}" stroke-width="0.7"/>')
        if seeds:
            s_lo, s_hi = sx100(min(seeds)), sx100(max(seeds))
            parts.append(f'<line x1="{s_lo:.1f}" y1="{yc:.1f}" x2="{s_hi:.1f}" y2="{yc:.1f}" stroke="{AMBER}" stroke-width="1.6"/>')
            for sv in seeds:
                parts.append(f'<circle cx="{sx100(sv):.1f}" cy="{yc:.1f}" r="3.2" fill="{WHITE}" stroke="{AMBER}" stroke-width="1.4"/>')
        rt = f"{val:.1f}%" + (f" · {note}" if note else "")
        parts.append(f'<text x="{W - 4}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.6" font-weight="{600 if kind == "trained" else 400}" fill="{INK if kind != "ref" else INK3}">{E(rt)}</text>')

    # Panel B: Hold-out farming (n=30) + divider + Gemma 4 E4B (n=180)
    parts.append(f'<line x1="{x_lbl}" y1="{y_b_h - 14}" x2="{W - 4}" y2="{y_b_h - 14}" stroke="{RULE}" stroke-width="1"/>')
    parts.append(f'<text x="{x_lbl}" y="{y_b_h}" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{INK}">b. Unseen-sector generalization (farming, n = 30) and second family (Gemma 4 E4B, n = 180)</text>')
    for tk in (0, 25, 50, 75, 100):
        gx = sx100(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_b_top - 4}" x2="{gx:.1f}" y2="{y_b_bot - 2}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_b_bot + 12}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{INK3}">{tk}%</text>')

    def _draw_b_row(yc: float, lbl: str, val: float, kind: str, seeds: list[float] | None) -> None:
        bh = 11
        bar_fill = INK if kind == "trained" else (SLATE if kind == "base" else STONE)
        bar_st = RULE_S if kind == "ref" else bar_fill
        parts.append(f'<text x="{x_lbl}" y="{yc + 3.5:.1f}" font-family="{FONT_SANS}" font-size="9.8" font-weight="{600 if kind == "trained" else 400}" fill="{INK if kind != "ref" else INK3}">{E(lbl)}</text>')
        parts.append(f'<rect x="{x0:.1f}" y="{yc - bh / 2:.1f}" width="{sx100(val) - x0:.1f}" height="{bh}" fill="{bar_fill}" stroke="{bar_st}" stroke-width="0.7"/>')
        if seeds:
            s_lo, s_hi = sx100(min(seeds)), sx100(max(seeds))
            parts.append(f'<line x1="{s_lo:.1f}" y1="{yc:.1f}" x2="{s_hi:.1f}" y2="{yc:.1f}" stroke="{AMBER}" stroke-width="1.5"/>')
            for sv in seeds:
                parts.append(f'<circle cx="{sx100(sv):.1f}" cy="{yc:.1f}" r="3.0" fill="{WHITE}" stroke="{AMBER}" stroke-width="1.3"/>')
        parts.append(f'<text x="{W - 4}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.6" font-weight="{600 if kind == "trained" else 400}" fill="{INK if kind != "ref" else INK3}">{val:.1f}%</text>')

    for i, (lbl, val, kind, seeds) in enumerate(items_b_farm):
        _draw_b_row(y_b_top + i * rh_b + rh_b / 2 - 2, lbl, val, kind, seeds)
    y_div = y_b_gemma_top - b_div_gap / 2 - 1
    parts.append(f'<line x1="{x_lbl}" y1="{y_div:.1f}" x2="{W - 4}" y2="{y_div:.1f}" stroke="{RULE_S}" stroke-width="0.8" stroke-dasharray="3,3"/>')
    for i, (lbl, val, kind, seeds) in enumerate(items_b_gemma):
        _draw_b_row(y_b_gemma_top + i * rh_b + rh_b / 2 - 2, lbl, val, kind, seeds)

    # Panel C: 45-task language audit
    parts.append(f'<line x1="{x_lbl}" y1="{y_c_h - 14}" x2="{W - 4}" y2="{y_c_h - 14}" stroke="{RULE}" stroke-width="1"/>')
    parts.append(f'<text x="{x_lbl}" y="{y_c_h}" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{INK}">c. Language audit on the 45 tasks in Amharic, Yoruba, and Kinyarwanda (not raised to passing)</text>')
    parts.append(f'<rect x="{x0}" y="{y_c_leg - 9}" width="11" height="9" rx="1.5" fill="{INK}"/>')
    parts.append(f'<text x="{x0 + 15}" y="{y_c_leg}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Passed automated checks &amp; language audit</text>')
    parts.append(f'<rect x="{x0 + 230}" y="{y_c_leg - 9}" width="11" height="9" rx="1.5" fill="url(#f7-hatch-amber)" stroke="{AMBER}" stroke-width="1"/>')
    parts.append(f'<text x="{x0 + 245}" y="{y_c_leg}" font-family="{FONT_SANS}" font-size="9.4" fill="{INK2}">Passed automated checks only</text>')

    for tk in (0, 15, 30, 45):
        gx = sx45(tk)
        parts.append(f'<line x1="{gx:.1f}" y1="{y_c_top - 4}" x2="{gx:.1f}" y2="{y_c_bot - 2}" stroke="{RULE if tk else RULE_S}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y_c_bot + 12}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{INK3}">{tk}</text>')
    parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{y_c_bot + 23}" text-anchor="middle" font-family="{FONT_SANS}" font-size="9" fill="{INK3}">Tasks passed on all three runs (of 45)</text>')

    for i, (lbl, bef, aft) in enumerate(items_c):
        yc = y_c_top + i * rh_c + rh_c / 2 - 2
        bh = 12
        parts.append(f'<text x="{x_lbl}" y="{yc + 3.5:.1f}" font-family="{FONT_SANS}" font-size="10.2" fill="{INK}">{E(lbl)}</text>')
        if aft > 0:
            parts.append(f'<rect x="{x0:.1f}" y="{yc - bh / 2:.1f}" width="{sx45(aft) - x0:.1f}" height="{bh}" fill="{INK}"/>')
        if bef > aft:
            xf = sx45(aft)
            parts.append(f'<rect x="{xf:.1f}" y="{yc - bh / 2:.1f}" width="{sx45(bef) - xf:.1f}" height="{bh}" fill="url(#f7-hatch-amber)" stroke="{AMBER}" stroke-width="1"/>')
        parts.append(f'<text x="{W - 4}" y="{yc + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="10" font-weight="500" fill="{AMBER}">{bef} → {aft}</text>')

    parts.append("</svg>")
    return _wrap_fig(num, "".join(parts), cap)


PAPER_FIGS = {
    "field_plate": fig_field_plate,
    "language": fig_language_audit,
    "frontier": fig_cost_frontier,
    "speech": fig_speech_wer,
    "phone": fig_phone_calls,
    "channel": fig_channel_econ_ussd,
    "training": fig_adaptation,
}
