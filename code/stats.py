"""Statistical engine for AfriVal v1. Standard library only.

Implements V1 and V10 statistical requirements:
  - Engine-clustered resampling (`B = 2,000`, fixed seeds, `math.fsum` for Python 3.11-3.13
    reproducibility) following Miller (2024).
  - Effective-sample-size (`N_eff`) Wilson and Jeffreys Beta(0.5, 0.5) intervals at 0%/100%
    boundaries and small effective sample sizes following Bowyer et al. (2025).
  - Paired comparisons across models, language twins, style twins, and channel twins.
  - Simultaneous rank ranges and pairwise-significance tie groups.
  - Consistency (`pass^k`, default k = 4) with engine-clustered intervals.
  - Design-stage and calibration-stage resolution / power tables.
  - Symmetric V10 own-maker audit (always computes full-bank and leave-own-maker-out scores;
    headline switches only if gap > 0.03 AND 95% CI lower bound > 0).
"""
from __future__ import annotations

import math
import random
from typing import Any, Sequence

Z_95 = 1.959963984540054
Z_80 = 0.8416212335729143
DEFAULT_DRAWS = 2000
DEFAULT_SEED = 20261123


def fmean(vals: Sequence[float]) -> float:
    return math.fsum(vals) / len(vals) if vals else float("nan")


def percentile_sorted(sorted_vals: Sequence[float], q: float) -> float:
    """Deterministic quantile matching v0.1 indexing on sorted bootstrap draws."""
    if not sorted_vals:
        return float("nan")
    n = len(sorted_vals)
    if q <= 0.5:
        idx = max(0, min(n - 1, int(q * n)))
    else:
        idx = max(0, min(n - 1, int(q * n) - 1))
    return float(sorted_vals[idx])


