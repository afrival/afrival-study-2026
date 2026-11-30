"""Channel arithmetic for the long-tail rail: SMS and USSD.

Everything in this module is deterministic and standards-based (3GPP TS 23.038).
It answers three questions about any piece of text a model produces:

  1. Which alphabet does the network have to use to carry it (GSM-7 or UCS-2)?
  2. How many billable SMS segments is that?
  3. Does it fit on one USSD screen?

A single character outside the GSM 7-bit default alphabet forces the whole
message into UCS-2, which cuts a segment from 160 characters to 70.
"""
from __future__ import annotations

from dataclasses import dataclass

# GSM 03.38 / 3GPP TS 23.038 default alphabet (one septet each)
GSM7_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
# Extension table (escape + character = two septets each)
GSM7_EXT = set("^{}\\[~]|€\f")

SMS_GSM7_SINGLE, SMS_GSM7_MULTI = 160, 153
SMS_UCS2_SINGLE, SMS_UCS2_MULTI = 70, 67

# USSD: the standard carries 182 GSM-7 characters (160 octets) or 80 UCS-2 characters in a message.
# Operators differ, and aggregators advise staying within 160. AfriVal tells the model 160 and checks 160 (70 for UCS-2);
# scripts/score.py also reports what changes at the standard's 182 and 80.
USSD_GSM7_SAFE = 160
USSD_GSM7_SPEC = 182
USSD_UCS2_SAFE = 70
USSD_UCS2_SPEC = 80


@dataclass(frozen=True)
class SmsInfo:
    encoding: str          # "GSM-7" or "UCS-2"
    units: int             # septets (GSM-7) or UTF-16 code units (UCS-2)
    segments: int          # billable SMS segments
    offending: tuple       # characters that forced UCS-2 (empty for GSM-7)


def _utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def sms_info(text: str) -> SmsInfo:
    """Encoding, length and billable segment count for an SMS body."""
    offending = tuple(sorted({c for c in text if c not in GSM7_BASIC and c not in GSM7_EXT}))
    if not offending:
        units = sum(2 if c in GSM7_EXT else 1 for c in text)
        if units <= SMS_GSM7_SINGLE:
            segs = 1 if units else 0
        else:
            segs = -(-units // SMS_GSM7_MULTI)
        return SmsInfo("GSM-7", units, segs, ())
    units = _utf16_units(text)
    segs = 1 if units <= SMS_UCS2_SINGLE else -(-units // SMS_UCS2_MULTI)
    return SmsInfo("UCS-2", units, segs, offending)


def ussd_fits(text: str, limit_gsm7: int = USSD_GSM7_SAFE, limit_ucs2: int = USSD_UCS2_SAFE) -> bool:
    """True if the text fits one USSD screen at the conservative operator limit."""
    info = sms_info(text)
    return info.units <= (limit_gsm7 if info.encoding == "GSM-7" else limit_ucs2)


def check_channel(text: str, channel: str, max_segments: int = 1, max_screens: int = 1, ussd_spec: bool = False) -> dict:
    """Deterministic pass/fail for the channel constraint of a long-tail case.

    channel: "sms" or "ussd". For USSD, `max_screens` allows a paginated reply
    separated by a line containing only "--" (each screen is checked on its own).
    """
    info = sms_info(text)
    if channel == "sms":
        ok = 0 < info.segments <= max_segments
        return {"ok": ok, "encoding": info.encoding, "units": info.units,
                "segments": info.segments, "offending": "".join(info.offending)}
    if channel == "ussd":
        screens = [s.strip() for s in text.split("\n--\n")]
        lim = (USSD_GSM7_SPEC, USSD_UCS2_SPEC) if ussd_spec else (USSD_GSM7_SAFE, USSD_UCS2_SAFE)
        ok = 0 < len(screens) <= max_screens and all(s and ussd_fits(s, *lim) for s in screens)
        return {"ok": ok, "encoding": info.encoding, "units": info.units,
                "screens": len(screens), "offending": "".join(info.offending)}
    raise ValueError(f"unknown channel {channel!r}")


def gsm7_safe(text: str) -> str:
    """Best-effort transliteration to the GSM-7 alphabet (drops diacritics it cannot carry).

    Useful as a harness-side mitigation, and to price what it costs NOT to do it.
    It does not make a language without a Latin orthography (Amharic, Arabic) GSM-7 safe.
    """
    import unicodedata
    special = {"ɓ": "b", "ɗ": "d", "ƙ": "k", "ƴ": "y", "Ɓ": "B", "Ɗ": "D", "Ƙ": "K",
               "ɛ": "e", "ɔ": "o", "Ɛ": "E", "Ɔ": "O", "ŋ": "ng", "Ŋ": "Ng",
               "œ": "oe", "ç": "c", "’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"}
    out = []
    for ch in unicodedata.normalize("NFC", text):
        if ch in GSM7_BASIC or ch in GSM7_EXT:
            out.append(ch)
        elif unicodedata.combining(ch):
            continue                      # a free-standing tone mark or under-dot
        elif ch in special:
            out.append(special[ch])
        else:
            base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
            out.append(base if base and all(b in GSM7_BASIC for b in base) else ch)
    return "".join(out)
