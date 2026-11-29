"""AfriVal 1.0 Voice Metrics & Pre-Committed V2 Certification Engine.

Pure Python 3.11+ standard library only (zero third-party runtime dependencies) so the
certification logic can be audited, tested, and promoted directly into `benchmark/` at C5.

Implements:
  1. Per-language / per-script deterministic text normalization (`normalize_text`),
     including Arabic orthographic & Eastern-digit normalization, Ethiopic/Amharic
     homophone & punctuation normalization, Yoruba/Igbo tone-stripping with subdot
     preservation, and cross-format cardinal number canonicalization.
  2. Corpus-level WER, CER (for agglutinative/word-joining languages `am`, `rw`, `zu`),
     and Numeric-Token Error Rate (NER) with exact Levenshtein alignment.
  3. Cluster-paired bootstrap confidence intervals (speaker-clustered when speaker IDs are
     available, sentence-paired otherwise) with deterministic RNG seed.
  4. Exact V2 3-clause certification evaluator (`evaluate_v2_certification`):
       - Clause 1 (As hard as real speech): two-sided equivalence (TOST via 90% paired
         bootstrap CI wholly inside [-delta, +delta] plus point-estimate bound) in BOTH
         directions, overall (WER, plus CER for am/rw/zu) AND on numbers (NER & number-
         utterance WER), with explicit minimum sample-size gates.
       - Clause 2 (The same order): zero rank reversals on any recognizer pair separable
         on real speech (paired 95% bootstrap CI excluding zero), evaluated head-to-head
         strictly on voices from makers other than both recognizers (V6).
       - Clause 3 (Not one maker's doing): Clauses 1 and 2 hold overall AND for every
         leave-one-speech-maker-out (LOMO) subset, with strict V6 own-maker exclusion.
  5. Analytical TOST statistical power calculator (`tost_power_approx`) proving the
     committed sample sizes have real power to admit calibrated voices and reject
     mismatched ones.
"""
from __future__ import annotations

import collections
import math
import random
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Sequence

# Languages where CER is required alongside WER (VOICE_PLAN.md §2)
CER_LANGUAGES: frozenset[str] = frozenset({"am", "rw", "zu"})

# Languages where tone diacritics are frequently omitted in transcripts/ASR while subdots are phonemic
TONE_STRIP_PRESERVE_SUBDOT_LANGS: frozenset[str] = frozenset({"yo", "ig", "ha"})

# Combining tone marks stripped in yo/ig/ha (preserving U+0323 COMBINING DOT BELOW)
_TONE_COMBINING_MARKS = frozenset({
    "\u0300",  # COMBINING GRAVE ACCENT
    "\u0301",  # COMBINING ACUTE ACCENT
    "\u0302",  # COMBINING CIRCUMFLEX ACCENT
    "\u0303",  # COMBINING TILDE
    "\u0304",  # COMBINING MACRON
    "\u030c",  # COMBINING CARON
})

# Annotation / disfluency tags found in real speech corpora (e.g. Omnilingual ASR <hesitation>)
_TAG_RE = re.compile(r"<[^>]{1,40}>|\[[^\]]{1,40}\]|\((?:laughter|noise|music|cough|inaudible|unintelligible|applause|crosstalk)\)", re.I)

# Zero-width & directional format characters
_ZW_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")

# Arabic harakat / diacritics / tatweel
_AR_DIACRITICS_RE = re.compile(r"[\u064b-\u065f\u0670\u0640\u0610-\u061a\u06d6-\u06ed]")

# Eastern Arabic-Indic and Extended Arabic-Indic digits -> ASCII
_DIGIT_TRANSLATE = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Amharic homophonous Ethiopic character series normalization (standard ALFFA/FLEURS eval map)
_AM_HOMOPHONES = str.maketrans({
    # ha-series: ሐ/ኀ -> ሀ
    "ሐ": "ሀ", "ሑ": "ሁ", "ሒ": "ሂ", "ሓ": "ሃ", "ሔ": "ሄ", "ሕ": "ህ", "ሖ": "ሆ",
    "ኀ": "ሀ", "ኁ": "ሁ", "ኂ": "ሂ", "ኃ": "ሃ", "ኄ": "ሄ", "ኅ": "ህ", "ኆ": "ሆ",
    "ሃ": "ሀ", "ኻ": "ሀ", "ኸ": "ሀ", "ኹ": "ሁ", "ኺ": "ሂ", "ኼ": "ሄ", "ኽ": "ህ", "ኾ": "ሆ",
    # sa-series: ሠ -> ሰ
    "ሠ": "ሰ", "ሡ": "ሱ", "ሢ": "ሲ", "ሣ": "ሳ", "ሤ": "ሴ", "ሥ": "ስ", "ሦ": "ሶ",
    # a-series: ዐ -> አ, ኣ -> አ
    "ዐ": "አ", "ዑ": "ኡ", "ዒ": "ኢ", "ዓ": "አ", "ዔ": "ኤ", "ዕ": "እ", "ዖ": "ኦ", "ኣ": "አ",
    # tsa-series: ፀ -> ጸ
    "ፀ": "ጸ", "ፁ": "ጹ", "ፂ": "ጺ", "ፃ": "ጻ", "ፄ": "ጼ", "ፅ": "ጽ", "ፆ": "ጾ",
})

# Ethiopic punctuation -> space
_ETHIOPIC_PUNCT_RE = re.compile(r"[፡።፣፤፥፦፧፨]+")

# Ethiopic numerals -> integer values (additive/multiplicative)
_ETHIOPIC_NUMS: dict[str, int] = {
    "፩": 1, "፪": 2, "፫": 3, "፬": 4, "፭": 5, "፮": 6, "፯": 7, "፰": 8, "፱": 9,
    "፲": 10, "፳": 20, "፴": 30, "፵": 40, "፶": 50, "፷": 60, "፸": 70, "፹": 80, "፺": 90,
    "፻": 100, "፼": 10000,
}
_ETHIOPIC_NUM_RUN_RE = re.compile(r"[፩-፼]+")

# Comma/space thousands separators inside numbers: e.g. 22,000 -> 22000
_THOUSANDS_RE = re.compile(r"(?<=\d)[,\u066c](?=\d{3}(?!\d))")

# Split glued currency/unit prefix/suffix around digits: KES22000 -> KES 22000, 500shs -> 500 shs
_DIGIT_ALPHA_BOUNDARY_1 = re.compile(r"(\d)([^\W\d_])", re.UNICODE)
_DIGIT_ALPHA_BOUNDARY_2 = re.compile(r"([^\W\d_])(\d)", re.UNICODE)


