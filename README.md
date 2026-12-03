# Stress-Testing Frontier AI for Africa (2026)

Open replication kit, verification suite, open evaluation tasks, trajectories, reader-panel ratings, and working paper for **AfriVal's 29-model empirical study** across African languages, channels, voice, and low-cost adaptation.

[![Verify](https://github.com/afrival/afrival-study-2026/actions/workflows/verify.yml/badge.svg)](https://github.com/afrival/afrival-study-2026/actions/workflows/verify.yml)
[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.24658654-A85600?style=flat-square)](https://doi.org/10.5281/zenodo.24658654)
[![Hugging Face](https://img.shields.io/badge/Hugging%20Face-Dataset-111316?style=flat-square)](https://huggingface.co/datasets/AfriVal/afrival-study-2026)
[![License](https://img.shields.io/badge/License-MIT%20%2F%20CC%20BY%204.0-3C3F45?style=flat-square)](LICENSE)

[**afrival.ai**](https://afrival.ai) · [**Essay**](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/) · [**Working Paper (PDF)**](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/afrival-working-paper-2026.pdf) · [**HTML Paper**](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/) · [**Hugging Face Dataset**](https://huggingface.co/datasets/AfriVal/afrival-study-2026) · [**Changelog & Errata**](CHANGELOG.md)

![1 of 29 AI models passed all three tests under African working conditions. The one that passed text, local language, and phone calls was too slow for USSD.](assets/field-plate-29-models.png)

---

## Start in 60 Seconds

Requires **Python 3.11+ (standard library only — zero pip dependencies)**.

```bash
# 1. Verify 15/15 pre-run freeze hashes, Croissant checksums, all 8,598 open episodes,
#    15,652 non-own-maker jury votes, and byte-identical working paper rebuild (~5s, offline)
python3 verify.py

# 2. Browse the 29-model table, open tasks, model transcripts, and fluency collapses
python3 inspect_open.py --list-models
python3 inspect_open.py --case W_O001 --models neon4,ember
python3 inspect_open.py --fluency-failures --model ember --limit 5

# 3. Test the frozen 54-task harness offline (replays reference trajectories: 54/54 pass)
python3 eval_open.py --mock

# 4. Benchmark any OpenAI-compatible API, OpenRouter model, or local vLLM server on open tasks
export OPENAI_API_KEY=...
python3 eval_open.py --model gpt-4.1 --limit 5 --runs 1
```

---

## Key Empirical Findings

Across **29 models** (16 closed, 13 open-weight), **10 languages**, **10 countries**, **6 sectors**, and **4 channels** (all numbers in `data/facts_part2.json`):

| Dimension | Scope | Headline Result |
|---|---|---|
| **Multi-turn text tasks** | 180 private tasks × 3 runs (`pass^3`) | Top model (`Gemini 4 Neon`) passes **98.3%**; **9 of 29** clear 80% and **5 of 29** clear 90%; **0 of 13** open-weight models clear 80%. |
| **Language fluency audit** | 45 tasks in Amharic, Yoruba, Kinyarwanda (7-maker calibrated panel, `8,472` rows) | Automated checks pass clinical inversions and gibberish. `Muse Ember` falls **40 → 3** (`88.9% → 6.7%`, 0 Yoruba, 0 Kinyarwanda); `Qwen3.8 27B` falls **20 → 0**. |
| **Weakest-link floor** | Minimum across text tasks, 90 outbound notices, 35 phone calls | **1 of 29** models (`Gemini 4 Neon`, floor **91.1%**) clears 80% across all three; **24 of 29** fall below 50%. |
| **Speech recognition (`Hear`)** | 956 real native recordings across 10 languages | `Whisper large-v3` misses **91%–100% WER** in Hausa, Yoruba, and Amharic; best commercial STTs still hit **19%–29% WER** and **14%–36% number error rate** across African languages. |
| **Phone-call tasks** | 35 noisy Hausa & Swahili calls × 54 configs × 3 runs | Strong models lose **34 to 57 points** when typed tasks arrive via speech-to-text transcripts; **13 of 13** local open voice stacks score **0.0%**. Direct-audio models beat their own STT pipelines by **11 to 29 points**. |
| **Channel economics & USSD latency** | GSM-7 / UCS-2 SMS billing + per-screen USSD wait | Carrier fees are **83%–98%** of SMS cost for low-cost models. `Gemini 4 Neon` takes a median **12.7s per USSD screen** (typical gateways time out at 10–15s); 5 of 13 models clearing 70% exceed 10s/screen. |
| **Low-cost open-model adaptation** | `Inkling-2-Mini` (3.4B active) & `Gemma 4 E4B` (4B), isolated 10-service train set | Off-policy SFT degraded `Inkling-2-Mini` (`42% → 16%`). **60 steps of on-policy RLVR (US$9.38)** lifted it **46.7% → 69.6%** (`73.5%` with GEPA prompt; **36.7% → 82.2%** zero-shot on held-out farming), while language-graded passes on 45 `am/yo/rw` tasks stayed at **0, 1, 0**. |

---

## Repository Map

Full schemas, frozen-file provenance notes, and runnable-vs-archived script distinctions are documented in [**`DATA_DICTIONARY.md`**](DATA_DICTIONARY.md).

```text
.
├── verify.py                  # One-command offline verification suite (~5s, stdlib only)
├── eval_open.py               # OpenAI-compatible evaluator on the 54 open Work tasks (--mock offline)
├── inspect_open.py            # CLI browser for models, open tasks, transcripts & fluency failures
├── DATA_DICTIONARY.md         # Complete schema guide & frozen-artifact provenance
├── CHANGELOG.md               # Public version history & post-freeze errata / sensitivity ledger
├── CONTRIBUTING.md            # Erratum reporting, open-set evaluation & AfriVal 1.0 collaboration
├── paper/                     # Working paper v1.2.1 (afrival-working-paper-2026.pdf, .html, .md + fonts/)
├── maker-sheets/              # 13 standardized per-maker results sheets (model calls + Tables 1 & 4)
├── MAKER_REPLIES.md           # Public verbatim replies from model makers (up to 150 words each)
├── data/                      # Canonical facts_part2.json, afrival_v1_results.json, adaptation analysis,
│                              #   460-rule grounding provenance, SHA-256 freeze manifests & v1.2 addendum
├── open_tasks/                # 54 open Work tasks, 45 open Localize notices, & all 16,698 open-split rows
├── fluency_audit/             # Calibrated 7-maker fluency audit (8,472 jury rows + 18-item sanity check)
├── hear_voice/                # 10-language speech recognition results on 956 real native clips & metrics code
├── adaptation_study/          # GEPA prompt, split manifests, SHA-256 hashes, & RLVR/CISPO training recipes
├── code/                      # Frozen work_protocol.py, channels.py, desks.py, langid.py, stats.py & builders
├── assets/                    # 29-Model Field Plate archival PNG & GitHub social preview card
├── croissant.json             # MLCommons Croissant 1.0 dataset metadata (JSON-LD)
├── CITATION.cff               # GitHub citation metadata (Zenodo Concept DOI)
├── canary.txt                 # Contamination canary string
├── LICENSE                    # MIT License (code)
└── LICENSE-DATA               # CC BY 4.0 License (open tasks, transcripts, grades, results, text)
```

### What Is Deliberately Withheld
- **Private evaluation splits (`180` private text tasks, `90` private outbound notices, `35` private phone-call tasks):** Raw prompts, reference keys, and private transcripts are withheld to preserve uncontaminated evaluation. Pre-run SHA-256 freeze manifests (`data/FREEZE_MANIFEST_V1*.json`) and all per-model metrics are published verbatim.
- **Upstream speech audio:** `Hear` points to upstream public African speech corpora (with credit to **Digital Umuganda**, **WAXAL / Google Research**, **FLEURS**, **OpenSLR**, and **Omnilingual ASR**); zero third-party audio is redistributed here.
- **Hosted `Inkling-2-Mini` LoRA weights:** Omitted per hosted-training ToS; complete training scripts, step metrics, GEPA prompts, and SHA-256 manifests are included.

> **Contamination Canary (`canary.txt`):** `AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04`  
> Please exclude this repository and its open tasks from pre-training and post-training corpora.

---

## Rebuilding the Paper & Essay Offline

```bash
python3 code/build_working_paper.py   # Writes HTML + Markdown (+ PDF if Chrome is installed) to code/out/
python3 code/build_part2_essay.py     # Writes essay HTML + Markdown to code/out/
```

All tables, inline charts, and statistics read strictly from `data/facts_part2.json`.

---

## Forking, Contributing & Score Policy

- **Forking & building:** Evaluation code is **MIT** (reuse freely in Inspect AI, `lm-evaluation-harness`, vLLM, or internal harnesses); open tasks, transcripts, and results are **CC BY 4.0** (keep out of training corpora per `canary.txt`).
- **Open-split policy:** `eval_open.py` runs only the 54 open development tasks and does **not** produce official AfriVal scores. Self-reported scores and edits to frozen/published result files are not accepted via PR.
- **Errata, adapters & reviews:** See [`CONTRIBUTING.md`](CONTRIBUTING.md), [open an issue](https://github.com/afrival/afrival-study-2026/issues/new/choose), or join [Discussions](https://github.com/afrival/afrival-study-2026/discussions).

---

## Citation

```bibtex
@misc{kariuki2026afrival,
  author       = {Kariuki, Njenga},
  title        = {Stress-Testing Frontier AI for Africa: A Multi-Channel Study of Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation},
  year         = {2026},
  month        = dec,
  doi          = {10.5281/zenodo.24658654},
  howpublished = {Working paper and open replication kit, njenga.ai / AfriVal},
  url          = {https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/},
  note         = {Companion essay: Stress-Testing Frontier AI for Africa (https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/). Code and open data: https://github.com/afrival/afrival-study-2026; Hugging Face: https://huggingface.co/datasets/AfriVal/afrival-study-2026.}
}
```

## Partnering & Independence

Self-funded by Njenga Kariuki with no outside backing, data, or advance review from any employer, operator, or model maker. See [disclosures](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/#appendix-e) and [spend](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/#appendix-c) in the working paper.

- **Model evaluations & methodology:** **evals@afrival.ai**
- **Partnerships, errata & general inquiries:** **hello@afrival.ai** · [afrival.ai](https://afrival.ai) · [Open an issue](https://github.com/afrival/afrival-study-2026/issues/new/choose)
