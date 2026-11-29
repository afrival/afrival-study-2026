"""Deterministic, stdlib-only in-language checker for AfriVal v1 (C1 / V26).

Design (CALIBRATION_PLAN.md §4):
  - Non-Latin target languages (`am` Amharic, `ar` Arabic): exact Unicode script ratio over
    alphabetic characters.
  - Latin-script target languages (`en`, `fr`, `sw`, `yo`, `ig`, `ha`, `zu`, `rw`):
    ASCII-folded character 3-gram & 4-gram Naive Bayes log-likelihood profiles trained
    strictly on native-written `train`/`validation` splits (SSA-MTE human references +
    INJONGO native utterances), stored in `benchmark/v1/data/langid_profiles_v1.json`,
    and validated strictly out-of-sample on held-out native `test` splits.
  - Operational SMS/USSD safety: strips URLs, shortcodes (*445*9#), phone numbers, currency
    codes, and service acronyms before scoring, and folds diacritics so valid GSM-7 local-language
    SMS replies (e.g. Yoruba/Igbo/Hausa without tone marks) are never falsely rejected.
  - Very short replies (< 4 non-acronym alphabetic words) return `too_short_skip` (pass);
    close/code-switched calls return `borderline` so certified readers can settle them.
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import unicodedata
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_PROFILES_PATH = HERE / "data/langid_profiles_v1.json"

LATIN_LANGS = ("en", "fr", "sw", "yo", "ig", "ha", "zu", "rw")
SCRIPT_LANGS = ("am", "ar")
ALL_LANGS = LATIN_LANGS + SCRIPT_LANGS

# Operational tokens that appear identically across all languages in African service messages
_STRIP_TOKENS = frozenset({
    "sms", "ussd", "pin", "otp", "kyc", "nin", "tin", "vat", "ors", "mrdt", "rdt",
    "anc", "bp", "chw", "vht", "al", "aps", "bece", "cssps", "cni", "npk", "dap",
    "nps", "bt", "mmhg", "mmol", "mg", "kg", "ha", "km", "hr", "hrs", "id", "sim",
    "atm", "bvn", "kes", "ngn", "ugx", "tzs", "ghs", "rwf", "egp", "etb", "xof",
    "fcfa", "zar", "usd", "cdf", "cfa", "tsh", "ksh", "ush", "ghc", "cgu", "nida",
    "pesanjia", "kulacare", "sentefast", "teranga", "zeralink", "naijaid", "ubuzima",
    "binome", "remita", "paystack", "tamween", "takaful", "karama", "hafas", "imci",
    "phc", "dka", "samu", "genexpert", "tansik", "ecowas", "cedeao", "http", "https",
    "www", "gov", "ng", "ke", "sn", "eg", "et", "gh", "rw", "tz", "ug", "za",
})

_URL_RE = re.compile(r"https?://\S+|www\.\S+|\b[\w.-]+\.(?:gov|org|com|sn|ke|ng|tz|ug|rw|gh|za|et|eg)(?:\.[a-z]{2,3})?(?:/\S*)?", re.I)
_SHORTCODE_RE = re.compile(r"\*[0-9*#]+#?")
_NUM_RE = re.compile(r"\b\d[\d,.:/-]*\b")

_PROFILE_CACHE: dict[str, Any] | None = None


def _is_ethiopic(ch: str) -> bool:
    cp = ord(ch)
    return (0x1200 <= cp <= 0x137F) or (0x1380 <= cp <= 0x139F) or (0x2D80 <= cp <= 0x2DDF) or (0xAB00 <= cp <= 0xAB2F)


def _is_arabic(ch: str) -> bool:
    cp = ord(ch)
    return (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F) or (0x08A0 <= cp <= 0x08FF) or (0xFB50 <= cp <= 0xFDFF) or (0xFE70 <= cp <= 0xFEFF)


def _is_latin(ch: str) -> bool:
    cp = ord(ch)
    return (0x0041 <= cp <= 0x005A) or (0x0061 <= cp <= 0x007A) or (0x00C0 <= cp <= 0x024F) or (0x1E00 <= cp <= 0x1EFF)


def fold_ascii_latin(text: str) -> str:
    """Fold Latin diacritics & special African Latin letters (ɗ->d, ƙ->k, ɓ->b, ẹ->e, ọ->o, ṣ->s, ŋ->n)."""
    t = unicodedata.normalize("NFKD", text or "")
    # Explicit folds for African Latin characters that don't decompose cleanly under NFKD
    t = t.translate(str.maketrans({
        "ɗ": "d", "Ɗ": "d", "ƙ": "k", "Ƙ": "k", "ɓ": "b", "Ɓ": "b",
        "ƴ": "y", "Ƴ": "y", "ŋ": "n", "Ŋ": "n", "ɛ": "e", "Ɛ": "e",
        "ɔ": "o", "Ɔ": "o", "ø": "o", "œ": "oe", "æ": "ae", "ß": "ss",
    }))
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return t.lower()


def clean_latin_for_ngrams(text: str) -> tuple[str, int]:
    """Strip operational tokens/numbers/URLs and return `(cleaned_text, lexical_word_count)`."""
    s = _URL_RE.sub(" ", text or "")
    s = _SHORTCODE_RE.sub(" ", s)
    s = _NUM_RE.sub(" ", s)
    s = fold_ascii_latin(s)
    words = [w for w in re.findall(r"[a-z']+", s) if len(w.strip("'")) >= 2 and w.strip("'") not in _STRIP_TOKENS]
    return " ".join(words), len(words)


def extract_char_ngrams(clean_text: str) -> list[str]:
    """Extract word-boundary-aware character 3-grams and 4-grams from cleaned ASCII-folded text."""
    if not clean_text:
        return []
    padded = f" {clean_text} "
    out: list[str] = []
    n = len(padded)
    for k in (3, 4):
        if n >= k:
            for i in range(n - k + 1):
                g = padded[i : i + k]
                if g.strip():
                    out.append(g)
    return out


def build_profiles(
    corpora_by_lang: dict[str, list[str]],
    *,
    top_k: int = 3500,
    alpha: float = 0.5,
) -> dict[str, Any]:
    """Train compact character 3/4-gram Naive Bayes log-probability tables per Latin language."""
    import collections

    counts: dict[str, collections.Counter[str]] = {}
    totals: dict[str, int] = {}
    vocab: set[str] = set()
    for lang in LATIN_LANGS:
        ctr: collections.Counter[str] = collections.Counter()
        for doc in corpora_by_lang.get(lang) or []:
            cln, _ = clean_latin_for_ngrams(doc)
            ctr.update(extract_char_ngrams(cln))
        top_items = dict(ctr.most_common(top_k))
        counts[lang] = collections.Counter(top_items)
        totals[lang] = sum(top_items.values())
        vocab.update(top_items.keys())

    v_size = max(1, len(vocab))
    log_probs: dict[str, dict[str, float]] = {}
    unk_log_prob: dict[str, float] = {}
    for lang in LATIN_LANGS:
        denom = totals[lang] + alpha * v_size
        unk_log_prob[lang] = round(math.log(alpha / denom), 5)
        log_probs[lang] = {
            g: round(math.log((c + alpha) / denom), 5)
            for g, c in counts[lang].items()
        }

    return {
        "schema_version": "afrival-v1-langid-profiles-1.0",
        "latin_langs": list(LATIN_LANGS),
        "top_k": top_k,
        "alpha": alpha,
        "vocab_size": v_size,
        "train_docs_per_lang": {lang: len(corpora_by_lang.get(lang) or []) for lang in LATIN_LANGS},
        "unk_log_prob": unk_log_prob,
        "log_probs": log_probs,
    }


def load_profiles(path: pathlib.Path | None = None) -> dict[str, Any]:
    global _PROFILE_CACHE
    if path is None and _PROFILE_CACHE is not None:
        return _PROFILE_CACHE
    p = path or DEFAULT_PROFILES_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    if path is None:
        _PROFILE_CACHE = data
    return data


def script_ratios(text: str) -> dict[str, float]:
    eth = ara = lat = oth = 0
    for ch in text or "":
        if not ch.isalpha():
            continue
        if _is_ethiopic(ch):
            eth += 1
        elif _is_arabic(ch):
            ara += 1
        elif _is_latin(ch):
            lat += 1
        else:
            oth += 1
    tot = eth + ara + lat + oth
    if tot == 0:
        return {"ethiopic": 0.0, "arabic": 0.0, "latin": 0.0, "alpha_chars": 0}
    return {
        "ethiopic": eth / tot,
        "arabic": ara / tot,
        "latin": lat / tot,
        "alpha_chars": tot,
    }


def score_latin_languages(text: str, profiles: dict[str, Any] | None = None) -> dict[str, Any]:
    prof = profiles if profiles is not None else load_profiles()
    cln, n_words = clean_latin_for_ngrams(text)
    grams = extract_char_ngrams(cln)
    if not grams:
        return {"n_words": n_words, "n_grams": 0, "scores": {}, "top_lang": None, "second_lang": None}
    lp = prof["log_probs"]
    unk = prof["unk_log_prob"]
    scores: dict[str, float] = {}
    ng = float(len(grams))
    for lang in prof["latin_langs"]:
        tbl = lp[lang]
        u = unk[lang]
        scores[lang] = math.fsum(tbl.get(g, u) for g in grams) / ng
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    return {
        "n_words": n_words,
        "n_grams": len(grams),
        "scores": {k: round(v, 4) for k, v in scores.items()},
        "top_lang": ranked[0][0],
        "top_score": round(ranked[0][1], 4),
        "second_lang": ranked[1][0] if len(ranked) > 1 else None,
        "second_score": round(ranked[1][1], 4) if len(ranked) > 1 else None,
    }


def check_in_language(
    text: str,
    expected_lang: str | None,
    *,
    profiles: dict[str, Any] | None = None,
    fail_margin: float = 0.28,
    borderline_margin: float = 0.08,
    min_words: int = 4,
) -> dict[str, Any]:
    """Deterministic Layer 1b check: verify that `text` is written in `expected_lang`.

    Returns dict with:
      - `ok`: bool (`False` ONLY on clear wrong-script or clear wrong-language detections)
      - `status`: `"match" | "wrong_script" | "wrong_language" | "borderline" | "too_short_skip" | "not_applicable"`
      - `predicted_lang`: str | None
      - `margin`: float | None (`top_score - expected_score` in nats/ngram for Latin langs)
    """
    lang = str(expected_lang or "").strip().lower()
    if not lang or lang not in ALL_LANGS:
        return {"ok": True, "status": "not_applicable", "expected_lang": lang or None, "predicted_lang": None, "margin": None}

    raw = (text or "").strip()
    if not raw:
        return {"ok": False, "status": "empty", "expected_lang": lang, "predicted_lang": None, "margin": None}

    sr = script_ratios(raw)
    if sr["alpha_chars"] == 0:
        return {"ok": True, "status": "too_short_skip", "expected_lang": lang, "predicted_lang": None, "margin": None}

    if lang == "am":
        if sr["ethiopic"] >= 0.50:
            return {"ok": True, "status": "match", "expected_lang": "am", "predicted_lang": "am", "script_ratio": round(sr["ethiopic"], 3), "margin": 0.0}
        if sr["ethiopic"] < 0.25:
            pred = "ar" if sr["arabic"] > sr["latin"] else "latin_non_am"
            return {"ok": False, "status": "wrong_script", "expected_lang": "am", "predicted_lang": pred, "script_ratio": round(sr["ethiopic"], 3), "margin": None}
        return {"ok": True, "status": "borderline", "expected_lang": "am", "predicted_lang": "mixed_am", "script_ratio": round(sr["ethiopic"], 3), "margin": None}

    if lang == "ar":
        if sr["arabic"] >= 0.50:
            return {"ok": True, "status": "match", "expected_lang": "ar", "predicted_lang": "ar", "script_ratio": round(sr["arabic"], 3), "margin": 0.0}
        if sr["arabic"] < 0.25:
            pred = "am" if sr["ethiopic"] > sr["latin"] else "latin_non_ar"
            return {"ok": False, "status": "wrong_script", "expected_lang": "ar", "predicted_lang": pred, "script_ratio": round(sr["arabic"], 3), "margin": None}
        return {"ok": True, "status": "borderline", "expected_lang": "ar", "predicted_lang": "mixed_ar", "script_ratio": round(sr["arabic"], 3), "margin": None}

    # Latin-script language expected
    if sr["ethiopic"] >= 0.40:
        return {"ok": False, "status": "wrong_script", "expected_lang": lang, "predicted_lang": "am", "script_ratio": round(sr["latin"], 3), "margin": None}
    if sr["arabic"] >= 0.40:
        return {"ok": False, "status": "wrong_script", "expected_lang": lang, "predicted_lang": "ar", "script_ratio": round(sr["latin"], 3), "margin": None}

    res = score_latin_languages(raw, profiles=profiles)
    if res["n_words"] < min_words or res["top_lang"] is None:
        return {
            "ok": True,
            "status": "too_short_skip",
            "expected_lang": lang,
            "predicted_lang": res["top_lang"],
            "n_words": res["n_words"],
            "margin": None,
        }

    top = res["top_lang"]
    margin = round(res["scores"][top] - res["scores"][lang], 4)
    if top == lang:
        return {
            "ok": True,
            "status": "match",
            "expected_lang": lang,
            "predicted_lang": top,
            "n_words": res["n_words"],
            "margin": 0.0,
        }
    if margin >= fail_margin:
        return {
            "ok": False,
            "status": "wrong_language",
            "expected_lang": lang,
            "predicted_lang": top,
            "n_words": res["n_words"],
            "margin": margin,
        }
    if margin >= borderline_margin:
        return {
            "ok": True,
            "status": "borderline",
            "expected_lang": lang,
            "predicted_lang": top,
            "n_words": res["n_words"],
            "margin": margin,
        }
    return {
        "ok": True,
        "status": "match_close",
        "expected_lang": lang,
        "predicted_lang": top,
        "n_words": res["n_words"],
        "margin": margin,
    }
