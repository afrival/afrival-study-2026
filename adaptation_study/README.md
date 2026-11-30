# `adaptation_study/` — Low-Cost Open-Model Adaptation Study

Complete training recipes, split manifests, evolved prompts, and evaluation reports for adapting two compact open-weight models on an isolated 10-service training set (with `farming` held out zero-shot):

- **3.4B-active MoE (`Inkling-2-Mini`):** Off-policy SFT (`42% → 16%`) vs GEPA prompt evolution vs 60 steps of on-policy RLVR/CISPO (`US$9.38`: `46.7% → 69.6%`, `73.5%` with GEPA; `36.7% → 82.2%` zero-shot on held-out farming; language-graded passes on 45 `am/yo/rw` tasks remained `0, 1, 0`).
- **4B dense Apache 2.0 (`Gemma 4 E4B`):** Monotonic lift from `10.6%` → `21.7%` (RLVR) → `27.2%` (RLVR + GEPA), with `0` safety violations.

## Contents
- `s1_gepa_work_winner.json`: Winning GEPA prompt prefix and dev evaluation table.
- `system_b_option_c_report.json`: Complete `Gemma 4 E4B` training, GPU cost, and validation report.
- `option_c_splits_manifest.json` & `manifest_a.sha256`: Training/validation split definitions and pre-registration SHA-256 checkpoint hashes. (Hosted LoRA weights for `Inkling-2-Mini` are omitted per hosted-training ToS.)
- `*.py` (8 scripts): Archived training and multi-wave evaluation scripts preserved verbatim for full methodological transparency. Because they depend on external training infrastructure (Tinker / rented 80 GB GPUs), API keys, and withheld private test splits, they are provided as reference recipes rather than offline standalone scripts. Canonical aggregated results live in `../data/study1_final_analysis.json`.
