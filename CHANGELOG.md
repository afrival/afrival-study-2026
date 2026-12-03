# Changelog & Public Errata

All notable changes to the **AfriVal 2026 Open Replication Kit** (`afrival/afrival-study-2026`) and any post-freeze errata are recorded here publicly. Published pre-run freeze files are never silently edited.

## [1.2.1] — 2026-12-03

*Working Paper `v1.2.1` Web edition, accessibility, vector-figure, and primary-data prose precision release. Zero changes to any reported model score, ranking, or pre-run SHA-256-frozen artifact.*

### Changed
- **Working Paper `v1.2.1` HTML & 20-page A4 PDF (`paper/afrival-working-paper-2026.{pdf,html,md}`, `code/build_working_paper.py`, `code/src/paper.{css,md}`, `code/src/paper_figs.py`, self-hosted `Newsreader` fonts):**
  - **Web reading & accessibility overhaul (WCAG 2.2 AA):** Harmonized screen editorial voice (`Newsreader` display & prose, `Charis SIL` Evidence Voice in Table 2, `IBM Plex Sans`/`Mono` UI and telemetry), single-row institutional top bar and `320px` sticky mobile jump bar, sticky desktop outline rail (`>= 1240px`) with subsections `4.1–4.6` and collapsible Figure/Table index, `#cite` plain citation + one-click BibTeX + version history, and 4-column institutional footer. Converted screen CSS to `rem` (`2.00×` true text zoom with `0px` horizontal overflow from `1440px` to `320px`), added `prefers-reduced-motion` and `@media (forced-colors: active)`, skip link, full table semantics (`aria-labelledby`, `scope="col"`/`colgroup`, explicit `id`/`headers` on multi-row Tables 3 and 5, stacked mobile hairline specimen cards for Tables 2 and 7), `29/29` screen-only reference back-links, fixed `14` figure cross-references (`#fig-5/6/7`), and linked Reference `[1]` DOI. Print layout stays locked at exact 20 balanced A4 pages (both headless Chrome CLI and browser `printBackground: false`), with clean Appendix B and Appendix E page starts and intact Greek `τ` glyphs.
  - **Vector figure fixes (`code/src/paper_figs.py`):** Resolved all 4 label/marker overlaps in Figure 3 (`GPT-6.2 Astra`, `Claude Fable 5.2`, `Claude Opus 5.5`, `Grok 4.7`, `Qwen4 Max`, `GPT-6.1 Terra`); refined Figure 1 (`Cumulative pass`, clarified Gemma 3 4B `0% both` and removed legacy `"matched-effort"` phrasing, softer grayscale-safe USSD hatch); split SVG `aria-labelledby`/`aria-describedby` + `focusable="false"` across all 7 figures.
  - **Primary-data prose & table precision (`code/src/paper.md`, `code/build_working_paper.py`):** Tightened §3.3 leave-one-maker-out correlation range to exact `0.985–0.998`; clarified §4.2 reader-panel notice pass rates (`5 of 7` below `80%`, `3` below `40%`, plus `1` unresolved DeepSeek V4.1 Flash audit vote); distinguished §4.5 full-call audio (`median 52s`, `15.7s` per turn) from per-round direct-audio timing (`3.8s–13.3s` median); added paired Step 5 SFT baseline (`41.3%` overall, `61.6%` held-out) in §5.2; clarified cold-reader terms (`Gate-2` → plain English, `caller phone number (MSISDN)`), Table 1 `"with empty output"`, Table 2 `lang` attributes and `rupfu` note, Table 5 half-up rounding (`24.95 → 25.0`), and Table 6 exact delta (`-24.4`).
  - **Scholarly & machine metadata:** Reconciled Google Scholar `citation_publication_date` (`2026/12/03`) and `citation_online_date` (`2026/11/29`), added ORCID/report/Dublin Core tags, qualified meta description, fixed `Dataset` JSON-LD (`8,172` valid of `8,472` logged fluency-audit rows), updated OG image to `?v=6`, and guarded email strings against edge obfuscation.

---

## [1.2.0] — 2026-12-02

