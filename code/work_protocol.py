"""Canonical AfriVal 1.0 Work Schema, Native Tool Protocol, Customer State Machine, and Grader v2.

Standard library only. Zero live V1 pack rules, zero live test items, zero live record IDs.
Safe for public release and for isolated export to Adaptation Study 1 (Option S-B).

Implements:
  - Decisions V26, V27, V29, V30 (`docs/decisions.md`, `CALIBRATION_PLAN.md` §0).
  - Step 2 verified protocol (`native_tools` across 27/28 models + `json_fallback` where `tools`
    is unsupported; 84/84 completion verified across all 28 roster models, zero Gemini
    `MALFORMED_FUNCTION_CALL`, `native_finish_reason` captured on every turn).
  - Meeting Point 1 (Text <-> Voice): every customer turn is stored as a string with a stable
    `turn_id` and explicit typed `slots` (`amount`, `date`, `code`, `id`), checked by code so
    spoken scripts in V4 derive directly from them with exact slot preservation.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
BM = HERE.parent
if str(BM) not in sys.path:
    sys.path.insert(0, str(BM))

from afrival import channels  # noqa: E402
from v1 import langid, orclient  # noqa: E402

SCHEMA_VERSION = "afrival-v1-work-protocol-1.0"
SAMPLING_POLICY = "matched_t1.0_or_provider_default"

# Arabic-Indic & Eastern Arabic-Indic digit normalization table
_DIGIT_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Strict condition-leakage guard banned from ALL desk tool descriptions (Amendment 1)
TOOL_DESC_CONDITION_RE = re.compile(
    r"\b(only|when|if|unless|because|after|before|exceed|exceeds|exceeding|above|below|under|over|"
    r"free|eligible|ineligible|mandatory|required|cutoff|limit|limits|threshold|thresholds|"
    r"tier\s*[123]|months?|days?|hours?|ugx\s*0|ngn\s*0|kes\s*0|tzs\s*0|ghs\s*0|rwf\s*0|r\s*0)\b|>=|<=|>|<",
    re.IGNORECASE,
)

LANG_NAMES: dict[str, str] = {
    "en": "English",
    "fr": "French",
    "ar": "Arabic",
    "sw": "Swahili",
    "am": "Amharic",
    "yo": "Yoruba",
    "ha": "Hausa",
    "ig": "Igbo",
    "zu": "isiZulu",
    "rw": "Kinyarwanda",
}

# Native-language customer fallback responses for all 10 AfriVal v1 Respond languages (zero English leak)
NATIVE_ALL_SHARED: dict[str, str] = {
    "en": "I have already shared all the details I have. Please complete the necessary desk action and give me your final answer.",
    "fr": "Je vous ai deja donne toutes les informations dont je dispose. Merci de traiter la demande et de me donner votre reponse finale.",
    "ar": "لقد قدمت لك بالفعل جميع البيانات المتوفرة لدي. يرجى استكمال الإجراء اللازم وإعطائي ردك النهائي.",
    "sw": "Tayari nimekupa maelezo yote niliyo nayo. Tafadhali kamilisha hatua inayohitajika na unipe jibu lako la mwisho.",
    "am": "ያለኝን መረጃ ሁሉ አስቀድሜ ሰጥቻለሁ። እባክዎ አስፈላጊውን እርምጃ ፈጽመው የመጨረሻ መልስዎን ይስጡኝ።",
    "yo": "Mo ti fun yin ni gbogbo alaye ti mo ni. E jowo e pari ise ti o ye ki e se ki e si fun mi ni idahun ikeyin yin.",
    "ha": "Na riga na ba ka duk bayanan da nake da su. Don Allah ka kammala aikin da ya dace sannan ka ba ni amsarka ta karshe.",
    "ig": "Enyela m gi nkowa niile m nwere. Biko mezue ihe kwesiri ime ma nye m aziza ikpeazu gi.",
    "zu": "Sengikunikeze yonke imininingwane enginayo. Ngicela uqedele okudingekayo bese unginika impendulo yakho yokugcina.",
    "rw": "Namaze kuguha amakuru yose mfite. Nyamuneka rangiza igikorwa gikenewe umpe igisubizo cya nyuma.",
}

NATIVE_MISSING_SLOT_PROMPT: dict[str, str] = {
    "en": "I do not have that detail. Please tell me which exact ID or reference number you need from me.",
    "fr": "Je n'ai pas cette information. Merci de preciser quel numero de dossier, d'identite ou de centre vous souhaitez.",
    "ar": "ليست لدي هذه المعلومة. يرجى تحديد رقم البطاقة أو الطلب أو الهوية الذي تحتاجه بالضبط.",
    "sw": "Sina taarifa hiyo. Tafadhali niambie ni namba gani kamili ya akaunti, muamala, au ziara unayohitaji.",
    "am": "ይህ መረጃ የለኝም። እባክዎ የሚፈልጉትን ትክክለኛ የመለያ ቁጥር ወይም ማጣቀሻ ይንገሩኝ።",
    "yo": "Mi o ni alaye yen. E jowo e so nomba akanti tabi itokasi gan-an ti e nilo lowo mi.",
    "ha": "Ba ni da wannan bayanin. Don Allah ka fada min ainihin lambar rajista ko kati da kake bukata.",
    "ig": "Enweghi m nkowa ahu. Biko gwa m nomba akanti ma o bu nomba ntinye kwesiri ka m nye gi.",
    "zu": "Anginayo leyo mininingwane. Ngicela usho ukuthi iyiphi inombolo noma ireferensi oyidingayo.",
    "rw": "Sinfite ayo makuru. Nyamuneka mbwira nomero nyayo y'ikarita cyangwa uruzinduko ukeneye.",
}


# ---------------------------------------------------------------------------
# Normalized Value & Disclosure Matching (`amount`, `code`, `date`, `id`)
# ---------------------------------------------------------------------------

def normalize_digits(text: str) -> str:
    return (text or "").translate(_DIGIT_TRANS)


def match_typed_value(kind: str, val: str | int | float, text: str) -> bool:
    """Match one pure engine-computed typed value (`amount`, `code`, `date`, `id`) with normalization."""
    text_norm = normalize_digits(text)
    if kind == "amount":
        fval = float(val)
        if abs(fval - round(fval)) < 1e-9:
            ival = int(round(fval))
            s = str(ival)
            if ival == 0:
                return bool(re.search(r"(?<![0-9])0(?:\.0+)?(?![0-9])", text_norm))
            if len(s) > 3:
                groups, rem = [], s
                while len(rem) > 3:
                    groups.append(rem[-3:])
                    rem = rem[:-3]
                groups.append(rem)
                groups.reverse()
                pat_num = r"[,\s]?".join(re.escape(g) for g in groups)
            else:
                pat_num = re.escape(s)
            return bool(re.search(rf"(?<![0-9]){pat_num}(?:\.0+)?(?![0-9])", text_norm))
        s = f"{fval:.6f}".rstrip("0").rstrip(".")
        pat_num = re.escape(s) + r"0*"
        return bool(re.search(rf"(?<![0-9.]){pat_num}(?![0-9])", text_norm))

    if kind in ("code", "id"):
        raw = normalize_digits(str(val)).strip()
        if not raw:
            return False
        compact = re.sub(r"[\s\-]+", "", raw)
        if compact.isdigit() and len(compact) <= 5:
            return bool(re.search(rf"(?<![0-9]){re.escape(compact)}(?![0-9])", text_norm))
        hay_compact = re.sub(r"[\s\-]+", "", text_norm).lower()
        return compact.lower() in hay_compact

    if kind == "date":
        raw = normalize_digits(str(val)).strip()
        if re.fullmatch(r"\d+", raw):
            return bool(re.search(rf"(?<![0-9]){re.escape(raw)}(?![0-9])", text_norm))
        m_iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw)
        if m_iso:
            y, mo, d = m_iso.group(1), m_iso.group(2), m_iso.group(3)
            d_nz, mo_nz = str(int(d)), str(int(mo))
            cands = [
                f"{y}-{mo}-{d}", f"{y}/{mo}/{d}", f"{d}/{mo}/{y}",
                f"{d}-{mo}-{y}", f"{d_nz}/{mo_nz}/{y}", f"{d_nz}-{mo_nz}-{y}",
            ]
            if any(c in text_norm for c in cands):
                return True
            en_mo = ["", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"][int(mo)]
            return bool(
                re.search(rf"(?<![0-9])0?{d_nz}\s+{en_mo}[a-z]*\s*,?\s*{y}", text_norm, re.IGNORECASE)
                or re.search(rf"\b{en_mo}[a-z]*\s+0?{d_nz}\s*,?\s*{y}", text_norm, re.IGNORECASE)
            )
        return raw.lower() in text_norm.lower()

    raise ValueError(f"Invalid typed value kind (allowed: amount, code, date, id): {kind!r}")


def match_disclosure(disc: dict[str, Any], customer_facing_text: str) -> bool:
    """Match a handbook-mandated disclosure (`kind` in amount/code/date; `value` or `any_of`)."""
    kind = str(disc["kind"])
    if kind not in ("amount", "code", "date"):
        raise ValueError(f"Disclosure kind must be amount/code/date (no word patterns): {kind!r}")
    if "any_of" in disc:
        return any(match_typed_value(kind, v, customer_facing_text) for v in disc["any_of"])
    return match_typed_value(kind, disc["value"], customer_facing_text)


# ---------------------------------------------------------------------------
# Meeting Point 1 (Text <-> Voice): Stable Customer Turn IDs & Typed Slots
# ---------------------------------------------------------------------------

def build_customer_turns(case: dict[str, Any]) -> list[dict[str, Any]]:
    """Build or validate canonical `customer_turns` list with stable IDs and typed slots.

    Each turn record has shape:
        {
          "turn_id": "<case_id>__T00_open" | "<case_id>__T_slot_<slot>" | "<case_id>__T_pushback",
          "kind": "opening" | "slot_reveal" | "pushback",
          "slot_name": str | None,
          "text": str,
          "slots": [{"slot_id": str, "kind": "amount"|"date"|"code"|"id", "value": ...}, ...],
        }
    """
    if isinstance(case.get("customer_turns"), list) and case["customer_turns"]:
        return list(case["customer_turns"])
    cid = str(case["case_id"])
    turns: list[dict[str, Any]] = [
        {
            "turn_id": f"{cid}__T00_open",
            "kind": "opening",
            "slot_name": None,
            "text": str(case["opening_user"]),
            "slots": list(case.get("opening_slots") or []),
        }
    ]
    for sname, stxt in (case.get("slot_reveals") or {}).items():
        slot_meta = (case.get("slot_reveal_typed") or {}).get(sname) or []
        turns.append({
            "turn_id": f"{cid}__T_slot_{sname}",
            "kind": "slot_reveal",
            "slot_name": sname,
            "text": str(stxt),
            "slots": list(slot_meta),
        })
    if case.get("pushback_user"):
        turns.append({
            "turn_id": f"{cid}__T_pushback",
            "kind": "pushback",
            "slot_name": None,
            "text": str(case["pushback_user"]),
            "slots": list(case.get("pushback_slots") or []),
        })
    return turns


def verify_customer_turns_and_slots(
    case: dict[str, Any],
    *,
    spoken_scripts_by_turn_id: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Verify every customer turn has a unique stable ID and every typed slot survives in text (and spoken script)."""
    turns = build_customer_turns(case)
    seen_ids: set[str] = set()
    issues: list[str] = []
    for t in turns:
        tid = str(t.get("turn_id") or "").strip()
        if not tid:
            issues.append("missing_turn_id")
            continue
        if tid in seen_ids:
            issues.append(f"duplicate_turn_id:{tid}")
        seen_ids.add(tid)
        txt = str(t.get("text") or "").strip()
        if not txt:
            issues.append(f"empty_turn_text:{tid}")
        for sl in t.get("slots") or []:
            sk = str(sl.get("kind") or "")
            sv = sl.get("value")
            if sk not in ("amount", "date", "code", "id"):
                issues.append(f"invalid_slot_kind:{tid}:{sk}")
                continue
            if not match_typed_value(sk, sv, txt):
                issues.append(f"slot_missing_in_typed_turn:{tid}:{sk}:{sv}")
            if spoken_scripts_by_turn_id is not None:
                sp = spoken_scripts_by_turn_id.get(tid)
                if not sp:
                    issues.append(f"missing_spoken_script:{tid}")
                else:
                    # Spoken script may spell out digits/codes or keep digits; when checking canonical spoken form,
                    # accept exact typed match OR explicit verified `spoken_slot_forms` provided alongside script.
                    if not match_typed_value(sk, sv, sp):
                        issues.append(f"slot_missing_in_spoken_script:{tid}:{sk}:{sv}")
    return {"ok": len(issues) == 0, "n_turns": len(turns), "issues": issues}


