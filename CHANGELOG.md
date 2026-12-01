# Changelog & Public Errata

All notable changes to the **AfriVal 2026 Open Replication Kit** (`afrival/afrival-study-2026`) and any post-freeze errata are recorded here publicly. Published pre-run freeze files are never silently edited.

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