*Roster addition of Amazon Ergo (`amazon/ergo-1.0-20261201`) under Two-Clock Invariance (Decision V38) + Working Paper v1.2. Exact `0.00` retroactive score drift across all 28 prior `v1.0` models; all pre-run `v1.0` freeze artifacts remain byte-for-byte unchanged.*

### Added
- **Amazon Ergo full 7-lane evaluation (`ergo1`):** Evaluated `amazon/ergo-1.0-20261201` via first-party Amazon Bedrock (`amazon-bedrock/global`, fixed always-on reasoning) across all frozen open and private text, outbound notice, spoken phone-call (cloud STT and local `facebook/mms-1b-all`), and exact 3-run `am`/`yo`/`rw` language-audit lanes (`US$15.72` metered spend). Headline results: Text `62.22%` `[53.3–70.6]` (`#3` open-weight, `US$10.68/1k`), Local-Language Notices `74.44%` calibrated (`#1` open-weight, `#10/29` overall; `7/90` empty at 4,096-token cap), Phone Calls `17.14%` cloud STT (`0.0%` local MMS-1B; 1 of 105 local runs hit the 150s wall-clock cap and was kept unretried under Equal Rules, `99.05%` completion), Weakest Link `17.14%`, USSD `17.3s` median/screen, and V34 Fluency Audit `28 → 10` exact 3-run calibrated (`22.2%`).
- **Append-only freeze provenance (`data/roster_additions.json`, `data/comparators_v1_additions.json`, `data/reader_fe_v1.json`, `data/FREEZE_ADDENDUM_V1_2.{json,sha256}`):** Pre-run cryptographic addendum (`SHA-256: 0d57d6ee…`) and frozen `v1.0` reader fixed effects (`b_r`) ensuring exact `0.000000` retroactive invariance across all 28 prior models. `verify.py` now checks all 3 freeze manifests and 12 frozen/addendum artifacts (`15/15` SHA-256 hashes).
- **Amazon maker results sheet (`maker-sheets/13_Amazon.pdf`):** Standardized 1-page A4 results sheet matching the 12 existing maker sheets (`13` makers total).

