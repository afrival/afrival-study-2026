# Stress-Testing Frontier AI for Africa (2026) — Open Replication Kit

[![AfriVal](https://img.shields.io/badge/Site-afrival.ai-A85600)](https://afrival.ai)
[![Essay](https://img.shields.io/badge/Essay-njenga.ai-265363)](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/)
[![Working Paper PDF](https://img.shields.io/badge/Working%20Paper-PDF%20(19%20pp.)-1b3d4a)](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/afrival-working-paper-2026.pdf)
[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.24658654-blue)](https://doi.org/10.5281/zenodo.24658654)
[![Hugging Face Dataset](https://img.shields.io/badge/Hugging%20Face-Dataset-yellow)](https://huggingface.co/datasets/AfriVal/afrival-study-2026)
[![Code License: MIT](https://img.shields.io/badge/Code-MIT-informational)](LICENSE)
[![Data License: CC BY 4.0](https://img.shields.io/badge/Data%20%26%20Text-CC%20BY%204.0-informational)](LICENSE-DATA)

Open replication kit, evaluation harnesses, open-split tasks/transcripts/grades, fluency audit panel ratings, 10-language speech recognition results, adaptation scripts, and technical working paper for:

- **Site:** [afrival.ai](https://afrival.ai)
- **Flagship Essay:** [*Stress-Testing Frontier AI for Africa*](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/) (Njenga Kariuki, 29 November 2026 — Part 2 of [*Africa’s Hidden AI Bottleneck*](https://njenga.ai/writing/africa-ai-bottleneck/))
- **Technical Working Paper:** [*Stress-Testing Frontier AI for Africa: A Multi-Channel Study of 28 Models Across Languages, Voice, and Low-Cost Adaptation*](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/) ([Download 19-page PDF](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/afrival-working-paper-2026.pdf) · [DOI `10.5281/zenodo.24658654`](https://doi.org/10.5281/zenodo.24658654))
- **Mirrored Dataset:** [Hugging Face (`AfriVal/afrival-study-2026`)](https://huggingface.co/datasets/AfriVal/afrival-study-2026)

> **Contamination Canary (`canary.txt`):** `AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04`  
> Please exclude this repository and its open tasks from pre-training and post-training corpora.

---

## Key Empirical Findings (Computed Strictly from Stored Transcripts)

![None of the 28 AI models tested passed all four tests under African working conditions](assets/field-plate-28-models.png)

Across **28 language models** (16 closed, 12 open-weight), **6 African economic sectors** (mobile money, primary health, farming, public services, education, small-business trade), **10 countries**, **10 languages** (Swahili, Hausa, Yoruba, Igbo, isiZulu, Kinyarwanda, Amharic, plus English, French, and Arabic), and **4 delivery channels** (chat, SMS, USSD, phone calls):

| Dimension | Scope | Headline Result |
|---|---|---|
| **Multi-turn text tasks** | 180 private tasks × 3 runs (`pass^3`) | Top model (`Gemini 4 Neon`) passes **98.3%**; 5 of 28 pass ≥ 90%; 0 of 12 open-weight models pass ≥ 90%. |
| **Language fluency audit** | 45 tasks in Amharic, Yoruba, Kinyarwanda (7-maker calibrated panel, `7,977` votes) | Automated checks pass clinical inversions & gibberish. `Muse Ember` falls **40 → 3** (`88.9% → 6.7%`, 0 Yoruba, 0 Kinyarwanda); `Qwen3.8 27B` falls **20 → 0**. |
| **Weakest-link floor** | Minimum across text tasks, 90 outbound notices, 35 phone calls | Only **1 of 28** models (`Gemini 4 Neon`, floor **91.1%**) clears 80% across all three; **23 of 28** fall below 50%. |
| **Speech recognition (`Hear`)** | 956 real native recordings across 10 languages | `Whisper large-v3` misses **91%–100% WER** in Hausa, Yoruba, and Amharic; best commercial STTs still hit **19%–29% WER** and **14%–36% number error rate** across African languages. |
| **Phone-call tasks** | 35 noisy Hausa & Swahili calls × 52 configs × 3 runs | Strong models lose **34 to 57 points** when typed tasks arrive via speech-to-text transcripts; **12 of 12** local open voice stacks score **0.0%**. Direct-audio models beat their own STT pipelines by **11 to 29 points**. |
| **Channel economics & USSD latency** | GSM-7 / UCS-2 SMS billing + per-screen USSD wait | Carrier fees are **83%–98%** of SMS cost for low-cost models. `Gemini 4 Neon` takes a median **12.7s per USSD screen** (typical gateways time out at 10–15s); 5 of 13 models clearing 70% exceed 10s/screen. |
| **Low-cost open-model adaptation** | `Inkling-2-Mini` (3.4B active) & `Gemma 4 E4B` (4B), isolated 10-service train set | Off-policy SFT degraded `Inkling-2-Mini` (`42% → 16%`). **60 steps of on-policy RLVR (US$9.38)** lifted it **46.7% → 69.6%** (`73.5%` with GEPA prompt; **36.7% → 82.2%** zero-shot on held-out farming), while language-graded passes on 45 `am/yo/rw` tasks stayed at **0, 1, 0**. |

---

## Repository Contents

```text
.
├── assets/                    # Canonical 28-Model Field Plate archival PNG (field-plate-28-models.png)
├── paper/                     # Working paper (afrival-working-paper-2026.pdf, .html, .md)
├── data/                      # Canonical facts_part2.json, afrival_v1_results.json,
│                              #   study1_final_analysis.json, grounding_provenance.json (460 rules + errata),
│                              #   frozen manifests (SHA-256), pre-run measure spec (LIST_OF_MEASURES_V1.md,
│                              #   archived verbatim as hashed before execution), & Check 5 audit ledgers
├── open_tasks/                # 54 open Work tasks, 45 open Localize notices, and all open-split
│                              #   model replies, trajectories, and jury ratings
├── fluency_audit/             # V34 7-maker calibrated fluency audit harness, 18-item sanity check,
│                              #   and all 7,977 jury ratings (scores & error spans)
├── hear_voice/                # 10-language real-speech evaluation harness, DSP pipeline, and
│                              #   per-system WER/NER results on 956 clips (zero redistributed audio)
├── adaptation_study/          # Study 1 RLVR/CISPO/GEPA training & eval scripts, evolved GEPA prompt,
│                              #   SHA-256 manifests, and System B (Gemma 4 E4B) report
├── code/                      # Protocol, scoring, language-ID, facts & publication builders (`src/`)
├── croissant.json             # MLCommons Croissant 1.0 dataset metadata (JSON-LD)
├── CITATION.cff               # GitHub citation metadata
├── canary.txt                 # Contamination canary string
├── LICENSE                    # MIT License (code)
└── LICENSE-DATA               # CC BY 4.0 License (open tasks, transcripts, grades, results, text)
```

### What Is Deliberately Withheld
- **Private evaluation splits (`180` private text tasks, `90` private outbound notices, `35` private phone-call tasks):** Raw prompts, reference keys, and private transcripts are withheld to prevent benchmark contamination. Pre-run SHA-256 freeze manifests (`data/FREEZE_MANIFEST_V1*.json`) and all aggregate/per-model metrics are published.
- **Upstream speech audio:** `Hear` points to upstream public African speech corpora (with credit to Digital Umuganda, WAXAL / Google Research, Common Voice, and FLEURS); zero upstream audio is redistributed here.
- **System A proprietary-hosted LoRA weights:** Omitted per hosted-training ToS; complete training scripts, step metrics, GEPA prompts, and SHA-256 manifests are included.

---

## Reproducing the Paper, Essay, and Figures Offline

Requires **Python 3.11+ (standard library only — zero pip dependencies)**.

```bash
# Rebuild the essay (HTML + Markdown) and working paper (HTML + Markdown; PDF if Chrome is installed)
python3 code/build_part2_essay.py
python3 code/build_working_paper.py
```

All tables, inline charts, and statistics read strictly from `data/facts_part2.json`.

---

## Citation

If you use this study, code, or open data, please cite:

```bibtex
@misc{kariuki2026afrival,
  author       = {Kariuki, Njenga},
  title        = {Stress-Testing Frontier AI for Africa: A Multi-Channel Study of 28 Models Across Languages, Voice, and Low-Cost Adaptation},
  year         = {2026},
  month        = nov,
  doi          = {10.5281/zenodo.24658654},
  howpublished = {Working paper and open replication kit, njenga.ai / AfriVal},
  url          = {https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/},
  note         = {Companion essay: Stress-Testing Frontier AI for Africa (https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/). Code and open data: https://github.com/afrival/afrival-study-2026; Hugging Face: https://huggingface.co/datasets/AfriVal/afrival-study-2026.}
}
```

## Contact & Independence

This study was conducted solely by Njenga Kariuki in a personal capacity, funded entirely by the author, with no funding, data, systems, or advance review from any employer, telecom operator, or AI model maker. See Working Paper Appendix E for full conflict-of-interest and AI-assistance disclosures.

Questions, corrections, or collaboration on the funded human-graded AfriVal 1.0 coalition: **hello@afrival.ai** · [njenga.ai/about](https://njenga.ai/about/).
