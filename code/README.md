# `code/` — Protocol, Channel Engine, Statistics & Publication Builders

## Runnable Offline (Python 3.11+ standard library only)
- `runtime.py`: Clean-room loader binding `channels.py` and `langid.py` (`data/langid_profiles_v1.json`) so frozen `work_protocol.py` runs unmodified.
- `work_protocol.py` **[FROZEN]**: Pre-run SHA-256-frozen multi-turn tool protocol, customer state machine (`WorkEnvironment`), and deterministic grader (`grade_work_episode`). Load via `sys.path.insert(0, "code"); from runtime import load_work_protocol`.
- `channels.py`: 3GPP TS 23.038 GSM-7 / UCS-2 SMS segment and USSD screen checker.
- `desks.py`: Neutral operational tool schemas (`DESKS_6`) for all 6 African sectors.
- `langid.py` + `data/langid_profiles_v1.json`: Deterministic stdlib in-language checker across all 10 study languages.
- `stats.py`: Clustered bootstrap 95% CIs, Wilson/Jeffreys bounds, and Spearman rank correlations.
- `build_working_paper.py` & `build_part2_essay.py` (with `src/`): Self-contained offline builders reading `data/facts_part2.json`.

## Archived Provenance Scripts
- `build_facts_part2.py` and `scoring.py`: Archived verbatim from the full study build for methodological transparency. Because they aggregate withheld private splits (`180` private text tasks, `90` notices, `35` calls), they do not execute standalone in this public mirror; their canonical output is `data/facts_part2.json`.