### Changed
- **Working Paper v1.2 (20 pages, 29 verified references):** Adopted model-count-agnostic subtitle *A Multi-Channel Study of Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation*; updated all 29-model tables, Line 2.0 SVG figures (including Figure 1's unified 5-bracket pass-tier cascade ordered by matched-effort written floor), mechanical counts (`29` models, `13` open-weight, `24` below `50%`, `54` voice configs, `989` audited passing results, `US$1,538` total spend incl. pilot), and Table C1 spend ledger; added 1-sentence provenance note in §3.1 and `FREEZE_ADDENDUM_V1_2` SHA-256 digest in Appendix E.
- **Canonical schema (`data/facts_part2.json`):** Renamed `master_28_models` → `master_models` (`schema_version: "afrival-v38-facts-part2-2.0"`), reconciled row `GPT-6.2 Luna` → `GPT-6 Luna` (matching `openai/gpt-6-luna-20260922` in `frozen_roster_v1.json`, as scheduled in v1.1.3), and deduplicated `reader_errors` to unresolved missing votes.
- **Field Plate & HF Viewer (`assets/field-plate-29-models.png`, `viewer/model_scores.jsonl`):** Upgraded the 29-model Field Plate (Decision D7) from split Closed/Open-weight ordering to a unified 5-bracket pass-tier cascade (`All 3 | Passed 2 | Text only | Lang only | Passed 0 of 3`) sorted strictly within each tier by matched-effort written floor (`min(Text, Local language)`), with inline hollow-circle (`○`) open-weight markers, explicit `±15–19 pp` phone-call CI and reader-calibrated notice labels, Test 1 text API cost scope, and clarified 4 closed Gemini direct-audio attribution; aligned Hugging Face `model_scores` viewer ordering and columns (`pass_tier`, `written_floor_pct`) to match.

### Operational Note (`z-ai/fp8` Outage)
- During Amazon Ergo's 2 December 2026 jury pass, Z.ai's pinned OpenRouter endpoint (`z-ai/fp8`) suffered an active HTTP 405 outage (`uptime_30m: 0%`), causing 10 notice and 61 fluency `glm53` reader calls to fail. After an empirical 10-item parity check on already-scored `z-ai/fp8` notices verifying Alibaba's mirror of the identical `z-ai/glm-5.3-20260816` checkpoint (`10/10` ok, median diff `0.0` pts, MAE `2.4` pts), those 71 calls plus 1 newly surviving R3 audit item (`72` calls total, `US$0.12`) were backfilled via `alibaba` (logged with `provider_override` metadata in the JSONLs), restoring 100% `7/7` reader coverage parity with all 28 prior models.

---

## [1.1.3] — 2026-12-01

*Pre-arXiv bibliographic, PDF font-embedding, and model-maker sheet release. Zero changes to any reported score, working paper statistic, or pre-run SHA-256-frozen artifact.*

### Added
- **Results sheets for model makers (`maker-sheets/`):** One sheet for each of the 12 model makers, in the same form for all 12: how each model was called (version, endpoint and reasoning setting, from the frozen roster) and what it scored (working paper v1.1, Tables 1 and 4). Each maker is sent its sheet with the same note.
- **Replies from model makers (`MAKER_REPLIES.md`):** Replies of up to 150 words, published as written with the date received.
- **Table 1 roster-name note (`code/build_working_paper.py`):** Added a one-line footnote clarifying that row `GPT-6.2 Luna` corresponds to frozen roster model `openai/gpt-6-luna-20260922` (`GPT-6 Luna`), reconciling the working paper with `maker-sheets/09_OpenAI.pdf` ahead of Working Paper v1.2 (18 December 2026).

### Fixed
- **Primary-source bibliography audit (`code/build_working_paper.py`):** Verified all 29 references against live arXiv / ACL Anthology / publisher records, correcting five entries (`[4]` GDPval first author `Patwardhan, T., et al. (2025)`, `[8]` IrokoBench title `"in the Age of Large Language Models"`, `[12]` Kakugo title `"Distillation of Low-Resource Languages into Small Language Models"`, `[13]` AfriqueLLM full title + `ACL 2026`, and `[14]` HelpMum arXiv preprint `arXiv:2609.22110`) and updating six venue/year fields (`[5]` τ-bench `ICLR 2025`, `[9]` INJONGO `ACL 2025`, `[11]` TukaBench author `Akinode, V.`, `[16]` SEATauBench `Findings of EMNLP 2026`, `[21]` Africa's Talking `(2020)`, `[25]` GEPA `ICLR 2026`).
- **Working paper & essay prose errata (`code/src/paper.md`, `code/src/essay.md`):** Corrected the phone-call transcript example clinic ID from `CLN-NG-57` to `CLN-NG-55` (matching `W_P052` in primary Stage 3 logs and live `afrival.ai`); refined the Related Work clause covering Kakugo to `"for low-resource languages and African domains"`; added `njenga@alumni.stanford.edu` to the independent author contact line.
- **PDF italic & Greek font embedding (`code/src/paper.css`, `code/src/fonts/`, `paper/fonts/`):** Bundled self-hosted SIL OFL `IBM Plex Sans` italic and Greek WOFF2 subsets (`ibm-plex-sans-400i.woff2`, `ibm-plex-sans-400-greek.woff2`, `ibm-plex-sans-400i-greek.woff2`), eliminating macOS `.SFNS-RegularItalic` Type 3 fallback so all `τ-bench`, `τ²-Bench`, `τ-bench-LILT`, `τ-Knowledge`, and `τ³-Banking` references extract cleanly from the 20-page PDF.

---

## [1.1.2] — 2026-12-01

*Compatibility & tooling maintenance release. Zero changes to any reported score, working paper statistic, or pre-run SHA-256-frozen artifact.*

### Fixed
- **Python 3.11 compatibility (`code/build_working_paper.py`, `code/src/pub_figs.py`):** Removed three Python 3.12-only (PEP 701) backslashes inside f-string expressions (`build_working_paper.py:115`, `pub_figs.py:76`, `pub_figs.py:378`) that caused `verify.py` (Check 5) and `code/build_part2_essay.py` to fail with `SyntaxError` on Python 3.11. Rebuilt HTML and Markdown outputs remain byte-identical (`0`-byte diff).
- **Windows cross-platform parity (`.gitattributes`, `code/build_*.py`, root CLIs):** Added `.gitattributes` (`eol=lf`) so Git for Windows preserves exact SHA-256 freeze/Croissant digests; enforced `newline="\n"` in paper and essay builders; guarded `stdout`/`stderr` with `reconfigure(errors="replace")` in `verify.py`, `eval_open.py`, and `inspect_open.py` so non-ASCII African-language output never raises `UnicodeEncodeError` on `cp1252` or ASCII consoles.
- **Fast offline verification on macOS (`verify.py`, `code/build_working_paper.py`):** Added `--no-pdf` to `code/build_working_paper.py` and passed it from `verify.py` so offline verification stays pure stdlib (~4–5s) instead of invoking headless Chrome for a discarded PDF; fixed Check 5 failure detail text and excluded `code/out`/`__pycache__` from the temp copy.
- **OpenAI-compatible runner hardening (`eval_open.py`):** Handled HTTP 200 JSON `{"error": ...}` payloads (e.g., OpenRouter transient errors) and empty `choices` as API errors instead of grading empty replies; coerced non-dict tool arguments before `ask_customer`; assigned unique synchronized fallback `tool_call_id`s on parallel tool calls; scoped `--out` resume and summary aggregation to the active `--model`, task filter, and `--runs`.
- **CI matrix (`.github/workflows/verify.yml`):** Expanded CI to test Ubuntu (Python 3.11, 3.12, 3.13) and Windows (Python 3.11), including an offline `code/build_part2_essay.py` smoke test and `inspect_open.py --fluency-failures`.

---

## [1.1.1] — 2026-11-30

### Changed
- **Working Paper v1.1 (20 pages, 29 verified references):** Upgraded `paper/afrival-working-paper-2026.{pdf,html,md}` to Working Paper v1.1 with a dedicated grayscale-safe *The Line 2.0* vector figure engine (`code/src/paper_figs.py`, 7 figures including the 28-Model Field Plate and 2D Cost–Reliability Frontier), self-hosted SIL OFL fonts (`code/src/fonts/`, `paper/fonts/`) removing all third-party font CDN requests, primary references for CISPO, GSPO, and GEPA, expanded Equal-Rules methodology (§3), channel-routing synthesis (§4.6), direct-audio latency and cross-border data-transfer guidance (§4.5, §5.5, §7), role-separated AfriVal 1.0 governance (§8), and full SHA-256 pre-run freeze digests (Appendix E). Zero changes to any pre-run frozen artifact or underlying data.

---

## [1.1.0] — 2026-11-30

### Added
- **One-command offline verification (`verify.py`):** Verifies all 9 pre-run SHA-256 freeze artifacts (`FREEZE_MANIFEST_V1.json` / `FREEZE_MANIFEST_V1_1.json`), all `croissant.json` checksums, deterministic re-grading of all **8,376 / 8,376** completed open-split episodes (typed, default-effort, and spoken), summary re-aggregation and zero own-maker-grading checks across **14,849** published jury votes, and byte-identical offline working paper rebuild (HTML + Markdown).
- **Open-set model evaluator (`eval_open.py`):** Stdlib-only OpenAI-compatible CLI (OpenAI, OpenRouter, vLLM, Ollama) running the unmodified frozen protocol, customer state machine, and deterministic grader on the 54 open multi-turn tasks, including an offline `--mock` mode verifying 54/54 reference trajectories.
- **Transcript & fluency inspector (`inspect_open.py`):** Lightweight CLI to browse the 28-model table, open tasks, side-by-side model trajectories, and audited fluency failures.
- **Clean-room runtime support (`code/runtime.py`, `code/channels.py`, `code/desks.py`, `code/data/langid_profiles_v1.json`):** Makes the frozen protocol (`code/work_protocol.py`) and language-ID checker (`code/langid.py`) directly runnable outside the original build workspace without altering any SHA-256-frozen file.
- **Documentation & GitHub intake:** `DATA_DICTIONARY.md`, folder READMEs (`code/`, `data/`, `open_tasks/`, `fluency_audit/`, `hear_voice/`, `adaptation_study/`), `CONTRIBUTING.md`, `.gitignore`, GitHub Actions CI (`.github/workflows/verify.yml`), structured Issue Forms, and `CHANGELOG.md`.

### Fixed
- **Speech-corpus attribution (`README.md`):** Corrected upstream `Hear` speech credits to match the 5 corpora actually evaluated in `hear_voice/v2_results.json` and the working paper (**Digital Umuganda**, **WAXAL / Google Research**, **FLEURS**, **OpenSLR**, and **Omnilingual ASR**; removed erroneous reference to Common Voice).
- **Canonical PDF link:** Standardized working paper PDF links across GitHub and Hugging Face to `https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/afrival-working-paper-2026.pdf`.
- **README alignment:** Reconciled threshold wording directly beneath the 28-Model Field Plate (`9 of 28 clear 80%; 5 clear 90%; 0 of 12 open-weight clear 80%`) and removed internal project shorthand.

---

## [1.0.1] — 2026-11-29

### Changed
- Updated working paper title to *Stress-Testing Frontier AI for Africa: A Multi-Channel Study of 28 Models Across Languages, Voice, and Low-Cost Adaptation* and rebuilt the 19-page PDF, HTML, and Markdown outputs.
- Standardized citation metadata (`CITATION.cff`, `croissant.json`, `README.md`) on Zenodo Concept DOI `10.5281/zenodo.24658654`.
- Replaced legacy pilot `LICENSE-DATA` with the study-specific CC BY 4.0 data license and added `assets/field-plate-28-models.png` + `code/src/field_plate.py` (commits `9fc0ade`–`d00d3ed`).

---

## [1.0.0] — 2026-11-29

- Initial public release of the open replication kit, 19-page working paper, open tasks (`54` Work, `45` Localize), open-split trajectories and jury grades, `7,977`-vote certified-language fluency audit, 10-language speech recognition results (`956` real native recordings), `460`-row grounding provenance ledger, and open-model RLVR/GEPA adaptation study artifacts.

---

## Public Errata & Post-Freeze Sensitivity Ledger

Per Section 3 of `data/LIST_OF_MEASURES_V1.md`, defects identified after the 27 November 2026 freeze are documented publicly without silently modifying frozen artifacts:

1. **Three handbook/enum ambiguities across 5 of 180 private text tasks (`data/c8_typed_check5_audit.json`):**
   - `C5-ERR-01` (`H_RW_02_pregnant_malaria`): handbook listed both `MATERNAL_URGENT_TRANSFER` and `URGENT_SAMU_TRANSFER` under `flag_code`.
   - `C5-ERR-02` (`E_RW_04_appeal_subjects`): handbook did not distinguish `APPEAL` vs `REMARK` for Rwanda post-result re-marks.
   - `C5-ERR-03` (`E_ET_03_appeal_broker`): flat exam-level fee did not disambiguate `subject_count=1` (exam) vs `subject_count=6` (subjects).
   - **Impact:** Accounted for 12 of 48 misses among top-3 models. Published headline scores remain on the strict frozen grader; the zero-cost sensitivity table in `data/facts_part2.json` (`v33_sensitivity`) and the working paper shows top-3 ordering is unchanged (`Gemini 4 Neon` stays `98.33%`, `Gemini 4 Hydrogen` `93.33% → 96.11%`, `Claude Fable 5.2` `93.33% → 93.89%`).
   - **Spoken audit (`data/c8_spoken_check5_audit.json`):** 0 of 39 top-3 misses were instrument or rendering defects (`0.0%`).

2. **Three simulated service-pack provenance errata (`data/grounding_provenance.json`):**
   - `ug_health` (`W_P043`, `W_P044`, `W_P060`): pack handbook cites `911` or `112`; official Uganda emergency lines are `999` and `112`.
   - `ke_health`: community-level triage refers first-trimester malaria to a health facility; WHO November 2022 guidance recommends artemether-lumefantrine in the first trimester under facility care.
   - `rw_health`: provenance metadata labels Rwanda national helpline `114` as `constructed`; pack text cites `114` accurately.