def _decode_ethiopic_numeral(s: str) -> str:
    """Convert an Ethiopic numeral run (e.g. ፳፪ -> 22, ፪፻ -> 200) to ASCII digits."""
    total = 0
    current = 0
    for ch in s:
        v = _ETHIOPIC_NUMS.get(ch, 0)
        if v == 10000:
            total += (current if current > 0 else 1) * 10000
            current = 0
        elif v == 100:
            current = (current if current > 0 else 1) * 100
        else:
            current += v
    total += current
    return str(total) if total > 0 else s


def _strip_tones_keep_subdot(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    kept = "".join(ch for ch in decomposed if ch not in _TONE_COMBINING_MARKS)
    return unicodedata.normalize("NFC", kept)


def normalize_text(
    text: str,
    lang: str,
    *,
    strip_all_diacritics: bool = False,
) -> str:
    """Deterministic per-language / per-script normalization for ASR WER/CER scoring."""
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", str(text))
    s = _ZW_RE.sub("", s)
    s = _TAG_RE.sub(" ", s)
    s = s.translate(_DIGIT_TRANSLATE)
    s = _THOUSANDS_RE.sub("", s)

    # Normalize apostrophes and dashes
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    s = s.replace("\u2013", " ").replace("\u2014", " ").replace("-", " ")

    lg = (lang or "en").lower().split("-")[0].split("_")[0]

    if lg == "ar":
        s = _AR_DIACRITICS_RE.sub("", s)
        s = re.sub(r"[أإآٱ]", "ا", s)
        s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
        s = re.sub(r"[،؛؟«»ـ]", " ", s)
    elif lg == "am":
        s = _ETHIOPIC_PUNCT_RE.sub(" ", s)
        s = _ETHIOPIC_NUM_RUN_RE.sub(lambda m: " " + _decode_ethiopic_numeral(m.group(0)) + " ", s)
        s = s.translate(_AM_HOMOPHONES)
    elif lg in TONE_STRIP_PRESERVE_SUBDOT_LANGS:
        s = s.lower()
        if strip_all_diacritics:
            s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
            s = unicodedata.normalize("NFC", s)
        else:
            s = _strip_tones_keep_subdot(s)
    elif lg == "fr":
        s = s.lower()
        s = s.replace("œ", "oe").replace("æ", "ae")
        # Separate French elisions cleanly (l'argent -> l argent) so token boundaries match across recognizers
        s = re.sub(r"\b([cdjlmnst]|qu)'", r"\1 ", s)
    else:
        s = s.lower()

    # Separate digits glued to letters (e.g. KES22000 -> kes 22000)
    s = _DIGIT_ALPHA_BOUNDARY_1.sub(r"\1 \2", s)
    s = _DIGIT_ALPHA_BOUNDARY_2.sub(r"\1 \2", s)

    # Strip remaining punctuation while preserving letters, digits, combining marks, and intra-word apostrophes
    cleaned_chars: list[str] = []
    n = len(s)
    for idx, ch in enumerate(s):
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "N", "M"):
            cleaned_chars.append(ch)
        elif ch == "'" and 0 < idx < n - 1 and s[idx - 1].isalpha() and s[idx + 1].isalpha():
            cleaned_chars.append(ch)
        elif ch == "." and 0 < idx < n - 1 and s[idx - 1].isdigit() and s[idx + 1].isdigit():
            cleaned_chars.append(ch)
        else:
            cleaned_chars.append(" ")
    s = "".join(cleaned_chars)
    return " ".join(s.split())


# ---------------------------------------------------------------------------
# Cross-format cardinal number extraction & canonicalization (for NER)
# ---------------------------------------------------------------------------

