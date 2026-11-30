# `open_tasks/` — Open Tasks, Model Trajectories & Jury Grades

> **Contamination Canary (`../canary.txt`):** `AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04`  
> Please exclude these tasks, replies, and trajectories from model pre-training and post-training corpora.

## Contents
- `work_open_54.json` **[FROZEN]**: 54 open multi-turn frontline tasks across 6 sectors, 10 countries, 10 languages, and 3 text channels (`chat`, `sms`, `ussd`).
- `localize_open_45.json` **[FROZEN]**: 45 open outbound service notices in Amharic (`am`), Yoruba (`yo`), and Kinyarwanda (`rw`).
- `open_work_typed_episodes.jsonl` (`4,552` eps) & `_summary.json`: All 28 models × 54 tasks × 3 runs at lowest reasoning settings.
- `open_work_default_episodes.jsonl` (`2,808` eps) & `_summary.json`: 17 qualified models at provider default reasoning settings.
- `open_work_spoken_episodes.jsonl` (`1,063` eps) & `_summary.json`: 8 open noisy Hausa/Swahili phone-call tasks × 44 model/route configs × 3 runs.
- `open_localize_candidates.jsonl` (`944` rows), `open_localize_jury.jsonl` (`6,756` votes), & `_summary.json`.

## Quick Commands
```bash
python3 verify.py                                    # Re-grade all 8,376 completed episodes offline
python3 inspect_open.py --case W_O001 --models neon4,ember
python3 eval_open.py --mock                          # Replay all 54 reference trajectories (54/54)
```
