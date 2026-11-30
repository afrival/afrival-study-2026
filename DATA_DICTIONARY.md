# Data Dictionary & Repository Guide

This guide maps every directory and file in the AfriVal 2026 Open Replication Kit, distinguishes **runnable clean-room tools** from **archived execution pipelines**, and marks the **9 SHA-256-frozen files** preserved verbatim from the 27 November 2026 pre-run freeze.

---

## 1. Runnable Entry Points (Root)

All three CLIs require **Python 3.11+ (standard library only — zero pip dependencies)**:

| Script | Purpose | Requires API Key? |
|---|---|---|
| `verify.py` | End-to-end offline audit: 9/9 freeze SHA-256 hashes, `croissant.json`, 8,376 open-split episode re-grades, 14,849 non-own-maker jury checks, facts consistency, and working paper rebuild parity | No |
| `eval_open.py` | Evaluate any OpenAI-compatible, OpenRouter, or local vLLM/Ollama endpoint on `open_tasks/work_open_54.json` using the frozen multi-turn protocol & grader (`--mock` replays all 54 reference trajectories offline) | Only for live endpoints (`--mock` is offline) |
| `inspect_open.py` | Browse the 28-model table, open tasks, side-by-side model transcripts, and audited fluency-failure error spans | No |

---

## 2. Canonical Results & Freeze Provenance (`data/`)

> **Why frozen files retain original pre-run paths and notes:** Files marked **[FROZEN]** below are preserved byte-for-byte against their pre-run SHA-256 digests in `data/FREEZE_MANIFEST_V1.json` (27 November 2026). Editing internal paths or shorthand labels inside them would break cryptographic verification.

| File | Frozen? | Contents |
|---|---|---|
| `facts_part2.json` | — | Single canonical statistics bundle powering every table, chart, essay number, and working paper figure (`master_28_models`, `headline_counts`, `correlations`, `reader_calibration`, `hear_10_languages`, `v33_sensitivity`, `spend_summary_usd`). |
| `afrival_v1_results.json` | — | Full structured study output across typed text, outbound notices, noisy phone calls, four-channel leaders, and pre-registered scorecard checks. |
| `study1_final_analysis.json` | — | Complete companion open-model adaptation study analysis (`Inkling-2-Mini` and `Gemma 4 E4B` across SFT, GEPA, and on-policy RLVR/CISPO, paired workflow-clustered bootstrap 95% CIs, and safety checks). |
| `grounding_provenance.json` | — | Rule-by-rule provenance ledger across all 30 simulated service packs (`460` rules labeled `as_published`, `shifted`, or `constructed`, plus 3 documented pack errata and `canary_id`). |
| `frozen_roster_v1.json` | **FROZEN** | 28-model roster frozen prior to execution (model IDs, providers, weight classes, reasoning settings, and exclusion log). |
| `LIST_OF_MEASURES_V1.md` | **FROZEN** | Pre-registered measure specification archived verbatim as hashed before execution. |
| `FREEZE_MANIFEST_V1.json` & `.sha256` | **FROZEN** | Primary pre-run cryptographic freeze manifest (`81432566...`) locking task splits, code, roster, and voice channel specs. |
| `FREEZE_MANIFEST_V1_1.json` & `.sha256` | **FROZEN** | Addendum freeze manifest (`3f228ce8...`) updating spoken-call audio hashes after TTS pipeline patching while verifying all text hashes unchanged. |
| `c8_typed_check5_audit.json` | — | Verbatim audit of all 48 top-3 misses on the 180 private typed tasks (identifies 3 handbook/enum ambiguities across 5 cases and reports the zero-cost sensitivity check). |
| `c8_spoken_check5_audit.json` | — | Verbatim audit of all 39 top-3 misses on the 35 private spoken tasks (`0` instrument or rendering defects). |

---

## 3. Open Tasks, Transcripts & Grades (`open_tasks/`)

> **Contamination Canary:** `AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04` — Do not train on these tasks or transcripts.