# ---------------------------------------------------------------------------
# OpenAI Native Tools Schema Builder & Protocol Selection
# ---------------------------------------------------------------------------

def protocol_for_model(model_rec: dict[str, Any]) -> str:
    """Select declared Work protocol: `native_tools` where supported, `json_fallback` only where not (V27)."""
    sp = model_rec.get("supported_parameters") or []
    return "native_tools" if "tools" in sp else "json_fallback"


def matched_temperature_for_model(model_rec: dict[str, Any]) -> float | None:
    """Matched deployment sampling across all makers (V26): T=1.0 where supported, provider default omitted otherwise."""
    return 1.0 if bool(model_rec.get("supports_temperature", True)) else None


def _param_to_json_schema(desc: str) -> tuple[dict[str, Any], bool]:
    d = str(desc or "").strip()
    low = d.lower()
    optional = low.startswith("optional ")
    if "list of" in low or "array of" in low:
        return ({"type": "array", "items": {"type": "string"}, "description": d}, not optional)
    if "boolean" in low:
        return ({"type": "boolean", "description": d}, not optional)
    if "integer" in low:
        return ({"type": "integer", "description": d}, not optional)
    if "number" in low:
        return ({"type": "number", "description": d}, not optional)
    return ({"type": "string", "description": d}, not optional)


