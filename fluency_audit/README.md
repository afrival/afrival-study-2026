# `fluency_audit/` — Certified-Language Fluency Audit (`am`, `yo`, `rw`)

> **Contamination Canary (`../canary.txt`):** `AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04`

Evaluates automated passing replies on 45 tasks in Amharic (`am`), Yoruba (`yo`), and Kinyarwanda (`rw`) using an own-maker-excluded, 7-maker reader panel calibrated against human translation-quality ratings (SSA-MTE).

## Contents
- `work_fluency_jury.jsonl` (`7,977` votes): Per-reader `0–100` scores and specific clinical/linguistic error spans across 961 passing results (private task prompts withheld).
- `work_fluency_summary.json`: Aggregated raw, calibrated, and common-5 reader collapse metrics across all 28 study models and 13 adaptation-study configurations.
- `sanity_18_jury.jsonl` (`116` votes) & `sanity_18_report.json`: 18-item validation check separating fluent controls from planted-defect replies.
- `run_work_fluency_audit.py`: Archived audit execution script (kept verbatim for prompt/calibration provenance; requires private transcripts and API keys to re-execute).

## Quick Inspect
```bash
python3 inspect_open.py --fluency-failures --model ember --limit 5
```