_EN_UNITS = {
    "zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_EN_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_EN_SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000, "billion": 1_000_000_000}

_FR_UNITS = {
    "zéro": 0, "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4,
    "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11,
    "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
}
_FR_TENS = {
    "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
}
_FR_SCALES = {"cent": 100, "cents": 100, "mille": 1000, "million": 1_000_000, "millions": 1_000_000, "milliard": 1_000_000_000}

_SW_UNITS = {
    "sifuri": 0, "sifuli": 0, "moja": 1, "mbili": 2, "tatu": 3, "nne": 4, "tano": 5,
    "sita": 6, "saba": 7, "nane": 8, "tisa": 9, "kumi": 10,
}
_SW_TENS = {
    "ishirini": 20, "thelathini": 30, "arobaini": 40, "hamsini": 50,
    "sitini": 60, "sabini": 70, "themanini": 80, "tisini": 90,
}
_SW_SCALES = {"mia": 100, "elfu": 1000, "milioni": 1_000_000, "bilioni": 1_000_000_000}

# Hausa compound-cardinal lexicons (Rule 4 bugfix: handles `da` and `sha` additive joiners)
_HA_UNITS = {
    "sifili": 0, "daya": 1, "ɗaya": 1, "biyu": 2, "uku": 3, "hudu": 4, "huɗu": 4,
    "biyar": 5, "shida": 6, "bakwai": 7, "takwas": 8, "tara": 9, "goma": 10,
}
_HA_TENS = {
    "ashirin": 20, "talatin": 30, "arba'in": 40, "arbain": 40, "hamsin": 50,
    "sittin": 60, "saba'in": 70, "sabain": 70, "tamanin": 80, "casa'in": 90, "casain": 90,
}
_HA_SCALES = {"dari": 100, "ɗari": 100, "dubu": 1000, "miliyan": 1_000_000, "biliyan": 1_000_000_000}

# Single-word lookup lexicons for remaining African languages (after normalize_text)
_LANG_NUM_LEX: dict[str, dict[str, int]] = {
    "ha": {**_HA_UNITS, **_HA_TENS, **_HA_SCALES},
    "ig": {
        "efu": 0, "otu": 1, "abụọ": 2, "abuo": 2, "atọ": 3, "ato": 3, "anọ": 4, "ano": 4,
        "ise": 5, "isii": 6, "asaa": 7, "asatọ": 8, "asato": 8, "itoolu": 9, "itolu": 9,
        "iri": 10, "narị": 100, "nari": 100, "puku": 1000, "nde": 1_000_000,
    },
    "rw": {
        "zeru": 0, "zero": 0, "rimwe": 1, "imwe": 1, "umwe": 1, "kabiri": 2, "ebyiri": 2, "babiri": 2,
        "gatatu": 3, "eshatu": 3, "batatu": 3, "kane": 4, "enye": 4, "bane": 4,
        "gatanu": 5, "eshanu": 5, "batanu": 5, "gatandatu": 6, "esheshatu": 6,
        "karindwi": 7, "irindwi": 7, "umunani": 8, "icyenda": 9, "icumi": 10,
        "makumyabiri": 20, "mirongo": 10, "ijana": 100, "magana": 100,
        "igihumbi": 1000, "ibihumbi": 1000, "miliyoni": 1_000_000,
    },
    "yo": {
        # Rule 4 homograph fix: removed ambiguous 'odo' ('river') and 'ogun' ('war') after tone-stripping
        "ọkan": 1, "okan": 1, "enikan": 1, "meji": 2, "eji": 2, "mẹta": 3, "meta": 3,
        "mẹrin": 4, "merin": 4, "marun": 5, "mẹfa": 6, "mefa": 6, "meje": 7,
        "mẹjọ": 8, "mejo": 8, "mẹsan": 9, "mesan": 9, "mẹwa": 10, "mewa": 10,
        "ọgbọn": 30, "ogbon": 30, "ogoji": 40, "aadọta": 50, "adota": 50,
        "ọgọta": 60, "ogota": 60, "ọgọrun": 100, "ogorun": 100, "ẹgbẹrun": 1000, "egberun": 1000,
        "miliọnu": 1_000_000, "milionu": 1_000_000,
    },
    "zu": {
        # Rule 4 homograph fix: removed standalone 'ne' (Zulu conjunction 'with/and'); kept 'kune' = 4
        "iqanda": 0, "kunye": 1, "nye": 1, "kubili": 2, "bili": 2, "kuthathu": 3, "thathu": 3,
        "kune": 4, "kuhlanu": 5, "hlanu": 5, "isithupha": 6, "isikhombisa": 7,
        "isishiyagalombili": 8, "isishiyagalolunye": 9, "ishumi": 10, "amashumi": 10,
        "ikhulu": 100, "amakhulu": 100, "inkulungwane": 1000, "izinkulungwane": 1000, "isigidi": 1_000_000,
    },
    "am": {
        "ዜሮ": 0, "አንድ": 1, "ሁለት": 2, "ሶስት": 3, "አራት": 4, "አምስት": 5,
        "ስድስት": 6, "ሰባት": 7, "ስምንት": 8, "ዘጠኝ": 9, "አስር": 10,
        "ሃያ": 20, "ሀያ": 20, "ሰላሳ": 30, "አርባ": 40, "ሀምሳ": 50, "ስልሳ": 60,
        "ሰባ": 70, "ሰማንያ": 80, "ዘጠና": 90, "መቶ": 100, "ሺህ": 1000, "ሺ": 1000,
        "ሚሊዮን": 1_000_000, "ቢሊዮን": 1_000_000_000,
    },
    "ar": {
        "صفر": 0, "واحد": 1, "واحده": 1, "اتنين": 2, "اثنين": 2, "اثنان": 2,
        "تلاته": 3, "ثلاثه": 3, "تلت": 3, "اربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5,
        "سته": 6, "ست": 6, "سبعه": 7, "سبع": 7, "تمانيه": 8, "ثمانيه": 8, "تمن": 8,
        "تسعه": 9, "تسع": 9, "عشره": 10, "عشر": 10, "حداشر": 11, "اتناشر": 12,
        "عشرين": 20, "تلاتين": 30, "ثلاثين": 30, "اربعين": 40, "خمسين": 50,
        "ستين": 60, "سبعين": 70, "تمانين": 80, "ثمانين": 80, "تسعين": 90,
        "ميه": 100, "مايه": 100, "ميتين": 200, "الف": 1000, "الفين": 2000, "الاف": 1000,
        "مليون": 1_000_000, "مليار": 1_000_000_000,
    },
}

_NUMERIC_STR_RE = re.compile(r"^\d+(?:\.\d+)?$")


def _parse_swahili_compound(tokens: list[str], start: int) -> tuple[str | None, int]:
    """Parse Swahili cardinal phrases like 'elfu moja na mia tano' -> '1500', 'kumi na mbili' -> '12'."""
    i = start
    n = len(tokens)
    total = 0
    matched = False
    has_scale = False
    while i < n:
        tok = tokens[i]
        if tok == "na" and matched and i + 1 < n and (tokens[i + 1] in _SW_UNITS or tokens[i + 1] in _SW_TENS or tokens[i + 1] in _SW_SCALES):
            i += 1
            continue
        if tok in _SW_SCALES:
            scale = _SW_SCALES[tok]
            has_scale = True
            matched = True
            i += 1
            # Swahili puts multiplier AFTER scale: 'elfu mbili' = 2000, 'mia tano' = 500
            mult = 1
            if i < n and tokens[i] in _SW_TENS:
                mult = _SW_TENS[tokens[i]]
                i += 1
                if i + 1 < n and tokens[i] == "na" and tokens[i + 1] in _SW_UNITS:
                    mult += _SW_UNITS[tokens[i + 1]]
                    i += 2
            elif i < n and tokens[i] in _SW_UNITS:
                mult = _SW_UNITS[tokens[i]]
                i += 1
                if mult == 10 and i + 1 < n and tokens[i] == "na" and tokens[i + 1] in _SW_UNITS:
                    mult += _SW_UNITS[tokens[i + 1]]
                    i += 2
            total += scale * mult
            continue
        if tok in _SW_TENS:
            total += _SW_TENS[tok]
            matched = True
            i += 1
            continue
        if tok in _SW_UNITS:
            v = _SW_UNITS[tok]
            if not matched:
                total = v
                matched = True
                i += 1
                # If single digit not followed by 'na' + digit, stop unless compound like 'kumi na tano'
                if v < 10 and not has_scale:
                    break
            else:
                # only merge after 'na' or tens/kumi
                if total >= 10:
                    total += v
                    i += 1
                else:
                    break
            continue
        break
    if not matched:
        return None, start
    return str(total), i


def _parse_english_compound(tokens: list[str], start: int) -> tuple[str | None, int]:
    """Parse English cardinal phrases like 'one thousand five hundred' -> '1500'."""
    i = start
    n = len(tokens)
    total = 0
    current = 0
    matched = False
    while i < n:
        tok = tokens[i]
        if tok == "and" and matched and i + 1 < n and (tokens[i + 1] in _EN_UNITS or tokens[i + 1] in _EN_TENS):
            i += 1
            continue
        if tok in _EN_UNITS:
            v = _EN_UNITS[tok]
            if matched and current < 10 and current > 0:
                # digit-by-digit sequence like 'four zero two one' -> keep separate tokens
                break
            current += v
            matched = True
            i += 1
            if v == 0:
                break
        elif tok in _EN_TENS:
            if matched and current > 0 and current < 100 and (current % 100 != 0):
                break
            current += _EN_TENS[tok]
            matched = True
            i += 1
        elif tok in _EN_SCALES:
            scale = _EN_SCALES[tok]
            matched = True
            if scale == 100:
                current = (current if current > 0 else 1) * 100
            else:
                total += (current if current > 0 else 1) * scale
                current = 0
            i += 1
        else:
            break
    if not matched:
        return None, start
    return str(total + current), i


def _parse_french_compound(tokens: list[str], start: int) -> tuple[str | None, int]:
    """Parse French cardinal phrases like 'mille cinq cents' -> '1500'."""
    i = start
    n = len(tokens)
    total = 0
    current = 0
    matched = False
    while i < n:
        tok = tokens[i]
        if tok == "et" and matched and i + 1 < n and tokens[i + 1] in ("un", "une", "onze"):
            i += 1
            continue
        if tok == "quatre" and i + 1 < n and tokens[i + 1] in ("vingt", "vingts"):
            current += 80
            matched = True
            i += 2
            continue
        if tok in _FR_UNITS:
            v = _FR_UNITS[tok]
            if matched and current < 10 and current > 0:
                break
            current += v
            matched = True
            i += 1
            if v == 0:
                break
        elif tok in _FR_TENS:
            current += _FR_TENS[tok]
            matched = True
            i += 1
        elif tok in _FR_SCALES:
            scale = _FR_SCALES[tok]
            matched = True
            if scale == 100:
                current = (current if current > 0 else 1) * 100
            else:
                total += (current if current > 0 else 1) * scale
                current = 0
            i += 1
        else:
            break
    if not matched:
        return None, start
    return str(total + current), i


def _parse_hausa_compound(tokens: list[str], start: int) -> tuple[str | None, int]:
    """Parse Hausa compound cardinals with `da`/`sha` joiners (Rule 4 bugfix).

    Examples:
      - 'dubu biyu da shida' -> '2006'
      - 'dubu ɗaya da ɗari tara da casa'in' -> '1990'
      - 'hamsin da uku' -> '53'
      - 'goma sha biyar' -> '15'
      - 'ɗari biyu da ashirin da biyar' -> '225'
      - 'dubu ashirin da biyar' -> '25000'
    """
    i = start
    n = len(tokens)
    total = 0
    matched = False
    has_scale = False
    while i < n:
        tok = tokens[i]
        if tok == "da" and matched and i + 1 < n and (
            tokens[i + 1] in _HA_UNITS or tokens[i + 1] in _HA_TENS or tokens[i + 1] in _HA_SCALES
        ):
            i += 1
            continue
        if tok == "sha" and matched and total % 100 == 10 and i + 1 < n and tokens[i + 1] in _HA_UNITS and _HA_UNITS[tokens[i + 1]] < 10:
            total += _HA_UNITS[tokens[i + 1]]
            i += 2
            continue
        if tok in _HA_SCALES:
            scale = _HA_SCALES[tok]
            has_scale = True
            matched = True
            i += 1
            # Hausa puts multiplier AFTER scale: 'dubu biyu' = 2000, 'ɗari tara' = 900, 'dubu ashirin da biyar' = 25000
            mult = 1
            if i < n and tokens[i] in _HA_TENS:
                mult = _HA_TENS[tokens[i]]
                i += 1
                if i + 1 < n and tokens[i] == "da" and tokens[i + 1] in _HA_UNITS and _HA_UNITS[tokens[i + 1]] < 10:
                    mult += _HA_UNITS[tokens[i + 1]]
                    i += 2
            elif i < n and tokens[i] in _HA_UNITS:
                mult = _HA_UNITS[tokens[i]]
                i += 1
                if mult == 10 and i + 1 < n and tokens[i] == "sha" and tokens[i + 1] in _HA_UNITS and _HA_UNITS[tokens[i + 1]] < 10:
                    mult += _HA_UNITS[tokens[i + 1]]
                    i += 2
            elif i < n and tokens[i] in _HA_SCALES and _HA_SCALES[tokens[i]] < scale:
                # e.g. 'dubu ɗari biyu' = 200,000
                sub_s = _HA_SCALES[tokens[i]]
                i += 1
                sub_m = 1
                if i < n and tokens[i] in _HA_UNITS:
                    sub_m = _HA_UNITS[tokens[i]]
                    i += 1
                mult = sub_s * sub_m
            total += scale * mult
            continue
        if tok in _HA_TENS:
            if matched and (total % 100 != 0):
                break
            total += _HA_TENS[tok]
            matched = True
            i += 1
            continue
        if tok in _HA_UNITS:
            v = _HA_UNITS[tok]
            if not matched:
                total = v
                matched = True
                i += 1
                if v < 10 and not has_scale:
                    break
            else:
                if total >= 10 and (total % 10 == 0 or (v == 10 and total % 100 == 0)):
                    total += v
                    i += 1
                else:
                    break
            continue
        break
    if not matched:
        return None, start
    return str(total), i


def extract_number_tokens(text: str, lang: str) -> list[str]:
    """Extract canonical numeric tokens from normalized text for cross-format NER scoring.

    Both ASCII digits (e.g. '1500', '4021') and language-specific number words
    (e.g. Swahili 'elfu moja na mia tano' -> '1500') map to canonical numeric strings.
    Digit-by-digit runs like 'nne sifuri mbili moja' produce ['4', '0', '2', '1'],
    while a single 4-digit token '4021' produces ['4021']; to compare spoken digit-by-digit
    against compact digits fairly, `canonicalize_number_sequence` also normalizes
    adjacent single-digit runs when matching.
    """
    norm = normalize_text(text, lang)
    tokens = norm.split()
    lg = (lang or "en").lower().split("-")[0].split("_")[0]
    out: list[str] = []
    i = 0
    n = len(tokens)
    lex = _LANG_NUM_LEX.get(lg, {})
    while i < n:
        tok = tokens[i]
        if _NUMERIC_STR_RE.match(tok):
            out.append(tok)
            i += 1
            continue
        if lg == "sw":
            val, nxt = _parse_swahili_compound(tokens, i)
            if val is not None:
                out.append(val)
                i = nxt
                continue
        elif lg == "en":
            val, nxt = _parse_english_compound(tokens, i)
            if val is not None:
                out.append(val)
                i = nxt
                continue
        elif lg == "fr":
            val, nxt = _parse_french_compound(tokens, i)
            if val is not None:
                out.append(val)
                i = nxt
                continue
        elif lg == "ha":
            val, nxt = _parse_hausa_compound(tokens, i)
            if val is not None:
                out.append(val)
                i = nxt
                continue
        elif tok in lex:
            # Multiplicative/additive simple combiner for remaining languages
            v = lex[tok]
            if v in (100, 1000, 1_000_000, 1_000_000_000):
                # Check if previous token was a small multiplier or next token is a multiplier
                if out and out[-1].isdigit() and 1 <= int(out[-1]) < v and lg in ("am", "ar"):
                    out[-1] = str(int(out[-1]) * v)
                elif i + 1 < n and tokens[i + 1] in lex and 1 <= lex[tokens[i + 1]] < 100 and lg in ("ha", "ig", "rw", "yo", "zu"):
                    out.append(str(v * lex[tokens[i + 1]]))
                    i += 2
                    continue
                else:
                    out.append(str(v))
            else:
                out.append(str(v))
            i += 1
            continue
        i += 1
    return out


def has_numbers(text: str, lang: str) -> bool:
    """Return True if an utterance carries at least one canonical numeric token."""
    return len(extract_number_tokens(text, lang)) > 0


def _merge_adjacent_single_digits(num_tokens: list[str]) -> list[str]:
    """Merge consecutive single-digit tokens (e.g. ['4','0','2','1'] -> ['4021']) when >=2 in a row.

    Prevents unfair mismatch when a transcript writes 'four zero two one' and an ASR writes '4021'.
    """
    out: list[str] = []
    buf: list[str] = []
    for tok in num_tokens:
        if len(tok) == 1 and tok.isdigit():
            buf.append(tok)
        else:
            if len(buf) >= 2:
                out.append("".join(buf))
            else:
                out.extend(buf)
            buf = []
            out.append(tok)
    if len(buf) >= 2:
        out.append("".join(buf))
    else:
        out.extend(buf)
    return out


# ---------------------------------------------------------------------------
# Edit distance & corpus WER / CER / NER
# ---------------------------------------------------------------------------

def levenshtein_counts(ref: Sequence[str], hyp: Sequence[str]) -> tuple[int, int, int, int]:
    """Return (substitutions, deletions, insertions, ref_len) using standard DP edit distance."""
    n = len(ref)
    m = len(hyp)
    if n == 0:
        return (0, 0, m, 0)
    if m == 0:
        return (0, n, 0, n)

    # Track total cost and (S, D, I) tie-breaking deterministically: sub < del < ins
    prev_cost = list(range(m + 1))
    prev_sdi = [(0, 0, j) for j in range(m + 1)]

    for i in range(1, n + 1):
        curr_cost = [i] + [0] * m
        curr_sdi = [(0, i, 0)] + [(0, 0, 0)] * m
        r_i = ref[i - 1]
        for j in range(1, m + 1):
            if r_i == hyp[j - 1]:
                curr_cost[j] = prev_cost[j - 1]
                curr_sdi[j] = prev_sdi[j - 1]
            else:
                sub_c = prev_cost[j - 1] + 1
                del_c = prev_cost[j] + 1
                ins_c = curr_cost[j - 1] + 1
                best = min(sub_c, del_c, ins_c)
                curr_cost[j] = best
                if best == sub_c:
                    s, d, ins = prev_sdi[j - 1]
                    curr_sdi[j] = (s + 1, d, ins)
                elif best == del_c:
                    s, d, ins = prev_sdi[j]
                    curr_sdi[j] = (s, d + 1, ins)
                else:
                    s, d, ins = curr_sdi[j - 1]
                    curr_sdi[j] = (s, d, ins + 1)
        prev_cost = curr_cost
        prev_sdi = curr_sdi

    s, d, ins = prev_sdi[m]
    return (s, d, ins, n)


@dataclass(frozen=True)
class UtteranceScore:
    utt_id: str
    speaker_id: str
    has_num: bool
    word_edits: int
    word_ref: int
    char_edits: int
    char_ref: int
    num_edits: int
    num_ref: int


def score_utterance(
    ref_text: str,
    hyp_text: str,
    lang: str,
    *,
    utt_id: str = "",
    speaker_id: str = "",
) -> UtteranceScore:
    r_norm = normalize_text(ref_text, lang)
    h_norm = normalize_text(hyp_text, lang)
    r_words = r_norm.split()
    h_words = h_norm.split()
    ws, wd, wi, wn = levenshtein_counts(r_words, h_words)

    r_chars = list(r_norm)
    h_chars = list(h_norm)
    cs, cd, ci, cn = levenshtein_counts(r_chars, h_chars)

    r_nums = _merge_adjacent_single_digits(extract_number_tokens(ref_text, lang))
    h_nums = _merge_adjacent_single_digits(extract_number_tokens(hyp_text, lang))
    ns, nd, ni, nn = levenshtein_counts(r_nums, h_nums)

    return UtteranceScore(
        utt_id=utt_id,
        speaker_id=speaker_id or utt_id,
        has_num=nn > 0,
        word_edits=ws + wd + wi,
        word_ref=wn,
        char_edits=cs + cd + ci,
        char_ref=cn,
        num_edits=ns + nd + ni,
        num_ref=nn,
    )


def corpus_rate(scores: Sequence[UtteranceScore], kind: str) -> float:
    """Compute pooled corpus WER, CER, NER, or number-utterance WER (returned as ratio in [0, inf))."""
    if kind == "wer":
        ed = sum(s.word_edits for s in scores)
        rf = sum(s.word_ref for s in scores)
    elif kind == "cer":
        ed = sum(s.char_edits for s in scores)
        rf = sum(s.char_ref for s in scores)
    elif kind == "ner":
        ed = sum(s.num_edits for s in scores if s.has_num)
        rf = sum(s.num_ref for s in scores if s.has_num)
    elif kind == "wer_numbers":
        ed = sum(s.word_edits for s in scores if s.has_num)
        rf = sum(s.word_ref for s in scores if s.has_num)
    else:
        raise ValueError(f"Unknown metric kind: {kind}")
    return (ed / rf) if rf > 0 else 0.0


def paired_cluster_bootstrap_diff(
    scores_a: Sequence[UtteranceScore],
    scores_b: Sequence[UtteranceScore],
    *,
    kind: str = "wer",
    n_boot: int = 2000,
    seed: int = 20261127,
    alpha: float = 0.10,
) -> dict[str, float]:
    """Paired cluster bootstrap for (rate(A) - rate(B)).

    - `scores_a` and `scores_b` must align 1:1 on `utt_id` (same sentences).
    - Resamples speaker clusters (`speaker_id`) with replacement so repeated utterances
      from the same speaker do not artificially shrink variance.
    - Returns point estimate and percentile CI at `(1 - alpha)` (e.g. `alpha=0.10` -> 90% CI
      for TOST equivalence at alpha_TOST = 0.05; `alpha=0.05` -> 95% CI for separability).
    """
    if len(scores_a) != len(scores_b):
        raise ValueError(f"Paired lengths differ: {len(scores_a)} vs {len(scores_b)}")
    if not scores_a:
        return {"point": 0.0, "lo": 0.0, "hi": 0.0, "se": 0.0, "n_utts": 0, "n_clusters": 0}

    # Filter to number-bearing utterances if kind is ner or wer_numbers
    if kind in ("ner", "wer_numbers"):
        pairs = [(a, b) for a, b in zip(scores_a, scores_b) if a.has_num]
    else:
        pairs = list(zip(scores_a, scores_b))

    if not pairs:
        return {"point": 0.0, "lo": 0.0, "hi": 0.0, "se": 0.0, "n_utts": 0, "n_clusters": 0}

    # Group paired numerator/denominator contributions by speaker cluster
    clusters: dict[str, list[tuple[int, int, int, int]]] = collections.defaultdict(list)
    for a, b in pairs:
        if a.utt_id and b.utt_id and a.utt_id != b.utt_id:
            raise ValueError(f"Misaligned utt_id: {a.utt_id} vs {b.utt_id}")
        if kind in ("wer", "wer_numbers"):
            t = (a.word_edits, a.word_ref, b.word_edits, b.word_ref)
        elif kind == "cer":
            t = (a.char_edits, a.char_ref, b.char_edits, b.char_ref)
        elif kind == "ner":
            t = (a.num_edits, a.num_ref, b.num_edits, b.num_ref)
        else:
            raise ValueError(f"Unknown kind: {kind}")
        clusters[a.speaker_id].append(t)

    # Pre-aggregate per cluster
    cl_stats: list[tuple[int, int, int, int]] = []
    for items in clusters.values():
        cl_stats.append((
            sum(x[0] for x in items),
            sum(x[1] for x in items),
            sum(x[2] for x in items),
            sum(x[3] for x in items),
        ))

    tot_ae = sum(c[0] for c in cl_stats)
    tot_ar = sum(c[1] for c in cl_stats)
    tot_be = sum(c[2] for c in cl_stats)
    tot_br = sum(c[3] for c in cl_stats)
    point = (tot_ae / tot_ar if tot_ar else 0.0) - (tot_be / tot_br if tot_br else 0.0)

    k = len(cl_stats)
    rng = random.Random(seed)
    diffs: list[float] = []
    for _ in range(n_boot):
        ae = ar = be = br = 0
        for _ in range(k):
            c = cl_stats[rng.randrange(k)]
            ae += c[0]
            ar += c[1]
            be += c[2]
            br += c[3]
        ra = (ae / ar) if ar else 0.0
        rb = (be / br) if br else 0.0
        diffs.append(ra - rb)

    diffs.sort()
    lo_idx = max(0, int(math.floor((alpha / 2.0) * n_boot)))
    hi_idx = min(n_boot - 1, int(math.ceil((1.0 - alpha / 2.0) * n_boot)) - 1)
    mean_b = sum(diffs) / n_boot
    se = math.sqrt(sum((x - mean_b) ** 2 for x in diffs) / max(1, n_boot - 1))
    return {
        "point": round(point, 6),
        "lo": round(diffs[lo_idx], 6),
        "hi": round(diffs[hi_idx], 6),
        "se": round(se, 6),
        "n_utts": len(pairs),
        "n_clusters": k,
    }


# ---------------------------------------------------------------------------
# Pre-committed V2 Certification Pass Rule Evaluator (Clauses 1, 2, 3)
# ---------------------------------------------------------------------------

DEFAULT_V2_PASS_THRESHOLDS: dict[str, Any] = {
    "min_judge_utts": 80,
    "target_judge_utts": 100,
    "min_judge_number_utts": 30,
    "target_judge_number_utts": 40,
    "min_speech_makers": 2,
    "min_recognizers_per_voice_maker": 2,
    # Clause 1: TOST equivalence bands (90% CI wholly inside [-band, +band], alpha=0.05)
    # Plus point-estimate ceiling |delta_hat| <= point_max
    "overall_wer_tost_band": 0.08,         # +/- 8.0 pp WER (90% CI inside [-0.08, +0.08])
    "overall_wer_point_max": 0.05,         # |point diff| <= 5.0 pp WER
    "overall_cer_tost_band": 0.05,         # +/- 5.0 pp CER (for am, rw, zu)
    "overall_cer_point_max": 0.035,        # |point diff| <= 3.5 pp CER
    "numbers_ner_tost_band": 0.12,         # +/- 12.0 pp NER (90% CI inside [-0.12, +0.12])
    "numbers_ner_point_max": 0.08,         # |point diff| <= 8.0 pp NER
    "numbers_wer_tost_band": 0.10,         # +/- 10.0 pp WER on number-bearing utterances
    "numbers_wer_point_max": 0.06,         # |point diff| <= 6.0 pp WER on number-bearing utterances
    # Clause 2: 95% paired CI separability on real speech -> zero inversions on synthetic twins
    "rank_sep_alpha": 0.05,
    "max_separable_inversions": 0,
    # Bootstrap configuration
    "bootstrap_samples": 2000,
    "bootstrap_seed": 20261127,
}


def _evaluate_subset_clauses_1_and_2(
    lang: str,
    real_by_rec: dict[str, list[UtteranceScore]],
    syn_by_rec_and_maker: dict[str, dict[str, list[UtteranceScore]]],
    rec_makers: dict[str, str],
    allowed_voice_makers: Sequence[str],
    thresholds: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate Clauses 1 and 2 using ONLY `allowed_voice_makers` and strict V6 own-maker exclusion."""
    lg = lang.lower().split("-")[0]
    require_cer = lg in CER_LANGUAGES
    n_boot = int(thresholds["bootstrap_samples"])
    seed = int(thresholds["bootstrap_seed"])

    # Build per-recognizer pooled synthetic scores strictly excluding own-maker voices (V6)
    eligible_recs: list[str] = []
    rec_clause1: dict[str, Any] = {}

    # Also build concatenated pooled utterance-paired lists across all eligible (rec, voice_maker) pairs
    pooled_syn: list[UtteranceScore] = []
    pooled_real: list[UtteranceScore] = []

    for rec_id, real_scores in sorted(real_by_rec.items()):
        rmaker = rec_makers[rec_id]
        vm_dict = syn_by_rec_and_maker.get(rec_id, {})
        used_vms = [vm for vm in allowed_voice_makers if vm in vm_dict and vm != rmaker]
        if not used_vms:
            continue
        eligible_recs.append(rec_id)

        # Average synthetic error across non-own-maker voices by stacking paired (syn, real) per voice maker
        # with cluster IDs anchored to real speaker_id so repeated voice copies of the same speaker stay clustered!
        rec_syn_stack: list[UtteranceScore] = []
        rec_real_stack: list[UtteranceScore] = []
        for vm in used_vms:
            syn_list = vm_dict[vm]
            if len(syn_list) != len(real_scores):
                raise ValueError(f"Length mismatch for {rec_id}/{vm}: {len(syn_list)} vs {len(real_scores)}")
            for s_utt, r_utt in zip(syn_list, real_scores):
                # Enforce matched utt_id & carry real speaker cluster id
                uid = f"{vm}::{r_utt.utt_id}"
                rec_syn_stack.append(UtteranceScore(
                    utt_id=uid, speaker_id=r_utt.speaker_id, has_num=r_utt.has_num,
                    word_edits=s_utt.word_edits, word_ref=s_utt.word_ref,
                    char_edits=s_utt.char_edits, char_ref=s_utt.char_ref,
                    num_edits=s_utt.num_edits, num_ref=s_utt.num_ref,
                ))
                rec_real_stack.append(UtteranceScore(
                    utt_id=uid, speaker_id=r_utt.speaker_id, has_num=r_utt.has_num,
                    word_edits=r_utt.word_edits, word_ref=r_utt.word_ref,
                    char_edits=r_utt.char_edits, char_ref=r_utt.char_ref,
                    num_edits=r_utt.num_edits, num_ref=r_utt.num_ref,
                ))

        pooled_syn.extend(rec_syn_stack)
        pooled_real.extend(rec_real_stack)

        wer_diff = paired_cluster_bootstrap_diff(rec_syn_stack, rec_real_stack, kind="wer", n_boot=n_boot, seed=seed, alpha=0.10)
        ner_diff = paired_cluster_bootstrap_diff(rec_syn_stack, rec_real_stack, kind="ner", n_boot=n_boot, seed=seed + 1, alpha=0.10)
        nwer_diff = paired_cluster_bootstrap_diff(rec_syn_stack, rec_real_stack, kind="wer_numbers", n_boot=n_boot, seed=seed + 2, alpha=0.10)
        entry: dict[str, Any] = {
            "recognizer_maker": rmaker,
            "voice_makers_scored_on": used_vms,
            "real_wer": round(corpus_rate(real_scores, "wer"), 6),
            "syn_wer": round(corpus_rate(rec_syn_stack, "wer"), 6),
            "wer_diff_90ci": wer_diff,
            "real_ner": round(corpus_rate(real_scores, "ner"), 6),
            "syn_ner": round(corpus_rate(rec_syn_stack, "ner"), 6),
            "ner_diff_90ci": ner_diff,
            "wer_numbers_diff_90ci": nwer_diff,
        }
        if require_cer:
            entry["real_cer"] = round(corpus_rate(real_scores, "cer"), 6)
            entry["syn_cer"] = round(corpus_rate(rec_syn_stack, "cer"), 6)
            entry["cer_diff_90ci"] = paired_cluster_bootstrap_diff(
                rec_syn_stack, rec_real_stack, kind="cer", n_boot=n_boot, seed=seed + 3, alpha=0.10
            )
        rec_clause1[rec_id] = entry

    min_recs = int(thresholds["min_recognizers_per_voice_maker"])
    n_judge_utts = len(next(iter(real_by_rec.values()))) if real_by_rec else 0
    n_judge_num = sum(1 for s in next(iter(real_by_rec.values())) if s.has_num) if real_by_rec else 0

    sample_gate_pass = (
        len(eligible_recs) >= min_recs
        and n_judge_utts >= int(thresholds["min_judge_utts"])
        and n_judge_num >= int(thresholds["min_judge_number_utts"])
    )

    # Pooled cross-recognizer TOST checks (cluster-bootstrapped by real speaker_id!)
    def _tost_ok(diff_rec: dict[str, float], band: float, pmax: float) -> bool:
        return (
            abs(diff_rec["point"]) <= pmax
            and diff_rec["lo"] >= -band
            and diff_rec["hi"] <= band
        )

    pooled_wer = paired_cluster_bootstrap_diff(pooled_syn, pooled_real, kind="wer", n_boot=n_boot, seed=seed + 10, alpha=0.10)
    pooled_ner = paired_cluster_bootstrap_diff(pooled_syn, pooled_real, kind="ner", n_boot=n_boot, seed=seed + 11, alpha=0.10)
    pooled_nwer = paired_cluster_bootstrap_diff(pooled_syn, pooled_real, kind="wer_numbers", n_boot=n_boot, seed=seed + 12, alpha=0.10)
    pooled_cer = (
        paired_cluster_bootstrap_diff(pooled_syn, pooled_real, kind="cer", n_boot=n_boot, seed=seed + 13, alpha=0.10)
        if require_cer
        else None
    )

    wer_ok = _tost_ok(pooled_wer, thresholds["overall_wer_tost_band"], thresholds["overall_wer_point_max"])
    ner_ok = _tost_ok(pooled_ner, thresholds["numbers_ner_tost_band"], thresholds["numbers_ner_point_max"])
    nwer_ok = _tost_ok(pooled_nwer, thresholds["numbers_wer_tost_band"], thresholds["numbers_wer_point_max"])
    cer_ok = True if not require_cer else _tost_ok(pooled_cer, thresholds["overall_cer_tost_band"], thresholds["overall_cer_point_max"])

    clause1_pass = bool(sample_gate_pass and wer_ok and ner_ok and nwer_ok and cer_ok)

    # Clause 2: Pairwise recognizer order preservation (head-to-head strictly on voices from makers != maker(ra), maker(rb))
    sep_alpha = float(thresholds["rank_sep_alpha"])
    pair_checks: list[dict[str, Any]] = []
    separable_pairs = 0
    inversions = 0
    rec_ids = sorted(real_by_rec.keys())
    for i in range(len(rec_ids)):
        for j in range(i + 1, len(rec_ids)):
            ra, rb = rec_ids[i], rec_ids[j]
            ma, mb = rec_makers[ra], rec_makers[rb]
            # Shared allowed voice makers excluding BOTH recognizer makers (strict V6 fairness)
            shared_vms = [
                vm for vm in allowed_voice_makers
                if vm != ma and vm != mb
                and vm in syn_by_rec_and_maker.get(ra, {})
                and vm in syn_by_rec_and_maker.get(rb, {})
            ]
            if not shared_vms:
                continue
            real_diff = paired_cluster_bootstrap_diff(
                real_by_rec[ra], real_by_rec[rb], kind="wer", n_boot=n_boot, seed=seed + 100 + i * 31 + j, alpha=sep_alpha
            )
            is_sep = (real_diff["lo"] > 0.0) or (real_diff["hi"] < 0.0)
            syn_a_stack: list[UtteranceScore] = []
            syn_b_stack: list[UtteranceScore] = []
            for vm in shared_vms:
                for sa, sb, r_ref in zip(syn_by_rec_and_maker[ra][vm], syn_by_rec_and_maker[rb][vm], real_by_rec[ra]):
                    uid = f"{vm}::{r_ref.utt_id}"
                    syn_a_stack.append(UtteranceScore(
                        uid, r_ref.speaker_id, r_ref.has_num, sa.word_edits, sa.word_ref, sa.char_edits, sa.char_ref, sa.num_edits, sa.num_ref
                    ))
                    syn_b_stack.append(UtteranceScore(
                        uid, r_ref.speaker_id, r_ref.has_num, sb.word_edits, sb.word_ref, sb.char_edits, sb.char_ref, sb.num_edits, sb.num_ref
                    ))
            syn_diff = paired_cluster_bootstrap_diff(
                syn_a_stack, syn_b_stack, kind="wer", n_boot=n_boot, seed=seed + 200 + i * 31 + j, alpha=sep_alpha
            )
            inverted = False
            if is_sep:
                separable_pairs += 1
                # Sign reversal check: real_diff > 0 means ra worse than rb; syn_diff < 0 means reversed
                if (real_diff["point"] > 0.0 and syn_diff["point"] < 0.0) or (real_diff["point"] < 0.0 and syn_diff["point"] > 0.0):
                    inverted = True
                    inversions += 1
            pair_checks.append({
                "pair": [ra, rb],
                "shared_voice_makers": shared_vms,
                "real_wer_diff_95ci": real_diff,
                "syn_wer_diff_95ci": syn_diff,
                "separable_on_real": is_sep,
                "inverted_on_syn": inverted,
            })

    clause2_pass = bool(sample_gate_pass and inversions <= int(thresholds["max_separable_inversions"]))

    return {
        "allowed_voice_makers": list(allowed_voice_makers),
        "eligible_recognizers": eligible_recs,
        "n_judge_utts": n_judge_utts,
        "n_judge_number_utts": n_judge_num,
        "sample_gate_pass": sample_gate_pass,
        "clause1_pass": clause1_pass,
        "clause1_checks": {
            "wer_ok": wer_ok,
            "cer_ok": cer_ok,
            "ner_ok": ner_ok,
            "wer_numbers_ok": nwer_ok,
            "pooled_wer_90ci": pooled_wer,
            "pooled_cer_90ci": pooled_cer,
            "pooled_ner_90ci": pooled_ner,
            "pooled_wer_numbers_90ci": pooled_nwer,
            "by_recognizer": rec_clause1,
        },
        "clause2_pass": clause2_pass,
        "clause2_checks": {
            "pairs_evaluated": len(pair_checks),
            "separable_pairs_on_real": separable_pairs,
            "inversions_on_syn": inversions,
            "details": pair_checks,
        },
    }


def evaluate_v2_certification(
    lang: str,
    real_by_rec: dict[str, list[UtteranceScore]],
    syn_by_rec_and_maker: dict[str, dict[str, list[UtteranceScore]]],
    rec_makers: dict[str, str],
    voice_makers: Sequence[str],
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate all three V2 certification clauses (overall + every leave-one-maker-out subset)."""
    th = dict(DEFAULT_V2_PASS_THRESHOLDS)
    if thresholds:
        th.update(thresholds)

    # Validate strict V6 own-maker exclusion invariant before scoring
    makers = sorted(set(voice_makers))
    if len(makers) < int(th["min_speech_makers"]):
        return {
            "lang": lang,
            "certified": False,
            "reason": f"fewer than {th['min_speech_makers']} independent speech makers ({makers})",
            "voice_makers": makers,
        }

    full_eval = _evaluate_subset_clauses_1_and_2(
        lang, real_by_rec, syn_by_rec_and_maker, rec_makers, makers, th
    )

    lomo_results: dict[str, Any] = {}
    lomo_all_pass = True
    for left_out in makers:
        kept = [m for m in makers if m != left_out]
        sub = _evaluate_subset_clauses_1_and_2(
            lang, real_by_rec, syn_by_rec_and_maker, rec_makers, kept, th
        )
        lomo_results[f"without_{left_out}"] = sub
        if not (sub["clause1_pass"] and sub["clause2_pass"]):
            lomo_all_pass = False

    certified = bool(full_eval["clause1_pass"] and full_eval["clause2_pass"] and lomo_all_pass)
    return {
        "lang": lang,
        "certified": certified,
        "voice_makers": makers,
        "thresholds": th,
        "full": full_eval,
        "clause3_lomo_pass": lomo_all_pass,
        "clause3_lomo": lomo_results,
    }


# ---------------------------------------------------------------------------
# Analytical TOST power calculator (standard normal approximation)
# ---------------------------------------------------------------------------

def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def tost_power_approx(
    n: int,
    sigma_paired: float,
    margin_delta: float,
    true_diff: float = 0.0,
    alpha_one_sided: float = 0.05,
) -> float:
    """Probability that a two-sided TOST (alpha=0.05 -> 90% CI wholly in [-delta, +delta]) passes.

    Under paired difference mean ~ N(true_diff, se^2), se = sigma_paired / sqrt(n):
    TOST passes iff [mean - z*se >= -delta] AND [mean + z*se <= +delta],
    i.e. mean in [-(delta - z*se), +(delta - z*se)].
    Notice that if z*se >= delta (n too small!), pass probability is identically 0.0!
    """
    if n <= 0 or sigma_paired <= 0 or margin_delta <= 0:
        return 0.0
    # z_{0.95} = 1.6448536 for alpha_one_sided = 0.05
    z = 1.6448536269514722 if abs(alpha_one_sided - 0.05) < 1e-9 else 1.959963984540054
    se = sigma_paired / math.sqrt(n)
    half_accept = margin_delta - z * se
    if half_accept <= 0.0:
        return 0.0
    hi = (half_accept - true_diff) / se
    lo = (-half_accept - true_diff) / se
    return max(0.0, min(1.0, _norm_cdf(hi) - _norm_cdf(lo)))