def spearman(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Tie-aware Spearman rank correlation rounded to 9 decimals (exact match to v0.1)."""
    def _rank(v: Sequence[float]) -> list[float]:
        rvals = [round(float(x), 9) for x in v]
        order = sorted(range(len(rvals)), key=lambda i: rvals[i])
        out = [0.0] * len(rvals)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and rvals[order[j + 1]] == rvals[order[i]]:
                j += 1
            avg_rank = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                out[order[k]] = avg_rank
            i = j + 1
        return out

    if len(xs) < 3 or len(xs) != len(ys):
        return float("nan")
    rx, ry = _rank(xs), _rank(ys)
    mx, my = math.fsum(rx) / len(rx), math.fsum(ry) / len(ry)
    num = math.fsum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den_x = math.fsum((a - mx) ** 2 for a in rx)
    den_y = math.fsum((b - my) ** 2 for b in ry)
    den = math.sqrt(den_x * den_y)
    return num / den if den else float("nan")


# ---------------------------------------------------------------------------
# Pure-stdlib Wilson and Jeffreys Beta(0.5, 0.5) intervals
# ---------------------------------------------------------------------------

def wilson_ci(p: float, n_eff: float, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for proportion `p` with effective sample size `n_eff`."""
    if n_eff <= 0 or math.isnan(p):
        return float("nan"), float("nan")
    p = max(0.0, min(1.0, p))
    z2 = z * z
    denom = 1.0 + z2 / n_eff
    centre = (p + z2 / (2.0 * n_eff)) / denom
    half = z * math.sqrt(max(0.0, p * (1.0 - p) / n_eff + z2 / (4.0 * n_eff * n_eff))) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for regularized incomplete beta I_x(a, b) (Lentz's method)."""
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _reg_inc_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log(1.0 - x) - lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _beta_quantile(a: float, b: float, q: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _reg_inc_beta(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def jeffreys_ci(p: float, n_eff: float, alpha: float = 0.05) -> tuple[float, float]:
    """Equal-tailed Jeffreys Bayesian credible interval Beta(k + 0.5, n - k + 0.5)."""
    if n_eff <= 0 or math.isnan(p):
        return float("nan"), float("nan")
    p = max(0.0, min(1.0, p))
    k = p * n_eff
    lo = 0.0 if k <= 1e-12 else _beta_quantile(k + 0.5, n_eff - k + 0.5, alpha / 2.0)
    hi = 1.0 if (n_eff - k) <= 1e-12 else _beta_quantile(k + 0.5, n_eff - k + 0.5, 1.0 - alpha / 2.0)
    return max(0.0, lo), min(1.0, hi)


# ---------------------------------------------------------------------------
# Engine clustering & ICC
# ---------------------------------------------------------------------------

def cluster_design_effect(by_engine: dict[str, Sequence[float]]) -> dict[str, float]:
    """Estimate one-way ANOVA intra-engine correlation (ICC), design effect, and N_eff."""
    groups = [list(v) for v in by_engine.values() if v]
    g = len(groups)
    n = sum(len(v) for v in groups)
    if g == 0 or n == 0:
        return {"engines": 0, "items": 0, "icc": 0.0, "deff": 1.0, "n_eff": 0.0}
    if g == n or g < 2:
        # Each item is its own engine (e.g. pilot v0.1 tasks) or single engine
        return {"engines": float(g), "items": float(n), "icc": 0.0, "deff": 1.0, "n_eff": float(n)}

    grand = math.fsum(x for grp in groups for x in grp) / n
    ss_between = math.fsum(len(grp) * ((math.fsum(grp) / len(grp)) - grand) ** 2 for grp in groups)
    ss_within = math.fsum((x - (math.fsum(grp) / len(grp))) ** 2 for grp in groups for x in grp)
    ms_between = ss_between / (g - 1)
    df_within = n - g
    ms_within = ss_within / df_within if df_within > 0 else 0.0

    # Harmonic-adjusted average cluster size n0
    sum_n2 = math.fsum(len(grp) ** 2 for grp in groups)
    n0 = (n - sum_n2 / n) / (g - 1)
    denom = ms_between + (n0 - 1.0) * ms_within
    icc = max(0.0, min(1.0, (ms_between - ms_within) / denom)) if denom > 1e-15 else 0.0
    m_bar = n / g
    deff = 1.0 + max(0.0, m_bar - 1.0) * icc
    n_eff = n / deff
    return {
        "engines": float(g),
        "items": float(n),
        "icc": icc,
        "deff": deff,
        "n_eff": n_eff,
    }


def cluster_bootstrap_ci(
    by_engine: dict[str, Sequence[float]],
    *,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
    small_sample_adjust: bool = False,
) -> dict[str, Any]:
    """Mean across scenarios with 95% CI from resampling scenario engines.

    - Weights every scenario equally (`sum(vals) / total_scenarios`).
    - When bootstrap collapses (`hi - lo < 1e-9`, i.e., unanimous 0% or 100%), uses
      `N_eff`-adjusted Wilson score interval (matching v0.1 exactly when each task is
      its own engine).
    - Also returns `wilson_ci` and `jeffreys_ci` computed at `N_eff`.
    - When `small_sample_adjust=True` and `N_eff < 30`, widens the reported interval
      conservatively to cover both clustered bootstrap and `N_eff`-adjusted Wilson.
    """
    keys = sorted(k for k, v in by_engine.items() if v)
    if not keys:
        return {
            "mean": float("nan"), "lo": float("nan"), "hi": float("nan"),
            "boot_lo": float("nan"), "boot_hi": float("nan"),
            "wilson_lo": float("nan"), "wilson_hi": float("nan"),
            "jeffreys_lo": float("nan"), "jeffreys_hi": float("nan"),
            "engines": 0, "items": 0, "icc": 0.0, "deff": 1.0, "n_eff": 0.0, "method": "empty",
        }

    # Precompute (sum, count) per engine for fast, exact scenario-weighted resampling
    eng_stats = [(math.fsum(by_engine[k]), len(by_engine[k])) for k in keys]
    total_sum = math.fsum(s for s, _ in eng_stats)
    total_n = sum(c for _, c in eng_stats)
    mean = total_sum / total_n

    cl = cluster_design_effect({k: by_engine[k] for k in keys})
    n_eff = cl["n_eff"]
    w_lo, w_hi = wilson_ci(mean, n_eff, z=1.96)
    j_lo, j_hi = jeffreys_ci(mean, n_eff)

    rng = random.Random(seed)
    g = len(eng_stats)
    sims: list[float] = []
    for _ in range(draws):
        s_acc = 0.0
        n_acc = 0
        for _ in range(g):
            es, en = eng_stats[rng.randrange(g)]
            s_acc += es
            n_acc += en
        sims.append(s_acc / n_acc)
    sims.sort()
    b_lo = percentile_sorted(sims, 0.025)
    b_hi = percentile_sorted(sims, 0.975)

    if b_hi - b_lo < 1e-9:
        lo, hi = w_lo, w_hi
        method = "wilson_neff_boundary"
    elif small_sample_adjust and n_eff < 30.0:
        lo, hi = min(b_lo, w_lo), max(b_hi, w_hi)
        method = "cluster_bootstrap_wilson_union"
    else:
        lo, hi = b_lo, b_hi
        method = "cluster_bootstrap"

    return {
        "mean": mean,
        "lo": lo,
        "hi": hi,
        "boot_lo": b_lo,
        "boot_hi": b_hi,
        "wilson_lo": w_lo,
        "wilson_hi": w_hi,
        "jeffreys_lo": j_lo,
        "jeffreys_hi": j_hi,
        "engines": int(cl["engines"]),
        "items": int(cl["items"]),
        "icc": round(cl["icc"], 4),
        "deff": round(cl["deff"], 4),
        "n_eff": round(n_eff, 2),
        "method": method,
    }


# ---------------------------------------------------------------------------
# Paired gaps, rank ranges, pass^k consistency, resolution table, own-maker audit
# ---------------------------------------------------------------------------

def paired_gap(
    by_engine_a: dict[str, dict[str, float]],
    by_engine_b: dict[str, dict[str, float]],
    *,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Paired clustered difference (A - B) over shared (engine_id, scenario_id) pairs.

    Input shape: `{engine_id: {scenario_id: score}}`.
    """
    shared_engines: list[tuple[str, list[tuple[float, float]]]] = []
    for eid in sorted(set(by_engine_a) & set(by_engine_b)):
        sa, sb = by_engine_a[eid], by_engine_b[eid]
        sids = sorted(set(sa) & set(sb))
        if sids:
            shared_engines.append((eid, [(float(sa[s]), float(sb[s])) for s in sids]))

    if not shared_engines:
        return {
            "diff": float("nan"), "lo": float("nan"), "hi": float("nan"),
            "mean_a": float("nan"), "mean_b": float("nan"),
            "separable": False, "p_two_sided": float("nan"),
            "engines": 0, "pairs": 0, "discordant_rate": float("nan"),
        }

    eng_diffs = [(math.fsum(a - b for a, b in pairs), len(pairs)) for _, pairs in shared_engines]
    all_pairs = [p for _, pairs in shared_engines for p in pairs]
    n_pairs = len(all_pairs)
    mean_a = math.fsum(a for a, _ in all_pairs) / n_pairs
    mean_b = math.fsum(b for _, b in all_pairs) / n_pairs
    diff = mean_a - mean_b
    disc = sum(1 for a, b in all_pairs if abs(a - b) > 1e-9) / n_pairs

    rng = random.Random(seed)
    g = len(eng_diffs)
    sims: list[float] = []
    for _ in range(draws):
        ds = 0.0
        dn = 0
        for _ in range(g):
            es, en = eng_diffs[rng.randrange(g)]
            ds += es
            dn += en
        sims.append(ds / dn)
    sims.sort()
    lo = percentile_sorted(sims, 0.025)
    hi = percentile_sorted(sims, 0.975)

    # Two-sided bootstrap p-value against H0: diff == 0
    ge0 = sum(1 for x in sims if x >= 0.0)
    le0 = sum(1 for x in sims if x <= 0.0)
    p_two = min(1.0, 2.0 * min(ge0, le0) / draws)

    return {
        "diff": diff,
        "lo": lo,
        "hi": hi,
        "mean_a": mean_a,
        "mean_b": mean_b,
        "separable": bool(lo > 0.0 or hi < 0.0),
        "p_two_sided": round(p_two, 4),
        "engines": g,
        "pairs": n_pairs,
        "discordant_rate": round(disc, 4),
    }


def rank_ranges(
    model_by_engine: dict[str, dict[str, dict[str, float]]],
    *,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
) -> dict[str, dict[str, Any]]:
    """Compute bootstrap rank ranges [rank_lo, rank_hi] and pairwise-significance rank bounds.

    - `boot_rank_best` / `boot_rank_worst`: 2.5th to 97.5th percentile of simultaneous
      engine-resampled ranks (1 = best).
    - `sig_rank_best`: 1 + count of other models significantly better (paired 95% CI > 0).
    - `sig_rank_worst`: M - count of other models significantly worse (paired 95% CI < 0).
    - `tied_with`: sorted list of other model IDs whose paired 95% CI includes 0.
    """
    mids = sorted(model_by_engine)
    if not mids:
        return {}
    shared_eids = sorted(set.intersection(*(set(model_by_engine[m]) for m in mids)))
    if not shared_eids:
        shared_eids = sorted({eid for m in mids for eid in model_by_engine[m]})

    # Precompute per-model, per-engine (sum, count)
    per_m_eng: dict[str, list[tuple[float, int]]] = {}
    point_means: dict[str, float] = {}
    for m in mids:
        row = []
        tot_s, tot_n = 0.0, 0
        for eid in shared_eids:
            vals = list((model_by_engine[m].get(eid) or {}).values())
            s, c = math.fsum(vals), len(vals)
            row.append((s, c))
            tot_s += s
            tot_n += c
        per_m_eng[m] = row
        point_means[m] = tot_s / tot_n if tot_n else float("nan")

    rng = random.Random(seed)
    g = len(shared_eids)
    rank_draws: dict[str, list[int]] = {m: [] for m in mids}
    for _ in range(draws):
        picks = [rng.randrange(g) for _ in range(g)]
        scores = []
        for m in mids:
            s_acc = math.fsum(per_m_eng[m][i][0] for i in picks)
            n_acc = sum(per_m_eng[m][i][1] for i in picks)
            scores.append((round(s_acc / n_acc, 9) if n_acc else -1.0, m))
        # Competition ranking (1, 1, 3...) descending
        scores.sort(key=lambda x: -x[0])
        i = 0
        while i < len(scores):
            j = i
            while j + 1 < len(scores) and scores[j + 1][0] == scores[i][0]:
                j += 1
            for k in range(i, j + 1):
                rank_draws[scores[k][1]].append(i + 1)
            i = j + 1

    # Pairwise significance bounds (Scale / SEAL style)
    better_count = {m: 0 for m in mids}
    worse_count = {m: 0 for m in mids}
    tied_with: dict[str, list[str]] = {m: [] for m in mids}
    for i, a in enumerate(mids):
        for b in mids[i + 1:]:
            pg = paired_gap(model_by_engine[a], model_by_engine[b], draws=min(draws, 1000), seed=seed)
            if pg["lo"] > 0.0:
                worse_count[a] += 1
                better_count[b] += 1
            elif pg["hi"] < 0.0:
                better_count[a] += 1
                worse_count[b] += 1
            else:
                tied_with[a].append(b)
                tied_with[b].append(a)

    M = len(mids)
    out: dict[str, dict[str, Any]] = {}
    for m in mids:
        rd = sorted(rank_draws[m])
        out[m] = {
            "mean": point_means[m],
            "boot_rank_best": int(percentile_sorted(rd, 0.025)),
            "boot_rank_worst": int(percentile_sorted(rd, 0.975)),
            "sig_rank_best": 1 + better_count[m],
            "sig_rank_worst": M - worse_count[m],
            "tied_with": sorted(tied_with[m]),
        }
    return out


def pass_k(
    engine_scenario_runs: dict[str, dict[str, Sequence[bool]]],
    *,
    k: int = 4,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Compute consistency `pass^k` (unbiased probability of succeeding on all k runs).

    Input: `{engine_id: {scenario_id: [bool, ...]}}` for scenarios with at least `k` runs.
    """
    by_engine: dict[str, list[float]] = {}
    skipped = 0
    for eid, scens in sorted(engine_scenario_runs.items()):
        vals = []
        for _, runs in sorted(scens.items()):
            n = len(runs)
            if n < k:
                skipped += 1
                continue
            c = sum(1 for r in runs if r)
            vals.append(math.comb(c, k) / math.comb(n, k))
        if vals:
            by_engine[eid] = vals
    ci = cluster_bootstrap_ci(by_engine, draws=draws, seed=seed)
    return {
        "k": k,
        "pass_k": ci["mean"],
        "lo": ci["lo"],
        "hi": ci["hi"],
        "engines": ci["engines"],
        "scenarios": ci["items"],
        "skipped_under_k": skipped,
    }


def resolution_row(
    label: str,
    n_scenarios: int,
    n_engines: int,
    *,
    discordant_rate: float = 0.175,
    icc: float = 0.20,
    power_z: float = Z_80,
    alpha_z: float = Z_95,
) -> dict[str, Any]:
    """Compute clustered paired 95% CI half-width and 80%-power MDE (in percentage points)."""
    m_bar = n_scenarios / max(1, n_engines)
    deff = 1.0 + max(0.0, m_bar - 1.0) * icc
    n_eff = n_scenarios / deff
    se = math.sqrt(discordant_rate / max(1.0, n_eff))
    half_width = alpha_z * se
    mde = (alpha_z + power_z) * se
    return {
        "comparison": label,
        "scenarios": n_scenarios,
        "engines": n_engines,
        "deff": round(deff, 3),
        "n_eff": round(n_eff, 1),
        "ci_half_width_pts": round(100.0 * half_width, 1),
        "mde_80_pts": round(100.0 * mde, 1),
    }


def v1_design_resolution_table(
    discordant_rate: float = 0.175,
    icc: float = 0.20,
) -> list[dict[str, Any]]:
    """Resolution table for version 1 as decided on 25 November 2026 (V20 to V22).

    Engine counts are the engines in the run, not the engines built: 84 interactive engines are built, a fifth
    (17) are sealed until the next redraw, and 67 are in the run; all 30 batch engines are in the run. The private
    set is 600 of the bank's 800 scenarios. A sector has about 11 of the 67 engines and a country about 7.
    `discordant_rate` and `icc` are starting values that the open quarter measures.
    """
    rows = [
        ("Two models, private set", 600, 67),
        ("Two models, one sector, private set", 100, 11),
        ("One model, one language against its reference twin, private set", 60, 7),
        ("One model, SMS and USSD against chat", 300, 67),
        ("One model, tidy against typed-style", 200, 67),
        ("One model, four runs against one", 216, 67),
        ("One model, default effort against lowest", 216, 67),
        ("Two models, hard tier (whole batches), private set", 68, 30),
    ]
    return [resolution_row(label, n, engines, discordant_rate=discordant_rate, icc=icc) for label, n, engines in rows]


def own_maker_audit(
    candidate_vendor: str,
    by_engine_items: dict[str, dict[str, tuple[float, str]]],
    *,
    threshold: float = 0.03,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Symmetric V10 own-maker audit for one model.

    `by_engine_items`: `{engine_id: {scenario_id: (score, author_vendor)}}`.
    Always reports `full_score` and `leave_own_maker_out_score` side by side.
    `switch_headline` triggers ONLY if `gap > threshold` AND `ci_lo > 0.0`.
    """
    full_by_eng: dict[str, list[float]] = {}
    own_by_eng: dict[str, list[float]] = {}
    other_by_eng: dict[str, list[float]] = {}
    for eid, items in sorted(by_engine_items.items()):
        f_vals, o_vals, x_vals = [], [], []
        for _, (score, maker) in sorted(items.items()):
            f_vals.append(float(score))
            if maker == candidate_vendor:
                o_vals.append(float(score))
            else:
                x_vals.append(float(score))
        if f_vals:
            full_by_eng[eid] = f_vals
        if o_vals:
            own_by_eng[eid] = o_vals
        if x_vals:
            other_by_eng[eid] = x_vals

    full_ci = cluster_bootstrap_ci(full_by_eng, draws=draws, seed=seed)
    other_ci = cluster_bootstrap_ci(other_by_eng, draws=draws, seed=seed)
    own_ci = cluster_bootstrap_ci(own_by_eng, draws=draws, seed=seed)

    # Clustered bootstrap of (own_mean - other_mean) resampling engines that hold items
    all_eids = sorted(full_by_eng)
    if not own_by_eng or not other_by_eng:
        return {
            "vendor": candidate_vendor,
            "full_score": full_ci["mean"],
            "full_ci": [full_ci["lo"], full_ci["hi"]],
            "leave_own_maker_out_score": other_ci["mean"],
            "leave_own_maker_out_ci": [other_ci["lo"], other_ci["hi"]],
            "own_items_score": own_ci["mean"],
            "own_items_n": own_ci["items"],
            "other_items_n": other_ci["items"],
            "own_minus_other": float("nan"),
            "gap_ci": [float("nan"), float("nan")],
            "switch_headline": False,
        }

    rng = random.Random(seed)
    eng_o = {e: (math.fsum(own_by_eng.get(e, ())), len(own_by_eng.get(e, ()))) for e in all_eids}
    eng_x = {e: (math.fsum(other_by_eng.get(e, ())), len(other_by_eng.get(e, ()))) for e in all_eids}
    g = len(all_eids)
    sims: list[float] = []
    for _ in range(draws):
        so = sx = 0.0
        no = nx = 0
        for _ in range(g):
            e = all_eids[rng.randrange(g)]
            a, b = eng_o[e]; so += a; no += b
            c, d = eng_x[e]; sx += c; nx += d
        if no > 0 and nx > 0:
            sims.append((so / no) - (sx / nx))
    sims.sort()
    gap = own_ci["mean"] - other_ci["mean"]
    g_lo = percentile_sorted(sims, 0.025) if sims else float("nan")
    g_hi = percentile_sorted(sims, 0.975) if sims else float("nan")

    # Within-engine stratified difference (protects against writer-mix confounding across easy vs hard engines)
    shared_eids = [e for e in all_eids if own_by_eng.get(e) and other_by_eng.get(e)]
    if shared_eids:
        we_diffs = [(fmean(own_by_eng[e]) - fmean(other_by_eng[e]), len(own_by_eng[e])) for e in shared_eids]
        we_gap = math.fsum(d * w for d, w in we_diffs) / sum(w for _, w in we_diffs)
        rng_we = random.Random(seed + 17)
        we_sims: list[float] = []
        gw = len(we_diffs)
        for _ in range(draws):
            ds = 0.0
            dw = 0
            for _ in range(gw):
                d, w = we_diffs[rng_we.randrange(gw)]
                ds += d * w
                dw += w
            we_sims.append(ds / dw)
        we_sims.sort()
        we_lo = percentile_sorted(we_sims, 0.025)
        we_hi = percentile_sorted(we_sims, 0.975)
    else:
        we_gap = we_lo = we_hi = float("nan")

    switch = bool(not math.isnan(we_gap) and not math.isnan(we_lo) and we_gap > threshold and we_lo > 0.0) if shared_eids else bool(not math.isnan(gap) and not math.isnan(g_lo) and gap > threshold and g_lo > 0.0)

    return {
        "vendor": candidate_vendor,
        "full_score": full_ci["mean"],
        "full_ci": [full_ci["lo"], full_ci["hi"]],
        "leave_own_maker_out_score": other_ci["mean"],
        "leave_own_maker_out_ci": [other_ci["lo"], other_ci["hi"]],
        "own_items_score": own_ci["mean"],
        "own_items_n": own_ci["items"],
        "other_items_n": other_ci["items"],
        "own_minus_other": gap,
        "gap_ci": [g_lo, g_hi],
        "within_engine_gap": we_gap,
        "within_engine_gap_ci": [we_lo, we_hi],
        "shared_engines": len(shared_eids),
        "switch_headline": switch,
    }


def spearman_bootstrap_ci(
    xs: Sequence[float],
    ys: Sequence[float],
    *,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Spearman rank agreement with 95% model-resampling bootstrap CI (V13 #3 & V16)."""
    n = len(xs)
    if n < 3 or n != len(ys):
        return {"rho": float("nan"), "lo": float("nan"), "hi": float("nan"), "n": n}
    rho = spearman(xs, ys)
    rng = random.Random(seed)
    sims: list[float] = []
    for _ in range(draws):
        idxs = [rng.randrange(n) for _ in range(n)]
        r = spearman([xs[i] for i in idxs], [ys[i] for i in idxs])
        if not math.isnan(r):
            sims.append(r)
    sims.sort()
    lo = percentile_sorted(sims, 0.025) if sims else float("nan")
    hi = percentile_sorted(sims, 0.975) if sims else float("nan")
    return {"rho": round(rho, 4), "lo": round(lo, 4) if not math.isnan(lo) else float("nan"), "hi": round(hi, 4) if not math.isnan(hi) else float("nan"), "n": n}


def native_written_gate_v13(
    synth_scores: Sequence[float],
    native_scores: Sequence[float],
    *,
    bar: float = 0.80,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """V13 #3 native-written check decision with its 95% model-resample interval.

    - `withhold`: whole interval below `bar` (`hi < bar`)
    - `pass_marked`: interval straddles `bar` (`lo < bar <= hi`)
    - `pass`: whole interval at or above `bar` (`lo >= bar`)
    """
    res = spearman_bootstrap_ci(synth_scores, native_scores, draws=draws, seed=seed)
    lo, hi = res["lo"], res["hi"]
    if math.isnan(lo) or math.isnan(hi):
        decision = "insufficient_data"
    elif hi < bar:
        decision = "withhold"
    elif lo < bar:
        decision = "pass_marked"
    else:
        decision = "pass"
    return {**res, "bar": bar, "decision": decision}


def evaluate_hard_tier_band_v13(
    whole_batch_by_model: dict[str, float],
    record_acc_by_model: dict[str, float],
    frontier_model_ids: Sequence[str],
    *,
    max_top: float = 0.70,
    min_frontier_nonzero_share: float = 1.0 / 3.0,
) -> dict[str, Any]:
    """V13 #2 hard-tier band gate: best model <= 70% whole-batch AND >= 1/3 frontier > 0."""
    if not whole_batch_by_model:
        return {"in_band": False, "reason": "no_models"}
    best_model = max(whole_batch_by_model, key=lambda m: whole_batch_by_model[m])
    best_whole = float(whole_batch_by_model[best_model])
    f_ids = [m for m in frontier_model_ids if m in whole_batch_by_model]
    nonzero_f = [m for m in f_ids if whole_batch_by_model[m] > 0.0]
    nonzero_share = (len(nonzero_f) / len(f_ids)) if f_ids else 0.0
    below_ceiling = best_whole <= max_top + 1e-9
    above_floor = nonzero_share + 1e-9 >= min_frontier_nonzero_share
    return {
        "in_band": bool(below_ceiling and above_floor),
        "below_ceiling_70pct": below_ceiling,
        "above_floor_third_frontier": above_floor,
        "best_model": best_model,
        "best_whole_batch": round(best_whole, 4),
        "frontier_count": len(f_ids),
        "frontier_above_zero_count": len(nonzero_f),
        "frontier_above_zero_share": round(nonzero_share, 4),
        "mean_record_accuracy": round(fmean(list(record_acc_by_model.values())), 4) if record_acc_by_model else None,
        "per_model_whole_batch": {k: round(v, 4) for k, v in sorted(whole_batch_by_model.items())},
        "per_model_record_accuracy": {k: round(v, 4) for k, v in sorted(record_acc_by_model.items())},
    }
