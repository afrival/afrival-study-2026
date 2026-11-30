# Contributing, Forking & Partnering

AfriVal is an independent evaluation initiative. Every task, grade, method choice, and erratum in this repository is open to external scrutiny.

## 1. Report a Task, Key, or Grading Error

If you find a factual handbook defect, grading bug, statistical issue, or wording error:

1. Open an issue using the **[Erratum Report](https://github.com/afrival/afrival-study-2026/issues/new?template=01-erratum.yml)** form with the case ID (or paper section/table), observed behavior, and evidence.
2. Confirmed defects are logged publicly in [`CHANGELOG.md`](CHANGELOG.md), fixed through a recorded commit, and affected slices are re-scored. Published results are never changed silently.

## 2. Evaluate Your Own Model on the Open Split

Run any OpenAI-compatible API, OpenRouter model, or local vLLM/Ollama server on the 54 open multi-turn tasks using Python 3.11+ (zero pip dependencies):

```bash
python3 eval_open.py --mock                                    # verify harness offline (54/54)
python3 eval_open.py --model <model-id> --base-url <url> --runs 3 --out results/run.jsonl
```

> **Open-Split Score Policy:** `eval_open.py` runs only the 54 public development tasks. Results from `eval_open.py` are **not official AfriVal scores** (they exclude the 180 private text tasks, 90 outbound notices, 35 phone-call tasks, and calibrated local-language fluency audit) and should never be represented as official benchmark rankings.

For frontier labs, African model builders, or research groups interested in **AfriVal 1.0** evaluation under AfriVal's public equal-rules and non-influence policy, email **evals@afrival.ai** or open a **[Partner Inquiry](https://github.com/afrival/afrival-study-2026/issues/new?template=03-partner-inquiry.yml)**.

## 3. What Pull Requests Are Accepted vs. Not Accepted

**Welcomed via Pull Request:**
- Bug fixes or ergonomics improvements to `verify.py`, `eval_open.py`, `inspect_open.py`, or documentation
- Confirmed errata documentation in `CHANGELOG.md` (paired with an Erratum issue)
- Community framework adapters (e.g., Inspect AI, `lm-evaluation-harness`, vLLM/Ollama launch recipes, or African-language test helpers)

**Never merged via Pull Request:**
- Self-reported model scores or edits to published result ledgers (`data/facts_part2.json`, `data/afrival_v1_results.json`, `data/study1_final_analysis.json`)
- Modifications to any of the **9 pre-run SHA-256-frozen artifacts** (`open_tasks/work_open_54.json`, `open_tasks/localize_open_45.json`, `code/work_protocol.py`, `hear_voice/voice_metrics.py`, `hear_voice/v2_*.json`, `data/LIST_OF_MEASURES_V1.md`, `data/frozen_roster_v1.json`, `data/FREEZE_MANIFEST_V1*.json`) — CI rejects any PR that alters frozen hashes

**Before opening a PR:**
- Confirm `python3 verify.py` exits `0` and `python3 eval_open.py --mock` passes `54/54`.
- Keep root CLIs Python 3.11+ standard-library only (zero pip dependencies).
- Never commit API keys, private credentials, or third-party speech audio.

## 4. Forking & Building on AfriVal

Forks, independent reproductions, and downstream tools are explicitly encouraged:
- **Code (`MIT`):** Reuse `code/channels.py`, `code/langid.py`, `code/desks.py`, `eval_open.py`, or `verify.py` freely in your own evaluation stacks or products with standard MIT attribution.
- **Open tasks, transcripts & results (`CC BY 4.0`):** Adapt or analyze with attribution — and respect the contamination canary (`AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04`) by keeping open tasks and transcripts out of training corpora.
- Built a community adapter, notebook, or independent reproduction? Share it in [**AfriVal 1.0 Partners & Builders**](https://github.com/afrival/afrival-study-2026/discussions/categories/afrival-1-0-partners-builders).

## 5. Collaborate on AfriVal 1.0

We welcome collaboration from native-language evaluators, African universities, operators, ministries, NGOs, and frontier labs on expanding human-graded African language coverage and real frontline task suites: **hello@afrival.ai**.
