# `hear_voice/` — 10-Language Speech Recognition (`Hear`) & Telephony Certification

Evaluates commercial cloud STT systems, local open-weight recognizers, and direct-audio language models on **956 speaker-disjoint real native recordings** (`418` number-bearing clips) across 10 languages.

**Upstream audio credit (zero third-party audio redistributed):** Digital Umuganda, WAXAL (Google Research), FLEURS, OpenSLR, and Omnilingual ASR.

## Contents
- `v2_results.json` **[FROZEN]**: Full per-language, per-system WER, CER (`am`, `rw`, `zu`), Numbers NER, speaker-cluster bootstrap 95% CIs, cost per audio minute, and latency.
- `v2_cert_spec.json` & `v2_channel_freeze.json` **[FROZEN]**: Pre-committed synthetic-caller equivalence specification (TOST + zero separable inversions + LOMO stability) and frozen telephony DSP parameters.
- `voice_metrics.py` **[FROZEN]**: Stdlib-only WER/CER/Numbers-NER and cluster-bootstrap engine.
- `v2_dsp.py`, `v2_local_asr.py`, `v2_runner.py`: Archived execution scripts preserved for methodological provenance (require upstream speech corpora plus optional `numpy`, `scipy`, `soundfile`, `torch`, `transformers`, or `mlx_whisper`).