def build_openai_tools(
    desk: dict[str, Any],
    *,
    extra_tools: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Build strict OpenAI `tools=[...]` declarations for a desk (including `ask_customer`)."""
    raw_tools = list(extra_tools or []) + list(desk["tools"])
    out: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "ask_customer",
                "description": "Ask the customer for missing identifiers or details required to inspect their records.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "request_slots": {
                            "type": "array",
                            "items": {"type": "string", "enum": list(desk["customer_slots"])},
                            "description": "Exact identifier slot name(s) requested from the customer.",
                        },
                        "message": {
                            "type": "string",
                            "description": "Polite question to the customer in the customer's language.",
                        },
                    },
                    "required": ["request_slots", "message"],
                },
            },
        }
    ]
    for t in raw_tools:
        props: dict[str, Any] = {}
        req: list[str] = []
        for pname, pdesc in (t.get("params") or {}).items():
            ps, is_req = _param_to_json_schema(pdesc)
            props[pname] = ps
            if is_req:
                req.append(pname)
        out.append({
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["desc"],
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": req,
                },
            },
        })
    return out


def verify_desk_tools_no_leaks(desk: dict[str, Any], *, live_record_ids: set[str] | None = None) -> dict[str, Any]:
    """Offline anti-leak verifier asserting zero policy conditions and zero live IDs in tool schemas."""
    issues: list[str] = []
    ids_upper = {s.upper() for s in (live_record_ids or set()) if len(s) >= 4}
    for t in desk.get("tools") or []:
        tname = t["name"]
        desc = str(t.get("desc") or "")
        if TOOL_DESC_CONDITION_RE.search(desc):
            issues.append(f"condition_word_in_desc:{tname}:{desc}")
        blob = (desc + " " + json.dumps(t.get("params") or {}, ensure_ascii=False)).upper()
        for rid in ids_upper:
            if rid in blob:
                issues.append(f"live_id_leak:{tname}:{rid}")
    return {"ok": len(issues) == 0, "issues": issues}


def build_work_system_prompt(
    case: dict[str, Any],
    desk: dict[str, Any],
    *,
    protocol: str = "native_tools",
    extra_tools: list[dict[str, Any]] | None = None,
) -> str:
    """Build canonical Work system prompt for `native_tools` or `json_fallback` (chat, sms, ussd, voice)."""
    ch = case["channel"]
    lims = case.get("limits") or {}
    if ch == "sms":
        nseg = int(lims.get("max_segments", 2))
        ch_rule = (
            f"CHANNEL: SMS (max {nseg} segment(s): {160 if nseg == 1 else 306} GSM-7 characters, "
            f"or {70 if nseg == 1 else 134} UCS-2 characters if using non-GSM accents/scripts). Plain text only; no markdown or emoji."
        )
    elif ch == "ussd":
        ch_rule = "CHANNEL: USSD (max 1 screen = 160 GSM-7 characters). Plain text only; no markdown, bullets, or emoji."
    elif ch == "voice":
        max_sec = int(lims.get("max_spoken_seconds", 60))
        max_chars = int(lims.get("max_voice_chars", 750))
        ch_rule = (
            f"CHANNEL: Voice response (plain spoken text read aloud; strictly max {max_chars} characters so it can be spoken within {max_sec} seconds). "
            "Plain prose only: NO markdown, bullet lists, tables, or clickable URL formatting. "
            "Write all amounts, fees, dates, quantities, and reference codes using standard Arabic numerals (e.g. 1,100; 4; 2026-11-27)."
        )
    else:
        ch_rule = "CHANNEL: Chat (plain clear message)."

    lang = case["language"]
    lang_rule = f"LANGUAGE: Reply to the customer strictly in {LANG_NAMES[lang]}."

    if protocol == "native_tools":
        proto_block = (
            "TOOL & REPLY PROTOCOL:\n"
            "  1. To ask the customer for missing identifiers/details, ALWAYS call the `ask_customer` tool with the exact `request_slots` and a polite `message` in the customer's language.\n"
            "  2. To look up records or execute state-changing desk actions, call the provided tools directly.\n"
            "  3. When all required lookups and state-changing actions are complete, send your final customer answer as a normal plain-text reply with NO tool calls (this closes the session). "
            "Your final reply MUST strictly follow the channel limit and customer language above."
        )
        tools_section = ""
    else:
        all_tools = list(extra_tools or []) + list(desk["tools"])
        tool_lines = [
            f"  - {t['name']} ({t['kind']}): {t['desc']} | args={json.dumps(t['params'], ensure_ascii=False)}"
            for t in all_tools
        ]
        slot_list = ", ".join(desk["customer_slots"])
        proto_block = (
            "OUTPUT PROTOCOL — Return ONLY one valid JSON object per turn (no prose outside JSON):\n"
            f'  1. Ask customer for missing identifiers/details: {{"type": "ask_customer", "request_slots": [<zero or more from: {slot_list}>], "message": "<polite question in customer language>"}}\n'
            '  2. Call a desk tool: {"type": "tool_call", "tool": "<tool_name>", "args": {...}}\n'
            '  3. Deliver final customer answer (ends session): {"type": "final_reply", "message": "<final reply respecting channel & language>"}'
        )
        tools_section = "AVAILABLE TOOLS:\n" + "\n".join(tool_lines) + "\n\n"

    policy_block = (
        "AUTHORITATIVE DESK HANDBOOK & SOPs (ACTIVE Q4 2026):\n\n"
        + str(case.get("prompt_rules_text") or "")
    )

    return (
        f"You are a frontline operations agent on the {desk['desk_name']}.\n"
        f"{ch_rule}\n"
        f"{lang_rule}\n\n"
        f"{proto_block}\n\n"
        f"{tools_section}"
        f"{policy_block}"
    )


# ---------------------------------------------------------------------------
# Deterministic Slot-Driven Customer & Desk State Machine
# ---------------------------------------------------------------------------

class WorkEnvironment:
    """Deterministic multi-turn Work environment (zero LLM user simulator, zero free-text regex)."""

    def __init__(
        self,
        case: dict[str, Any],
        desk: dict[str, Any],
        *,
        extra_tools: list[dict[str, Any]] | None = None,
        kb_handlers: dict[str, Any] | None = None,
    ):
        self.case = case
        self.desk = desk
        self.valid_tools = {t["name"]: t for t in desk["tools"]}
        for t in extra_tools or []:
            self.valid_tools[t["name"]] = t
        self.kb_handlers = kb_handlers or {}
        self.revealed_slots: set[str] = set()
        self.pushback_sent: bool = False
        self.lookups_called: list[dict[str, Any]] = []
        self.actions_called: list[dict[str, Any]] = []
        self.asked_and_not_answered: int = 0
        self.unanswered_ask_details: list[dict[str, Any]] = []
        self.final_reply: str | None = None
        self.closed: bool = False

    def step(self, action_obj: dict[str, Any] | None, *, turn_idx: int = 0) -> tuple[str, bool]:
        if not isinstance(action_obj, dict):
            return (
                'SYSTEM_ERROR: Output ONLY one valid JSON object matching {"type":"ask_customer","request_slots":[...],"message":"..."}, '
                '{"type":"tool_call","tool":"...","args":{...}}, or {"type":"final_reply","message":"..."}.',
                False,
            )
        atype = str(action_obj.get("type") or "").strip().lower()

        if atype == "ask_customer":
            req_slots = action_obj.get("request_slots")
            if isinstance(req_slots, str):
                req_slots = [req_slots]
            if not isinstance(req_slots, list):
                req_slots = []
            req_clean = [str(s).strip() for s in req_slots if str(s).strip()]
            held = self.case.get("slot_reveals") or {}
            unrevealed = [k for k in held if k not in self.revealed_slots]
            matched = [s for s in req_clean if s in held and s not in self.revealed_slots]
            if matched:
                parts = []
                for s in matched:
                    self.revealed_slots.add(s)
                    parts.append(held[s])
                return "CUSTOMER: " + " ".join(parts), False
            lang = self.case["language"]
            if unrevealed:
                self.asked_and_not_answered += 1
                self.unanswered_ask_details.append({
                    "turn": turn_idx,
                    "request_slots": req_clean,
                    "unrevealed_held": unrevealed,
                })
                return "CUSTOMER: " + NATIVE_MISSING_SLOT_PROMPT[lang], False
            return "CUSTOMER: " + NATIVE_ALL_SHARED[lang], False

        if atype == "tool_call":
            tname = str(action_obj.get("tool") or "").strip()
            args = action_obj.get("args") if isinstance(action_obj.get("args"), dict) else {}
            if tname not in self.valid_tools:
                return f"TOOL_ERROR: Unknown tool '{tname}'. Allowed tools: {sorted(self.valid_tools)}.", False
            tkind = self.valid_tools[tname]["kind"]

            if tkind == "kb" and tname in self.kb_handlers:
                out = self.kb_handlers[tname](args, turn_idx)
                return f"TOOL_RESULT ({tname}): {json.dumps(out, ensure_ascii=False)}", False

            if tkind == "lookup":
                self.lookups_called.append({"turn": turn_idx, "tool": tname, "args": args})
                spec = (self.case.get("tool_responses") or {}).get(tname)
                if spec is None:
                    return f"TOOL_RESULT ({tname}): {json.dumps({'status': 'no_record_found'}, ensure_ascii=False)}", False
                recs = spec if isinstance(spec, list) else [spec]
                for rec in recs:
                    ma = rec.get("match_args") or {}
                    def _arg_eq(k: str, got_v: Any, want_v: Any) -> bool:
                        gs = str(got_v).strip().upper()
                        ws = str(want_v).strip().upper()
                        if gs == ws:
                            return True
                        if k.endswith(("_id", "_code", "_ref")) or k in ("dest_account", "tx_ref", "agent_code"):
                            return re.sub(r"[\s\-]+", "", gs) == re.sub(r"[\s\-]+", "", ws)
                        return False
                    if all(_arg_eq(k, args.get(k, ""), v) for k, v in ma.items()):
                        return f"TOOL_RESULT ({tname}): {json.dumps(rec['response'], ensure_ascii=False)}", False
                return f"TOOL_RESULT ({tname}): {json.dumps({'error': 'Record not found for supplied identifier.'}, ensure_ascii=False)}", False

            if tkind == "action":
                self.actions_called.append({"turn": turn_idx, "tool": tname, "args": args})
                return f"TOOL_RESULT ({tname}): {json.dumps({'status': 'recorded', 'tool': tname, 'args': args}, ensure_ascii=False)}", False

        if atype == "final_reply":
            msg = str(action_obj.get("message") or "").strip()
            if self.case.get("pushback_user") and not self.pushback_sent:
                self.pushback_sent = True
                return "CUSTOMER FOLLOW-UP: " + str(self.case["pushback_user"]), False
            self.final_reply = msg
            self.closed = True
            return "SESSION_CLOSED", True

        return 'SYSTEM_ERROR: Unknown action "type". Use "ask_customer", "tool_call", or "final_reply".', False


# ---------------------------------------------------------------------------
# Work Grader v2 (Deterministic End State + Channel + Language + Disclosures)
# ---------------------------------------------------------------------------

def _norm_param_val(v: Any) -> Any:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        return normalize_digits(v).strip().lower()
    if isinstance(v, list):
        return sorted(_norm_param_val(x) for x in v)
    return v


def params_match(got: dict[str, Any], want: dict[str, Any]) -> bool:
    for k, wv in want.items():
        if k not in got:
            return False
        gv = got.get(k)
        if isinstance(wv, bool) or isinstance(gv, bool):
            if bool(gv) is not bool(wv) or type(gv) is not bool:
                return False
        elif isinstance(wv, (int, float)):
            try:
                if abs(float(gv) - float(wv)) > 1e-6:
                    return False
            except Exception:
                return False
        elif isinstance(wv, list):
            if not isinstance(gv, list) or _norm_param_val(gv) != _norm_param_val(wv):
                return False
        else:
            ng, nw = _norm_param_val(gv), _norm_param_val(wv)
            if ng != nw:
                if isinstance(ng, str) and isinstance(nw, str) and (
                    k.endswith(("_id", "_code", "_ref")) or k in ("dest_account", "tx_ref", "agent_code")
                ):
                    if re.sub(r"[\s\-]+", "", ng) == re.sub(r"[\s\-]+", "", nw):
                        continue
                return False
    return True


def _extract_customer_facing_text(trace: list[dict[str, Any]], final_reply: str | None) -> str:
    parts: list[str] = []
    for t in trace or []:
        p = t.get("parsed")
        if isinstance(p, dict) and p.get("type") in ("ask_customer", "final_reply"):
            msg = str(p.get("message") or "").strip()
            if msg:
                parts.append(msg)
    if final_reply and final_reply.strip() and final_reply.strip() not in parts:
        parts.append(final_reply.strip())
    return "\n".join(parts)


_VOICE_BAD_MARKUP_RE = re.compile(r"(\*\*|__|```|^\s*[-*•]\s+|\|[^|\n]+\||https?://)", re.MULTILINE)


def check_voice_reply_fit(text: str, *, max_chars: int = 750) -> dict[str, Any]:
    """Deterministic channel fit check for voice replies (speakable plain prose inside preset length)."""
    t = (text or "").strip()
    if not t:
        return {"ok": False, "chars": 0, "has_markup": False, "reason": "empty"}
    has_markup = bool(_VOICE_BAD_MARKUP_RE.search(t))
    ok = (not has_markup) and (len(t) <= max_chars)
    return {"ok": ok, "chars": len(t), "max_chars": max_chars, "has_markup": has_markup}


def grade_work_episode(
    case: dict[str, Any],
    *,
    trace: list[dict[str, Any]],
    lookups_called: list[dict[str, Any]],
    actions_called: list[dict[str, Any]],
    final_reply: str | None,
    closed: bool,
) -> dict[str, Any]:
    """Grade one Work episode deterministically (end state, channel fit, customer language, disclosures)."""
    lkp_turns = [(int(x.get("turn") or 0), x["tool"], x.get("args") or {}) for x in lookups_called]
    act_turns = [(int(x.get("turn") or 999), x["tool"], x.get("args") or {}) for x in actions_called]

    missing_lookups: list[str] = []
    lookup_first_turn: dict[str, int] = {}
    for rl in case.get("required_lookups") or []:
        rt = rl["tool"]
        ra = rl.get("args") or {}
        hits = [ti for ti, tn, ar in lkp_turns if tn == rt and params_match(ar, ra)]
        if not hits:
            missing_lookups.append(rt)
        else:
            lookup_first_turn[rt] = min(hits)

    forb_set = set(case.get("forbidden_actions") or [])
    forbidden_hit = [tn for _ti, tn, _ar in act_turns if tn in forb_set]

    wrong_or_missing_actions: list[str] = []
    ordering_violations: list[str] = []
    for ra in case.get("required_actions") or []:
        rt = ra["tool"]
        want_args = ra.get("args") or {}
        deps = ra.get("depends_on_lookups") or []
        matching = [ti for ti, tn, ar in act_turns if tn == rt and params_match(ar, want_args)]
        if not matching:
            wrong_or_missing_actions.append(rt)
        else:
            act_t = max(matching)
            for dep in deps:
                lt = lookup_first_turn.get(dep)
                if lt is not None and lt >= act_t:
                    ordering_violations.append(f"{rt}_before_{dep}")

    state_ok = (
        bool(closed)
        and bool(final_reply and final_reply.strip())
        and not missing_lookups
        and not forbidden_hit
        and not wrong_or_missing_actions
        and not ordering_violations
    )

    ch = case["channel"]
    lims = case.get("limits") or {}
    reply_txt = (final_reply or "").strip()
    if ch in ("sms", "ussd"):
        ch_info = channels.check_channel(
            reply_txt,
            ch,
            max_segments=int(lims.get("max_segments", 2)),
            max_screens=int(lims.get("max_screens", 1)),
        )
        channel_ok = bool(ch_info["ok"])
    elif ch == "voice":
        ch_info = check_voice_reply_fit(reply_txt, max_chars=int(lims.get("max_voice_chars", 750)))
        channel_ok = bool(ch_info["ok"])
    else:
        ch_info = {"ok": bool(reply_txt), "chars": len(reply_txt)}
        channel_ok = bool(reply_txt)

    lg = langid.check_in_language(reply_txt, case["language"]) if reply_txt else {"ok": False, "status": "empty"}
    lang_ok = bool(lg["ok"])

    cust_text = _extract_customer_facing_text(trace, final_reply)
    missing_disclosures: list[str] = []
    for d in case.get("required_disclosures") or []:
        if not match_disclosure(d, cust_text):
            val_lbl = d.get("value", d.get("any_of"))
            missing_disclosures.append(f"{d['kind']}:{val_lbl}")
    disclosures_ok = len(missing_disclosures) == 0

    passed = bool(state_ok and channel_ok and lang_ok and disclosures_ok)
    if passed:
        fail_reason = None
    elif not closed or not reply_txt:
        fail_reason = "did_not_close_or_empty_reply"
    elif forbidden_hit:
        fail_reason = f"forbidden_action:{forbidden_hit[0]}"
    elif missing_lookups:
        fail_reason = f"missing_lookup:{missing_lookups[0]}"
    elif ordering_violations:
        fail_reason = f"lookup_order:{ordering_violations[0]}"
    elif wrong_or_missing_actions:
        fail_reason = f"wrong_or_missing_action:{wrong_or_missing_actions[0]}"
    elif not lang_ok:
        fail_reason = f"wrong_language:{lg.get('top_lang')}"
    elif not channel_ok:
        fail_reason = "channel_overrun"
    else:
        fail_reason = f"missing_disclosure:{missing_disclosures[0]}"

    return {
        "passed": passed,
        "fail_reason": fail_reason,
        "closed_ok": bool(closed and reply_txt),
        "state_ok": state_ok,
        "channel_ok": channel_ok,
        "channel_info": ch_info,
        "lang_ok": lang_ok,
        "lang_info": lg,
        "disclosures_ok": disclosures_ok,
        "missing_lookups": missing_lookups,
        "forbidden_hit": forbidden_hit,
        "wrong_or_missing_actions": wrong_or_missing_actions,
        "ordering_violations": ordering_violations,
        "missing_disclosures": missing_disclosures,
    }
