# Contributing & Partnering

AfriVal is an independent evaluation initiative. Every task, grade, method choice, and erratum in this repository is open to external scrutiny.

## 1. Report a Task, Key, or Grading Error

If you find a factual handbook defect, grading bug, statistical issue, or wording error:

1. Open an issue using the **[Erratum Report](https://github.com/afrival/afrival-study-2026/issues/new?template=01-erratum.yml)** form with the case ID (or paper section/table), observed behavior, and evidence.
2. Confirmed defects are logged publicly in [`CHANGELOG.md`](CHANGELOG.md), fixed through a recorded commit, and affected slices are re-scored. Published results are never changed silently.

## 2. Evaluate Your Own Model on the Open Split

You can run any OpenAI-compatible API, OpenRouter model, or local vLLM/Ollama server on the 54 open multi-turn tasks using Python 3.11+ (zero pip dependencies):

```bash
python3 eval_open.py --mock                                    # verify harness offline (54/54)
python3 eval_open.py --model <model-id> --base-url <url> --runs 3 --out results/run.jsonl
```

For frontier labs, African model builders, or research groups interested in **AfriVal 1.0** evaluation under AfriVal's public equal-rules and non-influence policy, email **evals@afrival.ai** or open a **[Partner Inquiry](https://github.com/afrival/afrival-study-2026/issues/new?template=03-partner-inquiry.yml)**.

## 3. Submit a Pull Request

Before opening a pull request against the replication kit:

- Run both offline verification checks and confirm they exit `0`:
  ```bash
  python3 verify.py
  python3 eval_open.py --mock
  ```
- **Do not edit SHA-256-frozen artifacts** (`open_tasks/work_open_54.json`, `open_tasks/localize_open_45.json`, `code/work_protocol.py`, `hear_voice/voice_metrics.py`, `hear_voice/v2_*.json`, `data/LIST_OF_MEASURES_V1.md`, `data/frozen_roster_v1.json`, `data/FREEZE_MANIFEST_V1*.json`).
- Keep root CLIs (`verify.py`, `eval_open.py`, `inspect_open.py`) Python 3.11+ standard-library only so any reviewer can reproduce without installing packages.
- Never commit API keys, private credentials, or third-party speech audio.

## 4. Collaborate on AfriVal 1.0

We welcome collaboration from native-language evaluators, African universities, operators, ministries, NGOs, and frontier labs on expanding human-graded African language coverage and real frontline task suites: **hello@afrival.ai**.
