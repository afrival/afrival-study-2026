# `data/` — Canonical Results, Freeze Manifests & Provenance Ledgers

- **`facts_part2.json`**: Canonical numbers powering every table and figure in the essay and working paper.
- **`afrival_v1_results.json`**: Full structured results across typed text, outbound notices, phone calls, and four-channel leaders.
- **`study1_final_analysis.json`**: Paired contrasts and bootstrap intervals for the open-model adaptation study.
- **`grounding_provenance.json`**: All 460 simulated service-pack rules labeled `as_published`, `shifted`, or `constructed`, plus 3 documented pack errata.
- **`c8_typed_check5_audit.json` & `c8_spoken_check5_audit.json`**: Verbatim top-3 miss audits on the private typed (`12/48` handbook/enum ambiguities across 5 cases; sensitivity table included) and spoken (`0/39` defects) splits.
- **Pre-run frozen artifacts (`FREEZE_MANIFEST_V1.json`, `FREEZE_MANIFEST_V1_1.json`, `LIST_OF_MEASURES_V1.md`, `frozen_roster_v1.json`):** Archived **verbatim** as SHA-256 hashed on 27 November 2026 before any private evaluation ran. Historical workspace paths and internal decision references inside these frozen files are preserved intentionally so `python3 verify.py` can verify every cryptographic hash byte-for-byte.