| File | Rows / Items | Description |
|---|---:|---|
| `work_open_54.json` **[FROZEN]** | 54 tasks | Open multi-turn frontline tasks across 6 sectors, 10 countries, 10 languages, and 3 text channels (`chat`, `sms`, `ussd`), with tool responses, required lookups/actions/disclosures, and verified `ref_trajectory`. |
| `localize_open_45.json` **[FROZEN]** | 45 notices | Open outbound service notices in Amharic (`am`), Yoruba (`yo`), and Kinyarwanda (`rw`) under script-aware SMS segment limits. |
| `open_work_typed_episodes.jsonl` + `_summary.json` | 4,552 eps | All 28 models × 54 open tasks × 3 runs at lowest reasoning settings (`4,536` completed). |
| `open_work_default_episodes.jsonl` + `_summary.json` | 2,808 eps | 17 qualified models run at provider default reasoning settings (`2,784` completed). |
| `open_work_spoken_episodes.jsonl` + `_summary.json` | 1,063 eps | 8 open noisy Hausa/Swahili phone-call tasks × 44 model/route configs × 3 runs (`1,056` completed). |
| `open_localize_candidates.jsonl` | 944 rows | Open-split outbound notice outputs across evaluated models. |
| `open_localize_jury.jsonl` + `_summary.json` | 6,756 votes | Own-maker-excluded 7-maker calibrated reader-panel ratings on open outbound notices. |

---

## 4. Certified-Language Fluency Audit (`fluency_audit/`)

- `work_fluency_jury.jsonl` (`7,977` votes): Own-maker-excluded 7-maker reader-panel scores (`0–100`) and error-span rationales across 961 passing results in Amharic, Yoruba, and Kinyarwanda (private task prompts withheld; scores and error spans published for full auditability).
- `work_fluency_summary.json`: Per-model and per-adaptation-config fluency collapse summaries (raw, calibrated, and common-5 reader panel).
- `sanity_18_jury.jsonl` (`116` votes) & `sanity_18_report.json`: 18-item validation sanity check (fluent controls vs planted defects).
- `run_work_fluency_audit.py`: Archived audit runner script for methodological provenance (originally executed against private transcripts; see `fluency_audit/README.md`).

---

## 5. Speech Recognition (`hear_voice/`)

Zero third-party audio is redistributed. All metrics cover **956 speaker-disjoint real native clips** (`418` number-bearing) from **Digital Umuganda**, **WAXAL (Google Research)**, **FLEURS**, **OpenSLR**, and **Omnilingual ASR**.

- `v2_results.json` **[FROZEN]**: Full per-language, per-system WER, CER (`am`, `rw`, `zu`), Numbers NER, bootstrap 95% CIs, cost, and latency.
- `v2_cert_spec.json` & `v2_channel_freeze.json` **[FROZEN]**: Pre-committed synthetic-caller certification criteria and frozen telephony DSP channel parameters.
- `voice_metrics.py` **[FROZEN]**: Stdlib-only WER/CER/Numbers-NER and cluster-bootstrap engine.
- `v2_dsp.py`, `v2_local_asr.py`, `v2_runner.py`: Archived telephony DSP and ASR execution scripts (require external audio datasets and optional `numpy`/`scipy`/`soundfile`/`torch`/`mlx_whisper`).

---

## 6. Open-Model Adaptation Study (`adaptation_study/`)

- `s1_gepa_work_winner.json`: Evolved GEPA system-prompt prefix and dev evaluation scores.
- `system_b_option_c_report.json`: Complete `Gemma 4 E4B` (4B Apache 2.0) training and validation log.
- `option_c_splits_manifest.json` & `manifest_a.sha256`: Isolated 10-service training split manifest (with `farming` held out zero-shot) and pre-registration SHA-256 checkpoint hashes.
- `*.py` (8 scripts): Archived training and evaluation scripts preserved verbatim for full recipe transparency (RLVR/CISPO on Tinker for `Inkling-2-Mini`; RFT + RLVR on rented 80 GB GPU for `Gemma 4 E4B`; see `adaptation_study/README.md`).

---

## 7. Protocol, Scoring & Publication Builders (`code/` & `paper/`)

- **Runnable offline:** `code/runtime.py`, `code/work_protocol.py` **[FROZEN]**, `code/channels.py`, `code/langid.py` + `code/data/langid_profiles_v1.json`, `code/desks.py`, `code/stats.py`, `code/build_working_paper.py`, `code/build_part2_essay.py`, and `code/src/*` (including `paper_figs.py` and self-hosted SIL OFL `fonts/`).
- **Archived provenance:** `code/scoring.py` and `code/build_facts_part2.py` (originally aggregated private split transcripts into `data/facts_part2.json`).
- `paper/`: Working paper v1.1, 20 pages (`afrival-working-paper-2026.pdf`, `.html`, `.md`, plus offline `fonts/`).
- `assets/field-plate-28-models.png`: Archival 2× Retina 28-Model Field Plate visual summary.
