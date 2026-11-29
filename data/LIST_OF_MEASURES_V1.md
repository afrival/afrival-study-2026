# AfriVal 1.0 — Frozen List of Measures (Text and Voice, Decisions V27–V30)

**Frozen:** 2026-11-27T16:51:53Z  
**Authority:** `docs/decisions.md` (V14, V25–V30), `CALIBRATION_PLAN.md` §0, `VOICE_PLAN.md`, `DECISIONS_REVISITED.md`.

## 1. Launch Lead

**The price of AI that works, on four channels (Chat, SMS, USSD, Voice), read over configurations.**
- A **configuration** is `(model, reasoning_effort, protocol, route)`.
- Every roster model runs at its lowest reasoning setting (`effort_headline`). A model that does not clear 90% right-every-time (`pass^3`) on open `Work` there and has a higher default (`effort_default`) runs open `Work` again at its default (subject to the 10-case `>=60%` screen).
- A model's best configuration is the one with the higher right-every-time rate, and the cheaper one on a tie.
- For each channel, AfriVal leads with the cheapest configuration clearing `>=90%` right-every-time on `Work` (per 1,000 cases, SMS carrier cost included on SMS), with the best open-weight configuration beside it, and the whole roster shown as rate against cost, with time.

## 2. The Four Measures

| Measure | Role | Scope & Structure | Primary Metric |
|---|---|---|---|
| **`Work`** | **Lead (4 channels: Chat, SMS, USSD, Voice)** | Multi-turn frontline service execution across 6 shared sector desks, 30 grounded packs, 96 distinct workflows (`54 open` + `180 private` typed; `8 open` + `20 private` spoken in V2-certified languages `ha, sw`). Deterministic slot-driven customer state machine; native `tools=[...]` wherever supported (`json_fallback` only where unsupported). | Right-every-time (`pass^3` on open, `pass^3` on private) under matched deployment sampling (`T=1.0` or provider default), alongside `pass^1`, cost per 1,000 cases, and latency. |
| **`Hear`** | **Voice recognition companion (V29)** | Transcription accuracy of standalone cloud recognizers, local open-weight recognizers, and audio-capable roster models on real native African speech recordings across all 10 AfriVal languages (`956` speaker-disjoint judging clips, `418` number-bearing clips). | Corpus WER, CER (`am`, `rw`, `zu`), and Numbers NER / Numbers WER, with speaker-cluster bootstrap 95% CIs, cost per audio minute, and latency. |
| **`Localize`** | **Language writing quality** | Operational service notices grounded in AfriVal packs localized into African target languages under realistic script-aware SMS segment limits (`45 open` + `90 private` across Anchored-Jury-certified `am`, `yo`, `rw`). | Code checks (segment fit, in-language ID, exact token preservation) + strictly reference-free own-maker-excluded 7-maker Anchored Jury score (`0–100`), reported ONLY in languages certified strictly out-of-sample against SSA-MTE (`rho >= 0.589`, all LOMO panels passing). |
| **`Answer`** | **Single-turn floor** | Frozen single-turn 800-scenario bank (`200 open` + `600 private`) with `C1` corrections (in-language check, settled undecideds, native-written intent-vs-intent). | Task pass rate inside channel limits and customer language. |

## 3. Redraw & Retirement Rules (V27, V30, `DECISIONS_REVISITED.md`)

- **No silent edits:** Every case, spoken script, audio hash, DSP setting, recognizer, and roster entry is SHA-256 frozen in `FREEZE_MANIFEST_V1.json`.
- **No real speaker cloned (V29):** Spoken turns use stock voices from `>=2` independent makers per certified language (`bytedance-seed/seed-tts-3-0`, `elevenlabs/eleven-v4-turbo`, `google/gemini-3.8-flash-tts`), certified per language against real native recordings via pre-committed two-sided TOST equivalence + zero separable-pair inversions + LOMO stability.
- **V6 Own-Maker Exclusion Extended:** No model is graded by a model from its own maker, and no recognizer or audio-capable model is scored on synthetic voices from its own maker.
- **Retirement rule:** Each measure is revised or retired when the top five configurations form a single inseparable tie group near the ceiling on the private set.
- **Redraw rule for `Work` / spoken:** If a frozen case or spoken turn is later found to have a factual handbook/key/rendering defect, the defect is logged publicly in `CHANGELOG.md`, corrected through the recorded path, and affected slices re-scored; cases are never altered because a solver failed.
