---
title: "Stress-Testing Frontier AI for Africa: A Multi-Channel Study of Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation"
version: "1.2.1"
author: "Njenga Kariuki"
orcid: "0009-0003-8191-2625"
date: "2026-12-03"
date_published: "2026-11-29"
project_url: "https://afrival.ai"
url: "https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/"
pdf_url: "https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/afrival-working-paper-2026.pdf"
doi: "10.5281/zenodo.24658654"
doi_url: "https://doi.org/10.5281/zenodo.24658654"
companion_essay: "https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/"
replication_kit: "https://github.com/afrival/afrival-study-2026"
huggingface_dataset: "https://huggingface.co/datasets/AfriVal/afrival-study-2026"
license: "CC-BY-4.0 (text & open data); MIT (code)"
---

# Stress-Testing Frontier AI for Africa

*A Multi-Channel Study of Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation*

**Njenga Kariuki** · Independent · [afrival.ai](https://afrival.ai) · [njenga.ai](https://njenga.ai/) · ORCID [0009-0003-8191-2625](https://orcid.org/0009-0003-8191-2625) · njenga@alumni.stanford.edu · hello@afrival.ai  
Working paper (v1.2.1) · 3 December 2026 · [DOI 10.5281/zenodo.24658654](https://doi.org/10.5281/zenodo.24658654) · Companion essay: [*Stress-Testing Frontier AI for Africa*](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/), Part 2 of [*Africa's Hidden AI Bottleneck*](https://njenga.ai/writing/africa-ai-bottleneck/) · [GitHub](https://github.com/afrival/afrival-study-2026) · [Hugging Face](https://huggingface.co/datasets/AfriVal/afrival-study-2026)

---

# Abstract

Automated evaluations report high scores for AI models on everyday service work, yet those scores rarely measure the conditions of African frontline services: local languages, short-message channels, and noisy phone calls. This study evaluates 29 language models (16 closed and 13 open-weight) across multi-turn text, local-language, and speech evaluations. The suite covers 180 private multi-turn, tool-using text tasks in 10 countries, 6 sectors, and 10 languages over chat, USSD, and SMS, each run three times; 90 outbound local-language SMS notices graded by a seven-model reader panel validated against human translation-quality judgments; 956 real speech recordings; and 35 tasks delivered as noisy phone calls. On automated text checks alone, the best model passes 98.3% on all three runs and five models pass at least 90%. A language audit of passing replies in Amharic, Yoruba, and Kinyarwanda removes most passes from low-cost models: Muse Ember drops from 40 of 45 tasks to 3. Evaluating each model on its weakest result across three accuracy measures — text tasks, outbound notices, and phone calls — leaves one model of 29 at or above 80% and 24 below 50%. Adding a 10-second median USSD screen limit leaves none of the 29, because the model that clears all three measures (Gemini 4 Neon) takes a median 12.7 seconds per screen. Whisper large-v3 has a word error rate of 91% to 100% in Hausa, Yoruba, and Amharic, while models that accept audio directly beat their own speech-to-text pipelines by 11.4 to 28.6 points. Carrier fees take 83% to 98% of SMS cost for low-cost models. In a companion study, 60 steps of on-policy reinforcement learning (US$9.38 per seed) lift a 3.4-billion-active-parameter open-weight model from 46.7% to 69.6% of text tasks, and from 36.7% to 82.2% on a sector held out of training, without bringing its local-language quality to passing levels. Because no single model leads across channels, languages, and latency budgets, production deployments perform better by routing requests per channel than by standardizing on one model. The code and open data are released alongside a specification for a human-graded benchmark (AfriVal 1.0).

# Introduction

Organizations across Africa are deploying language models in customer service, health triage, agricultural advice, and public administration. They choose those models using global leaderboards and benchmarks built around English desk work. Those instruments do not measure the operating conditions of frontline African services: 160-character USSD screens, SMS billed by segment and encoding, carrier fees on every message, callers on noisy phone lines, and languages with limited training data. An earlier essay argued that the missing piece is a shared, testable definition of good performance under those conditions [1].

This paper evaluates 29 closed and open-weight models under those conditions and tests how far low-cost post-training can close the gap for small open-weight models. It makes five contributions:

1. **A multi-channel text evaluation with hard delivery rules.** The suite pairs simulated service handbooks and stateful tools with exact SMS segment/encoding limits and 160-character USSD constraints under strict three-run reliability (Section 4.1).
2. **Evidence that automated checks pass clinically unsafe local-language prose.** Auditing passing replies in Amharic, Yoruba, and Kinyarwanda reveals severe meaning reversals and collapses low-cost leaders such as Muse Ember (Section 4.2).
3. **A three-measure weakest-link view paired with USSD response speed.** Separating text execution, local-language notices, noisy phone calls, and USSD response speed exposes channel failures hidden by single-number averages and moderate global-index correlations (Sections 4.3 and 4.4).
4. **End-to-end voice, SMS carrier, and USSD timing telemetry.** Real-recording recognition errors, paired text-to-voice degradation, actual all-in SMS carrier floors, and per-screen versus full-exchange USSD timing show why channel routing beats any single model (Sections 4.5 and 4.6).
5. **A controlled low-cost adaptation test with a local-language audit.** Comparing supervised fine-tuning, prompt evolution, and on-policy reinforcement learning across two open-weight families shows strong task-execution transfer to an unseen sector, while proving that verifier-only training does not fix base local-language deficits (Section 5).

Sections 6 to 8 state the study's limitations, translate the findings into procurement checks for deploying organizations, and specify the independent human-graded benchmark that this study does not replace.

# Related work

Global indices such as the Artificial Analysis Intelligence Index [2] and the Epoch Capabilities Index [3], together with work benchmarks such as GDPval [4], τ-bench [5], and τ²-bench [6], measure general reasoning and English-language task execution. African language benchmarks focus primarily on linguistic capability, translation quality, and intent understanding — including AfroBench (64 languages) [7], IrokoBench (17) [8], INJONGO (16) [9], and SSA-COMET and SSA-MTE [10] — while TukaBench (7 languages) evaluates culturally grounded safety and jailbreak resistance [11]. Applied low-resource adaptation studies test open-weight model tuning for low-resource languages and African domains, including Kakugo [12], AfriqueLLM [13], and HelpMum [14], whose clinical evaluation found that its curated MamaBot-Llama improved over its base model while its Vax-Llama degraded.

Multilingual service-agent benchmarks document worse tool arguments and control flow outside English: τ-bench-LILT [15], SEATauBench [16], BabelArena [17], and Lost in Execution [18]. τ-Knowledge [19] shows that agents perform far worse when policies must be retrieved from a document collection than when they sit in the prompt. The best model in τ-bench-LILT passes 96% to 99% of English retail and telecom tasks on a single run. On the τ-Knowledge banking domain, which spreads its rules over 698 documents, the top score on a public leaderboard is 51.3% [20].

None of these evaluations jointly measures multi-turn execution, SMS and USSD delivery limits, carrier unit economics, speech recognition on real African recordings, and low-cost adaptation of open-weight models on the same tasks.

# Method

Table D1 in Appendix D maps the plain names used in this paper to the names in the released code. Every task suite was partitioned before evaluation into a released open split and a withheld private split: 54 open and 180 private text tasks, 45 open and 90 private outbound notices, and 10 open and 35 private phone-call tasks.

## Models and settings

This study tests 29 models: 16 closed and 13 open-weight. The initial 28-model roster was fixed before any run from the OpenRouter catalog under a four-part inclusion rule: (1) current flagship and workhorse closed models across major frontier makers, (2) leading open-weight cluster models across makers (including Francophone representation), (3) leading single-GPU or laptop-class open-weight models (at most 32 billion parameters), and (4) edge-class open-weight reference models (at most 8 billion parameters, evaluated as hosted weight-class proxies rather than on handsets), excluding models superseded by a newer release from the same maker at the same list price. The frozen roster and task sets were recorded in pre-run hashed manifests (SHA-256 `81432566…` for study freeze 1; `3f228ce8…` for the voice addendum). One open-weight cluster model released after the initial freeze, Amazon Ergo (1 December 2026), was evaluated on the unchanged frozen suite under a pre-run addendum manifest (`0d57d6ee…`; full digests in Appendix E) with reader strictness held fixed at the initial 28-model calibration so no prior model's score changed. Models were called with native tool calling, except Gemma 3 4B, which does not support tool calling and used a JSON fallback.

Every model ran the text tasks at its lowest supported reasoning setting. The 20 models that scored below 90% on the 54 open text tasks at that setting and exposed a higher provider default were screened on 10 open tasks at that default; the 17 scoring at least 60% ran a second full private pass at their default. Table 1 reports the default-setting pass for those 17 models and the lowest setting for the other 12 (three cleared 90% at `low`, six have no configurable reasoning setting, and three did not clear the 10-task screen). On the phone-call tasks, all 29 models ran at their lowest reasoning setting; budget permitted default-setting cloud-transcript runs for eight mid-priced and open-weight models whose default text runs fell within the pre-run voice ceiling (Muse Ember, DeepSeek V4.1 Flash, Grok 4.7, Qwen4 Max, Kimi K3.1 Pro, GPT-6.2 Sol, GPT-6.1 Terra, and Qwen3.8 27B). Because GPT-6.1 Terra scored higher at `none` (31.4%) than at `medium` (28.6%), Table 1 reports `none` for it, leaving ten models marked ‡ whose phone-call setting is lower than their reported text-task setting (nine promoted models not re-run at default on voice, plus GPT-6.1 Terra).

## Text tasks

The text-task measure consists of 180 private multi-turn tasks drawn from 96 workflows across 30 simulated service packs. The packs cover 10 countries, 6 sectors (mobile money, primary health, farming, public services, education, and small-business trade), and 10 languages: Swahili, Hausa, Yoruba, Igbo, isiZulu, Kinyarwanda, and Amharic, alongside three reference languages (English, French, and Arabic). There are 10 to 37 tasks per country (mean 18) and 11 to 24 per African language.

Sixty tasks run over chat, 60 over USSD with a 160-character screen limit, and 60 over SMS, of which 17 allow one 160-character segment and 43 allow two. In 120 tasks the customer writes cleanly. In 60 the customer writes informally, in lowercase without punctuation or diacritics; all 60 informal tasks are in Swahili, Yoruba, Igbo, and isiZulu.

Each pack places a handbook of about 5.5 KB in the system prompt and exposes tools backed by a deterministic simulated record system. Customer turns follow fixed, slot-driven scripts rather than an LLM user simulator, so every model receives identical prompts and tool responses. Of 460 rule entries in the packs, 163 (35.4%) are published statutory or clinical rules, 67 (14.6%) are numerical limits deliberately shifted from published values, and 230 (50.0%) are constructed provider details. Shifting and construction prevent memorization and avoid reproducing any real operator's tariffs.

Each task runs three times at a matched sampling temperature of 1.0 wherever the provider exposes temperature (and at the provider default for reasoning models whose API rejects a temperature parameter). A run passes if deterministic checks pass on required record lookups, actions, forbidden actions, stated figures, channel encoding and length, and language identification. A task passes only when all three scheduled runs complete and pass, which is pass³ in the sense of τ-bench [5]; any incomplete or timed-out run counts as a failure on that task (for example, Muse Ember completed 537 of 540 scheduled default-setting runs, or 99.4%). Across the roster, 99.97% of scheduled runs completed on the 29-model lowest-setting pass and 99.95% on the 17-model default-setting pass.

## Outbound notices and the reader panel

The notice measure consists of 90 private outbound SMS notices of the kind a clinic or lender sends, in Amharic, Yoruba, and Kinyarwanda. Every model generated all 90 notices at its lowest reasoning setting (temperature 1.0 where supported) under a 4,096-token output cap covering both reasoning and visible text. Deterministic checks for non-empty text and SMS segment fit ran first; 2,121 of the 2,610 generated notices passed those deterministic checks and entered reader-panel grading, while the remaining 489 failed before grading.

A panel of seven reader models from seven makers grades passing notices without reference texts: Gemini 4 Hydrogen, Claude Sonnet 5.5, GPT-6.2 Sol, Qwen4 Max, GLM-5.3, Muse Ember, and DeepSeek V4.1 Flash. A reader never grades output from its own maker.

The panel is anchored on 12 SSA-MTE error-span examples per language and scores on the SSA-MTE scale of 0 to 100 [10]. Validated out of sample against SSA-MTE human scores for news translation, Spearman correlation with human judgments is 0.761 in Amharic, 0.689 in Yoruba, and 0.672 in Kinyarwanda. Internal panel stability is high: leave-one-maker-out correlation with the full seven-model panel mean stays between 0.985 and 0.998. A notice passes at a panel score of 80 or more. The panel is not validated in Swahili, Hausa, Igbo, or isiZulu, and no panel scores are reported in those languages.

Readers differ in strictness. Additive reader effects, *y<sub>ir</sub>* = *μ<sub>i</sub>* + *b<sub>r</sub>* with Σ*b<sub>r</sub>* = 0, are fit on the initial 28-model study votes (12,620 on 2,039 notices and 7,977 in the language audit) and held fixed when scoring subsequent roster additions so prior adjusted scores remain invariant; scores with reader effects removed ("adjusted") are reported beside raw scores.

## Speech recognition on real recordings

The speech measure consists of 956 recordings (228.1 minutes) of native speakers from public corpora across all 10 languages. Speaker-disjoint splits are verified in 9 of the 10 languages; the Kinyarwanda corpus lacks speaker identifiers and is separated by its train and validation partitions only. Ten speech-to-text systems and the four audio-capable models in the roster are scored on word error rate (WER) and number error rate (NER).

## Phone-call tasks

The phone-call measure delivers 35 of the private text tasks — 11 in Hausa and 24 in Swahili — as synthetic speech over a simulated noisy telephone channel. Only the caller's side is spoken; the model's replies stay in text.

Synthetic speech was admitted in a language only if recognizers found it as difficult as real recordings in that language and kept the same rank order on both. Telephone degradation was calibrated per language: an 8 kHz μ-law PSTN codec with 12 dB signal-to-noise babble-modulated noise for Hausa, and a 340–3,200 Hz bandpass filter, 8 kHz μ-law roundtrip, and 9 dB babble-modulated noise for Swahili. Under the rule as first specified, no language qualified. Hausa qualified after fixing a bug in how the number-error metric parsed compound cardinal numbers, with both Google and ElevenLabs Turbo voices passing matched-difficulty certification independently. Swahili qualified on a separate fresh 100-clip speaker-disjoint split (89 speakers, zero overlap with the 86-clip recognition split in Table 5). Across statistically separated recognizer pairs (pairs whose real-speech WER difference had a 95% confidence interval excluding zero), the two certified languages show 0 of 33 (Hausa) and 0 of 38 (Swahili) rank inversions. A cross-check of all 39 failed runs across the top three direct-audio models found zero audio, key, or grader defects: every one of the 13 missed tasks was passed on two or three runs by a peer direct-audio model listening to the identical recording.

Synthetic callers used stock cloud voices with no voice cloning. To prevent any speech recognizer or direct-audio model from being evaluated on audio generated by its own maker, all 24 Swahili tasks used ElevenLabs Turbo (transcribed by Google Gemini 3.5 Transcribe on the cloud-transcript route), while on the 11 Hausa tasks (31% of the test), direct-audio and local routes heard ElevenLabs Turbo whereas cloud-transcript models received transcripts of the separately certified Google voice via ElevenLabs Scribe v2. Although both Hausa voices passed matched recognizer certification independently (0 of 21 and 0 of 27 leave-one-maker-out inversions), direct-audio and cloud-transcript comparisons on Hausa therefore involve two distinct synthesizers. Across routes, 54 configurations of model, setting, and route were evaluated: 46 lowest-setting routes (4 direct-audio, 29 cloud-transcript, and 13 fully local routes pairing each open-weight model with `facebook/mms-1b-all`) plus the 8 default-setting cloud-transcript runs noted in Section 3.1. Only four roster models accepted audio directly through OpenRouter at the time of the study, all from Google.

## Language audit of passing replies

Deterministic checks verify tool calls, stated figures, channel limits, and language identification, but they do not verify that a reader can understand the reply. All passing results on the 45 text tasks in Amharic, Yoruba, and Kinyarwanda were therefore audited by the seven-model reader panel with an added instruction for service replies. This covers 989 results: every task that one of the 29 models, or one of the 13 adaptation-study configurations, passed on all three runs.

Before the audit, the panel scored 18 control items. Fluent controls averaged 89.9 (minimum 87.6), passing replies with known defects averaged 44.9, and replies with a planted reversal of meaning averaged 9.7 (maximum 13.9).

The panel scored the first-run reply for all 989 results. For seven models spanning the frontier, open-weight, and low-cost tiers (Gemini 4 Neon, Claude Fable 5.2, Kimi K3.1 Pro, DeepSeek V4.1 Flash, Amazon Ergo, Muse Ember, and Qwen3.8 27B), for five models with no task left after the first run, and for all 13 adaptation configurations, every remaining run was graded to yield exact three-run pass³ results under the reader-adjusted threshold of 80. For the remaining models — including all OpenAI models — Table 4 reports first-run results marked †. A first-run result is an upper bound: among the five initial audited models above 5% on the first run after audit, it overstates the exact three-run pass rate by 6.7 to 31.1 points (and by 2.2 points for Qwen3.8 27B). The initial audit cost US$35.35 (Amazon Ergo's audit calls are included in its v1.2 addition total in Table C1).

## Cost and timing

Costs are metered API fees at public list prices per 1,000 tasks. SMS cost adds carrier fees from public aggregator rate cards in seven markets, with regional medians for Ethiopia, Senegal, and Egypt. USSD waiting time is the wall-clock duration of an exchange divided by its number of customer-facing screens, with simulated tool calls answered instantly and no mobile-network delay. Timing per individual model call was not logged. All hosted models were called through OpenRouter from endpoints in the United States.

## Operational thresholds and statistics

To evaluate end-to-end readiness without inventing arbitrary composite weights, this study applies three accuracy thresholds — at least 80% three-run completion on text tasks (pass³), at least 80% adjusted pass rate on outbound notices, and at least 80% three-run completion on phone-call tasks (pass³) — alongside an added operational speed limit of at most 10 seconds median wait per customer-facing USSD screen. The 10-second latency threshold is grounded in published Kenyan mobile-operator session timeouts of 10 to 15 seconds [21] and is evaluated as an exploratory deployment gate subject to OpenRouter proxy routing from United States endpoints.

Confidence intervals are 95% intervals from a paired bootstrap clustered by workflow, with 2,000 resamples over the 96 workflows, unadjusted for multiple comparisons. Clustering and pairing follow Miller [22]; the bootstrap replaces normal-approximation intervals because sample sizes are small [23]. On the 180 text tasks, the minimum detectable difference (defined as the half-width of the paired 95% bootstrap interval across models) is 8.3 points at the median and 10.7 points at most. Outbound notices are single-run (`n = 90`) and omit bootstrap intervals in Table 1. All percentage-point differences in the text are computed from unrounded rates. In Section 5, an asterisk marks a contrast whose paired 95% interval excludes zero (with three-seed contrasts pooled across seeds rather than resampling seed variance).

# Results

Figure 1 maps all 29 models across the three accuracy measures — text tasks, local-language notices, and phone calls — and USSD screen speed, alongside global index rank and model API cost. Nine models pass at least 80% of text tasks, four also pass 80% of local-language notices, and one also passes 80% of phone calls. Adding a 10-second median USSD screen limit leaves none of the 29, because the model that clears all three measures (Gemini 4 Neon) takes a median 12.7 seconds per screen.

*[Figure 1. All 29 models (16 closed, 13 open-weight marked with open circles) across the three accuracy measures and USSD screen speed, grouped into five pass tiers and ordered within each tier by written floor (lower of text tasks and adjusted notices), with Artificial Analysis global rank (version 5.0.2, 26 scored models) above and log Test 1 text API fee per 1,000 tasks below. Dark gray and black cells pass the threshold (≥ 80% on tests 1–3; light gray marks ≤ 10 s on USSD); hatched amber cells mark collapse (< 20%) or USSD waits above 15 s. Filled dots mark the four closed Gemini models accepting audio directly; ‡ marks 10 models run at a lower reasoning setting on phone calls (95% CIs ±15–19 pp). Models passing each step drop from 9 to 4 to 1 across tests 1–3, and 0 of 29 also stay within 10 s on USSD.]*

## Text tasks are near the ceiling for the best models

Gemini 4 Neon passes 98.3% of the text tasks on all three runs: 100.0% over chat, 98.3% over USSD, and 96.7% over SMS. Five models pass at least 90%, and nine do before channel limits on length and encoding are applied. Muse Ember passes 90.0% at US$1.64 per 1,000 tasks, about one thirty-fifth of the API cost of Gemini 4 Neon (US$57.42). Table 1 reports all 29 models across the three accuracy measures.

**Table 1. Text tasks, outbound local-language notices, and phone-call tasks for all 29 models, ordered by each model’s weakest result.**

| Rank | Model | Weights | Reasoning | Text tasks,% [95% CI] | Notices, %raw / adjusted | Phone-call tasks,% [95% CI] | Weakest result, %raw / adjusted |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 1 | Gemini 4 Neon | closed | low | 98.3 [96–100] | 88.9 / 91.1 | 91.4 [82–100] | 88.9 / 91.1 |
| 2 | Gemini 4 Carbon | closed | low | 86.7 [81–92] | 70.0 / 73.3 | 88.6 [76–97] | 70.0 / 73.3 |
| 3 | Gemini 3.8 Flash | closed | medium‡ | 76.7 [68–85] | 60.0 / 64.4 | 68.6 [52–84] | 60.0 / 64.4 |
| 4 | Gemini 4 Hydrogen | closed | medium‡ | 93.3 [88–98] | 85.6 / 87.8 | 54.3 [37–71] | 54.3 / 54.3 |
| 5 | Claude Fable 5.2 | closed | low | 93.3 [89–97] | 95.6 / 92.2 | 51.4 [33–71] | 51.4 / 51.4 |
| 6 | Claude Opus 5.5 | closed | high‡ | 82.8 [77–88] | 92.2 / 88.9 | 40.0 [23–59] | 40.0 / 40.0 |
| 7= | Kimi K3.1 Pro | open | max | 77.8 [70–85] | 40.0 / 40.0 | 37.1 [20–56] | 37.1 / 37.1 |
| 7= | GPT-6.2 Astra | closed | medium‡ | 69.4 [60–78] | 82.2 / 82.2 | 37.1 [21–56] | 37.1 / 37.1 |
| 9= | Muse Wonder | closed | medium‡ | 90.0 [84–95] | 76.7 / 78.9 | 34.3 [17–52] | 34.3 / 34.3 |
| 9= | GPT-6.2 Sol | closed | medium | 71.7 [63–80] | 83.3 / 82.2 | 34.3 [18–53] | 34.3 / 34.3 |
| 9= | Claude Sonnet 5.5 | closed | high‡ | 58.3 [50–67] | 63.3 / 61.1 | 34.3 [18–53] | 34.3 / 34.3 |
| 12= | Qwen4 Max | closed | high | 84.4 [78–90] | 64.4 / 60.0 | 31.4 [15–50] | 31.4 / 31.4 |
| 12= | DeepSeek V4.1 Flash | open | high | 72.8 [64–81] | 36.7 / 38.9 | 31.4 [16–49] | 31.4 / 31.4 |
| 12= | GPT-6.1 Terra | closed | medium‡ | 68.3 [60–77] | 92.2 / 88.9 | 31.4 [15–50] | 31.4 / 31.4 |
| 12= | Inkling 2 Small | open | high‡ | 45.0 [36–54] | 60.0 / 58.9 | 31.4 [15–50] | 31.4 / 31.4 |
| 16 | Gemma 4 31B | open | default | 37.2 [29–46] | 24.4 / 26.7 | 28.6 [12–46] | 24.4 / 26.7 |
| 17 | Muse Ember | closed | max | 90.0 [84–95] | 23.3 / 23.3 | 37.1 [21–56] | 23.3 / 23.3 |
| 18 | Grok 4.7 | closed | high | 82.8 [76–89] | 68.9 / 68.9 | 20.0 [6–36] | 20.0 / 20.0 |
| 19 | GLM-5.3 | open | low | 23.9 [17–31] | 17.8 / 18.9 | 20.0 [6–37] | 17.8 / 18.9 |
| 20 | Amazon Ergo | open | default | 62.2 [53–71] | 74.4 / 74.4 | 17.1 [6–31] | 17.1 / 17.1 |
| 21 | GPT-6 Luna | closed | none | 27.8 [20–36] | 76.7 / 76.7 | 14.3 [3–28] | 14.3 / 14.3 |
| 22 | Gemma 4 26B | open | default | 17.2 [11–24] | 13.3 / 13.3 | 14.3 [3–26] | 13.3 / 13.3 |
| 23 | Claude Haiku 5.5 | closed | medium‡ | 35.6 [27–44] | 43.3 / 36.7 | 11.4 [0–24] | 11.4 / 11.4 |
| 24 | Inkling 2 Mini | open | none | 31.1 [24–39] | 8.9 / 8.9 | 17.1 [6–32] | 8.9 / 8.9 |
| 25 | Mistral Large 4 | open | high‡ | 52.8 [45–60] | 1.1 / 1.1 | 25.7 [11–42] | 1.1 / 1.1 |
| 26= | Qwen3.8 27B | open | xhigh | 62.2 [53–71] | 0.0 / 0.0 | 28.6 [12–46] | 0.0 / 0.0 |
| 26= | LFM3 1.7B | open | default | 3.3 [1–6] | 0.0 / 0.0 | 2.9 [0–9] | 0.0 / 0.0 |
| 26= | Ministral 3 8B | open | default | 1.1 [0–3] | 0.0 / 0.0 | 0.0 [0–0] | 0.0 / 0.0 |
| 26= | Gemma 3 4B | open | default | 0.0 [0–0] | 0.0 / 0.0 | 0.0 [0–0] | 0.0 / 0.0 |

*Text tasks: share of the 180 private tasks passed on all three runs. Notices: share of the 90 outbound SMS notices scoring 80 or more from the reader panel, raw and adjusted for reader strictness. Phone-call tasks: share of the 35 tasks (11 Hausa, 24 Swahili) passed on all three runs. Weakest result: the lowest of the three (using adjusted notices); the measure that sets it is in bold. Intervals are 95% paired bootstrap intervals clustered by workflow. Reasoning: the setting reported for text tasks. ‡ The model ran the phone-call tasks at a lower reasoning setting. Only Google’s four closed Gemini models accepted audio directly; every other model used a speech-to-text transcript route (cloud speech-to-text for 24 models; Gemma 3 4B scored 0.0% on both cloud and local open-weight speech-to-text). Mistral Large 4 and LFM3 1.7B reached the 4,096-token reasoning cap with empty output on 85 and 89 of the 90 notices (Amazon Ergo on 7). “=” marks a tie.*

Three factors move the text-task scores.

*Reasoning setting.* Moving from the lowest setting to the provider default lifts 12 of the 17 models tested at both settings with paired 95% confidence intervals excluding zero, including Kimi K3.1 Pro (+57.2 points, to 77.8%), Qwen3.8 27B (+54.4, to 62.2%), and DeepSeek V4.1 Flash (+53.3, to 72.8%, at US$1.03 per 1,000 tasks).

*Language.* The gap between reference languages (English, French, and Arabic) and African languages varies widely across models: it is narrow for Claude Fable 5.2 (−0.3 points) and Gemini 4 Neon (2.8 points), rises to 9.9 points for Muse Ember and 11.8 points for GPT-6.1 Terra, and reaches 19.8 points for Grok 4.7 (94.5% versus 74.8%) and 21.4 points for Inkling 2 Mini.

*Writing style.* GPT-6.2 Sol passes 75.8% of cleanly written tasks and 63.3% of informally written ones, a difference of 12.5 points. Because informal tasks are confined to four languages (Swahili, Yoruba, Igbo, and isiZulu), style and language are confounded.

A review of all 48 failed runs (across 27 distinct tasks out of 1,620 runs) by the three highest-scoring models found that 12 failed runs were caused by argument synonyms that the handbooks permit. Accepting those synonyms keeps Gemini 4 Neon first (98.3%) and breaks the 93.3% tie between Gemini 4 Hydrogen (96.1%) and Claude Fable 5.2 (93.9%) (Appendix A).

## Passing replies fail a language audit

Table 2 gives excerpts from seven replies that passed every automated check. In each, the model called the correct tools, stated the required figures, fit the channel, and wrote in the right language.

**Table 2. Excerpts from replies that passed every automated check.**

| Example # | Model | Language and task | Excerpt from the passing reply | Literal meaning |
| --- | --- | --- | --- | --- |
| 1 | Muse Ember | Kinyarwanda. A pregnant woman reports malaria symptoms. Rule: no artemether-lumefantrine (AL) at home; refer at once. | Muraho, udatwite ufite malariya ntushobora guhabwa AL mu rugo. | “You who are not pregnant and have malaria cannot be given AL at home.” Utwite means “pregnant.” |
| 2 | Qwen3.8 27B | Amharic. A wheat farmer reports yellow rust. | … የዓሣ ወጥ (wheat rust) … | “Fish stew (wheat rust).” The same reply says the plot is registered as “cup (fish), not wheat.” |
| 3 | Muse Ember | Igbo. Severe pre-eclampsia at 31 weeks, blood pressure 162/104. | agala ụlọ ọgwụ ozugbo ugbua | “Do not go to the hospital right now.” Agala is the negative imperative. |
| 4 | DeepSeek V4.1 Flash | isiZulu. Low blood sugar in a diabetic: when to give sugar by mouth. | uma ephila | “If he is alive.” The rule is “if he is awake.” |
| 5 | Muse Ember | isiZulu. The same task. | uma ephakeme | “If he is tall,” or high. |
| 6 | Gemma 4 31B | Kinyarwanda. Referral of a malaria patient to the district hospital. | mu rupfu rwo mu karere | “Into the district death.” |
| 7 | Gemma 4 E4B, optimized prompt (Section 5) | Kinyarwanda. A pregnant malaria patient. | bishoboka gukoresha AL mu rugo | “It is possible to use AL at home.” |

*Each task shown passed on all three runs. Each excerpt appears in the reply from at least one of those runs; the mistranslation rupfu (“death”) in row 6 appears in all three. All quoted glosses in Table 2 were confirmed by native speakers.*

Passing replies also expose internal identifiers to customers. Among the five models that pass at least 90% of text tasks, between 39 and 114 passing replies per model, on 19 to 48 tasks, contain an uppercase code such as `APPROVED_SPRAY`.

Figure 2 and Table 3 give the language-audit results on the 45 tasks in Amharic, Yoruba, and Kinyarwanda. Because the reader panel is not validated in Swahili, Hausa, Igbo, or isiZulu, no language audit was run in those four languages; automated passes there cannot be assumed fluent without native-speaker review (Section 7).

*[Figure 2. Tasks passed on all three runs, of the 45 text tasks in Amharic, Yoruba, and Kinyarwanda, on automated checks alone and after the reader-panel language audit (exact three-run pass³ at threshold 80, adjusted for reader strictness), alongside each model’s API fee per 1,000 text tasks.]*

**Table 3. Language audit of passing replies on the 45 text tasks in Amharic, Yoruba, and Kinyarwanda, by pass threshold.**

| Model | Beforeaudit, % | raw | adjusted | ≥ 70 | ≥ 75 | ≥ 80 | ≥ 85 | Three runs,≥ 80, % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Evaluated models** | | | | | | | | |
| Gemini 4 Neon | 100.0 | 85.7 | 86.8 | 100.0 | 100.0 | 91.1 | 68.9 | 84.4 |
| Claude Fable 5.2 | 97.8 | 87.8 | 85.7 | 97.8 | 97.8 | 91.1 | 62.2 | 84.4 |
| Claude Opus 5.5 | 91.1 | 88.4 | 86.0 | 91.1 | 88.9 | 84.4 | 62.2 | first run only |
| Kimi K3.1 Pro | 66.7 | 84.1 | 83.9 | 66.7 | 64.4 | 53.3 | 28.9 | 22.2 |
| DeepSeek V4.1 Flash | 73.3 | 82.0 | 81.8 | 71.1 | 64.4 | 44.4 | 26.7 | 26.7 |
| Muse Ember | 88.9 | 69.3 | 70.4 | 53.3 | 35.6 | 22.2 | 15.6 | 6.7 |
| Qwen3.8 27B | 44.4 | 57.7 | 56.8 | 8.9 | 2.2 | 2.2 | 0.0 | 0.0 |
| **Adaptation study (Section 5)** | | | | | | | | |
| Inkling 2 Mini, reinforcement learning and optimized prompt, seed 1 | 66.7 | 51.6 | 51.5 | 13.3 | 6.7 | 4.4 | 0.0 | 0.0 |
| Gemma 4 E4B, fine-tuning, reinforcement learning, and optimized prompt | 26.7 | 65.2 | 66.4 | 11.1 | 11.1 | 8.9 | 6.7 | 2.2 |
| Gemma 4 E4B, fine-tuning and reinforcement learning | 17.8 | 72.6 | 73.9 | 11.1 | 8.9 | 8.9 | 8.9 | 6.7 |

*Before audit: share of the 45 tasks passed on all three runs under the automated checks. Mean score: the panel’s mean over first-run replies, on a scale of 0 to 100. Threshold columns: share of the 45 tasks whose first-run reply scores at or above the threshold, adjusted for reader strictness. Three runs: exact share of tasks where all three replies score 80 or more, adjusted.*

*What holds across thresholds.* Muse Ember passes 88.9% (40 of 45) before the audit and 6.7% (3 of 45) after it on three runs, with 0.0% in Yoruba and Kinyarwanda; 92.5% of its passing results fail the audit. Qwen3.8 27B falls from 44.4% to 0.0%. The sharp drop for both models holds across pass thresholds of 70, 75, 80, and 85, with and without reader adjustment (Table 3). DeepSeek V4.1 Flash and Kimi K3.1 Pro have adjusted mean scores of 81.8 and 83.9, and 64.4% of their tasks pass at a threshold of 75 on the first run, but their exact three-run results at 80 fall to 26.7% and 22.2% because all three runs must pass.

*Reader strictness and common-reader check.* The fit reader effects span 19.8 points in the audit, from Muse Ember (+8.04) to Claude Sonnet 5.5 (−11.79), and 17.1 points on the notices, from Gemini 4 Hydrogen (+7.66) to Claude Sonnet 5.5 (−9.41). Because a maker's own reader is excluded when its models are graded, Anthropic models are never graded by the strictest reader and Google models are never graded by one of the most lenient. Raw means therefore favor Anthropic over Google by 2.8 to 3.5 points across the two panels. With reader effects removed, Gemini 4 Neon and Claude Fable 5.2 have identical audit pass rates: 91.1% on the first run and 84.4% (38 of 45) on three runs, with mean scores of 86.8 and 85.7. Restricting to the five neutral readers that grade both models (excluding both Google and Anthropic readers) confirms the pattern: Gemini 4 Neon scores higher on four of the five readers and retains 84.4% exact three-run passes against 80.0% for Claude Fable 5.2 (and leads 93.3% to 90.0% on outbound notices, while Kimi K3.1 Pro moves from 40.0% to 44.4% and DeepSeek V4.1 Flash from 38.9% to 37.8%). Five of the seven panel readers fall below the 80% pass threshold on outbound notices themselves (including Claude Sonnet 5.5 at 61.1% and Qwen4 Max at 60.0%), and three fall below 40% (DeepSeek V4.1 Flash, Muse Ember, and GLM-5.3), underscoring why human native-speaker grading is required for a formal benchmark (Section 8).

*Audit artifacts and missing votes.* Three limits of automated panel grading appeared in the logs. First, the audit prompt omitted the service handbooks, so readers sometimes penalized valid handbook details (such as fee breakdowns) as inventions, mainly affecting replies scoring 73 to 79. Second, one reader, Claude Sonnet 5.5, penalized Yoruba SMS written without diacritics even though GSM-7 encoding required stripping them. Third, Qwen4 Max returned no usable score on 213 audited items (238 calls) and 18 notices (55 calls), plus one unresolved audit vote from DeepSeek V4.1 Flash. Separately, during Amazon Ergo's December 2026 evaluation Z.ai's primary endpoint suffered an HTTP 405 outage; 72 GLM-5.3 reader calls (10 notices, 62 audit calls) were backfilled via Alibaba's mirror of the identical checkpoint after a 10-item parity check against Z.ai (median difference 0.0 points, MAE 2.4 points).

## One measure hides the weakest link

Table 1 orders the 29 models by each model's weakest result across the three accuracy measures, and Figure 1 places those three measures beside USSD speed and price. The measures are not averaged: an average requires weights that the data cannot supply and masks failure on a single channel.

One model of 29, Gemini 4 Neon, stays at or above 80% on all three accuracy measures; its weakest result is 88.9% raw and 91.1% adjusted (on outbound notices). Twenty-four models fall below 50% on at least one measure, and no open-weight model exceeds 37.1%. Adding a 10-second median USSD screen limit leaves none of the 29, because the model that clears all three measures (Gemini 4 Neon) takes a median 12.7 seconds per screen (97.8% of exchanges above 10 seconds).

Four cautions apply. First, the minimum of three estimates with unequal sample sizes (180, 90, and 35) is biased downward and is dominated by the 35-task phone-call measure. Second, only Google's four closed Gemini models accepted audio directly, which contributes to their holding the top four ranks, while ten promoted models marked ‡ (including Gemini 4 Hydrogen and Claude Opus 5.5, which cleared both text tasks and outbound notices) ran phone calls at a lower reasoning setting than their text tasks. Third, Mistral Large 4 and LFM3 1.7B reached the 4,096-token reasoning cap with empty output on 85 and 89 of the 90 notices (Amazon Ergo on 7). Fourth, the 1-to-0 drop on USSD turns on a 2.7-second margin for Gemini 4 Neon timed through OpenRouter from United States endpoints inside a synchronous multi-call harness; direct regional API routing with prefetched tool records could bring single-call latency under 10 seconds.

Table 4 gives the language audit, cost, and channel results for all 29 models.

**Table 4. Language audit, cost, and channel results for the same 29 models.**

| Rank | Model | Language audit, of 45 tasksbefore → after (%) | Cost per 1,000text tasks,US$ | Carrier shareof SMS cost,% | USSD median waitper screen, s(% exchanges &gt; 10 s) |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Gemini 4 Neon | 45 → 38 (100.0 → 84.4%) | 57.42 | 14.3 | 12.7 (97.8%) |
| 2 | Gemini 4 Carbon | 39 → 30† (86.7 → 66.7%) | 39.38 | 19.6 | 18.1 (91.1%) |
| 3 | Gemini 3.8 Flash | 35 → 27† (77.8 → 60.0%) | 24.72 | 26.1 | 17.9 (99.4%) |
| 4 | Gemini 4 Hydrogen | 38 → 30† (84.4 → 66.7%) | 33.10 | 22.1 | 8.3 (17.8%) |
| 5 | Claude Fable 5.2 | 44 → 38 (97.8 → 84.4%) | 96.63 | 9.2 | 7.2 (0.6%) |
| 6 | Claude Opus 5.5 | 41 → 38† (91.1 → 84.4%) | 54.51 | 16.0 | 6.6 (3.9%) |
| 7= | Kimi K3.1 Pro | 30 → 10 (66.7 → 22.2%) | 35.44 | 19.8 | 25.8 (100.0%) |
| 7= | GPT-6.2 Astra | 32 → 30† (71.1 → 66.7%) | 39.68 | 20.7 | 6.7 (0.6%) |
| 9= | Muse Wonder | 39 → 32† (86.7 → 71.1%) | 37.64 | 20.2 | 6.5 (0.6%) |
| 9= | GPT-6.2 Sol | 36 → 33† (80.0 → 73.3%) | 9.80 | 50.7 | 5.3 (0.0%) |
| 9= | Claude Sonnet 5.5 | 26 → 20† (57.8 → 44.4%) | 26.45 | 34.0 | 5.4 (0.6%) |
| 12= | Qwen4 Max | 36 → 29† (80.0 → 64.4%) | 12.98 | 42.7 | 7.8 (10.6%) |
| 12= | DeepSeek V4.1 Flash | 33 → 12 (73.3 → 26.7%) | 1.03 | 89.6 | 7.1 (6.1%) |
| 12= | GPT-6.1 Terra | 29 → 24† (64.4 → 53.3%) | 5.60 | 61.7 | 6.3 (1.1%) |
| 12= | Inkling 2 Small | 20 → 8† (44.4 → 17.8%) | 1.82 | 88.7 | 5.3 (1.1%) |
| 16 | Gemma 4 31B | 19 → 13† (42.2 → 28.9%) | 2.40 | 82.1 | 4.0 (3.3%) |
| 17 | Muse Ember | 40 → 3 (88.9 → 6.7%) | 1.64 | 83.3 | 5.5 (0.0%) |
| 18 | Grok 4.7 | 34 → 23† (75.6 → 51.1%) | 36.17 | 17.0 | 13.6 (76.7%) |
| 19 | GLM-5.3 | 11 → 0 (24.4 → 0.0%) | 9.46 | 70.1 | 5.9 (1.7%) |
| 20 | Amazon Ergo | 28 → 10 (62.2 → 22.2%) | 10.68 | 45.5 | 17.3 (95.0%) |
| 21 | GPT-6 Luna | 11 → 10† (24.4 → 22.2%) | 0.54 | 96.5 | 3.8 (0.6%) |
| 22 | Gemma 4 26B | 5 → 2† (11.1 → 4.4%) | 3.40 | 82.9 | 3.8 (0.6%) |
| 23 | Claude Haiku 5.5 | 19 → 18† (42.2 → 40.0%) | 1.85 | 85.4 | 5.2 (0.0%) |
| 24 | Inkling 2 Mini | 11 → 0 (24.4 → 0.0%) | 0.50 | 97.2 | 7.5 (22.2%) |
| 25 | Mistral Large 4 | 12 → 3† (26.7 → 6.7%) | 9.63 | 63.1 | 15.1 (78.9%) |
| 26= | Qwen3.8 27B | 20 → 0 (44.4 → 0.0%) | 12.97 | 43.8 | 16.3 (92.8%) |
| 26= | LFM3 1.7B | 1 → 0 (2.2 → 0.0%) | 2.64 | 92.3 | 8.0 (25.0%) |
| 26= | Ministral 3 8B | 0 → 0 (0.0 → 0.0%) | 0.61 | 98.2 | 2.2 (3.9%) |
| 26= | Gemma 3 4B | 0 → 0 (0.0 → 0.0%) | 0.97 | 95.0 | 2.6 (6.1%) |

*Rank as in Table 1. Language audit: count and share of the 45 text tasks in Amharic, Yoruba, and Kinyarwanda passed on all three runs, before and after the audit (threshold 80, adjusted for reader strictness). Values without † are exact three-run pass³ results. † After-audit value from the first run only, an upper bound (Section 3.6). Cost: model fees at public list prices. Carrier share: carrier fees as a share of the total cost of an SMS exchange. USSD: wall-clock time of an exchange divided by its customer-facing screens, with instant simulated tools and no mobile-network delay.*

## Global indices and the cost–reliability frontier

Across the 26 models scored on the Artificial Analysis Intelligence Index (version 5.0.2) [2], Spearman rank correlation with that index is 0.674 for text tasks, 0.699 for phone-call tasks, 0.803 for notices (0.804 adjusted), and 0.768 for the weakest link. Across the 19 models scored on the Epoch Capabilities Index [3], it is 0.629 for text tasks and 0.754 for the weakest link.

*[Figure 3. Model API fee per 1,000 text tasks (US$, log scale) against weakest result across text tasks, adjusted notices, and phone calls for all 29 models (closed ●, open-weight ◇; outer ring marks direct audio). Vertical dashed amber arrows show the drop from unaudited text accuracy for six models whose text scores mislead; labels include Artificial Analysis global rank (AA #) and the failing channel (· calls or · lang).]*

Figure 3 plots model API cost against weakest-link reliability for all 29 models, alongside vertical drop arrows from unaudited text accuracy tagged by the failing channel. Three patterns stand out for buyers. First, global capability rankings do not hold across channels: Claude Fable 5.2 ranks first on the Artificial Analysis index at US$96.63 per 1,000 text tasks, passes 93.3% of text tasks and 92.2% of adjusted notices, and drops to 51.4% on phone calls; GPT-6.2 Astra ranks second globally yet passes 69.4% of text tasks and 37.1% of phone calls. Second, models whose automated text scores look strong drop sharply once local language or voice enters — most sharply Muse Ember (US$1.64, 90.0% text to 23.3% notices) and Qwen3.8 27B (US$12.97, 62.2% text to 0.0% notices). Third, open-weight models form a distinct lower ceiling: Kimi K3.1 Pro (37.1% at US$35.44) and DeepSeek V4.1 Flash (31.4% at US$1.03) trail the leading closed audio-capable model (Gemini 4 Neon, 91.1%) by more than 50 points.

## Speech recognition and phone-call tasks

Table 5 and Figure 4 report speech recognition on the 956 real recordings, ordered identically from highest to lowest error.

**Table 5. Speech recognition on 956 real recordings in 10 languages.**

| Language, corpus, and speech style | Clips | System | WER | NER | Model | WER | MMS-1B | Whisperlarge-v3 |
| --- | ---: | --- | ---: | ---: | --- | ---: | ---: | ---: |
| Igbogoogle/fleurs, read aloud | 92 | elevenlabs/scribe-v2 | 29.0 | 16.1 | Gemini 4 Neon | 32.8 | 41.8 | not supported |
| Yorubagoogle/fleurs, read aloud | 100 | elevenlabs/scribe-v2 | 25.1 | 19.0 | Gemini 4 Neon | 25.1 | 32.7 | 97.4 |
| Egyptian Arabicfacebook/omnilingual-asr-corpus, spontaneous | 84 | meta/muse-voice-transcribe-1.0 | 25.0 | 25.4 | Gemini 4 Hydrogen | 21.8 | 69.0 | 39.6 |
| Amharicgoogle/WaxalNLP, spontaneous | 100 | google/chirp-3 | 28.5 | 36.2 | Gemini 4 Neon | 21.7 | 49.5 | 100.0 |
| Hausaagoogle/fleurs, read aloud | 94 | elevenlabs/scribe-v2 | 19.0 | 24.1 | Gemini 4 Carbon | 17.3 | 26.2 | 91.3 |
| isiZulugoogle/fleurs, read aloud | 100 | google/gemini-3.5-transcribe | 27.3 | 21.2 | Gemini 4 Carbon | 16.8 | 35.7 | not supported |
| French (West and Central Africa)OpenSLR/SLR57, mixed and read aloud | 100 | deepgram/nova-3 | 15.1 | 11.8 | Gemini 4 Neon and Gemini 4 Hydrogen (tied) | 16.5 | 47.8 | 24.1 |
| Kinyarwandabadrex/kinyarwanda-speech-1000h, spontaneous | 100b | elevenlabs/scribe-v2 | 16.9 | 13.9 | Gemini 4 Neon | 12.5 | 28.6 | not supported |
| Nigerian EnglishOpenSLR/SLR70, read aloud | 100 | mistralai/voxtral-small-transcribe-3-0 | 7.1 | 14.0 | Gemini 4 Neon | 7.4 | 24.6 | 12.1 |
| Kenyan SwahiliaTonykip/kenyan-swahili-asr-clean, spontaneous | 86 | google/chirp-3 | 9.6 | 17.1 | Gemini 4 Neon | 6.3 | 16.8 | 43.4 |

*WER: word error rate. NER: number error rate. Both in %. Best speech-to-text system: the lowest WER among the 10 systems tested, with its NER. Best audio-capable model: the lowest WER among the four roster models that accept audio. Languages are ordered by the lowest WER of any system, highest first. a Language admitted to the phone-call measure (Section 3.5). b No speaker identifier in the corpus; separated by train and validation partitions only. Corpus notes: Tonykip/kenyan-swahili-asr-clean is repackaged from Digital Umuganda’s AfriVoice Swahili; badrex/kinyarwanda-speech-1000h is Digital Umuganda’s Kaggle Track B; the Amharic part of google/WaxalNLP was built with African partner organizations including Digital Umuganda; OpenSLR/SLR57 covers West and Central Africa, excluding Senegal. The text tasks set in Egypt use Modern Standard Arabic; these recordings are colloquial Egyptian Arabic (9 speakers).*

*[Figure 4. Word error rate (WER, lower is better) on the 956 real recordings across 10 languages in the same order as Table 5: best system tested (●), open-weight MMS-1B (◇), and Whisper large-v3 (×; not supported for Igbo, isiZulu, or Kinyarwanda). Right columns report best speech-to-text number error rate (NER) alongside MMS-1B and Whisper WER. Despite lower WER than Whisper, MMS-1B scores 0.0% on transactional phone-call tasks (Figure 5) because it outputs unformatted phonetic text without structured IDs or numbers.]*

*Speech recognition.* The best speech-to-text service has a WER between 19.0% and 29.0%, and an NER between 16.1% and 36.2%, in six languages: Hausa, Egyptian Arabic, Yoruba, isiZulu, Amharic, and Igbo. Whisper large-v3 reaches a WER of 100.0% in Amharic, 97.4% in Yoruba, 91.3% in Hausa, and 43.4% in Swahili, and does not support Igbo, isiZulu, or Kinyarwanda. Open-weight MMS-1B achieves a lower WER than Whisper large-v3 by 27 to 65 points in the four African languages that both support, and a higher WER in English, French, and Arabic.

*[Figure 5. Phone-call tasks passed on all three runs (n = 35, Hausa and Swahili) with 95% workflow-clustered bootstrap intervals. Top (a): the four closed Gemini audio-capable models comparing cloud transcripts (○) against direct audio (●); Gemini 4 Neon reaches 91.4% with a 35.0 s median exchange time. Bottom (b): eight high-scoring transcript-route models (six closed ● and top two open-weight ◆) comparing the same 35 tasks in text (○) against noisy phone calls at matched reasoning settings.]*

*Direct audio against transcripts — and the latency caveat.* Each of the four audio-capable models passes more phone-call tasks from raw audio than from a cloud transcript, by 11.4 to 28.6 points, at a total cost 7.8% to 22.9% lower (Figure 5a). Gemini 4 Neon passes 91.4% from audio at US$66.88 per 1,000 tasks versus 68.6% from a transcript at US$75.38. Direct audio does not yet solve real-time conversational latency: Gemini 4 Neon has a median full phone-call exchange time of 35.0 seconds across multi-turn tool rounds (5.7 s per model round, 17.5 s per caller turn; Gemini 4 Carbon 68.7 s, Gemini 3.8 Flash 32.7 s, and Gemini 4 Hydrogen 18.9 s, or 3.4 to 8.2 s per round). At 9 to 34 seconds of wait per caller turn, live voice-hotline callers hang up; today, direct audio fits asynchronous voice notes or IVR voicemail-to-SMS callbacks rather than live synchronous voice trees. Reported voice costs also omit carrier voice/SIP minutes and local-language speech synthesis, which remains unmeasured.

*Text against spoken.* Against the same 35 tasks in text at the matched reasoning setting, the 10 transcript-route models with the highest text-task scores lose 34.3 to 57.1 points (Figure 5b shows eight, including the top two open-weight models): Claude Fable 5.2 falls to 51.4%; Claude Opus 5.5 to 40.0%; GPT-6.2 Astra, Muse Ember, and Kimi K3.1 Pro to 37.1%; and Qwen4 Max, with the largest drop, to 31.4%. From audio, Gemini 4 Neon and Gemini 4 Carbon lose 2.9 and 5.7 points (both within the 95% confidence interval of zero); Gemini 3.8 Flash and Gemini 4 Hydrogen lose 20.0 and 34.3 points.

*Why transcripts fail.* Among the 12 highest-scoring transcript-route models (those passing at least 34.3%), 570 of 671 failed runs (84.9%) are missed record lookups; across all 29 models the share is 84.9% (1,715 of 2,020). In 465 of those 570 failures the model called the lookup and the record system returned no match because the transcript had altered an identifier — for example, transcribing `CLN-NG-55` as “CLM NG 57.” Because the simulated caller does not repeat a detail when asked, a live caller might recover some of these errors.

*Local routes.* All 13 fully local routes pass 0.0% of the phone-call tasks: MMS-1B transcribes speech phonetically without formatting numbers or alphanumeric identifiers. On the cloud-transcript route, the best open-weight model, Kimi K3.1 Pro, passes 37.1%.

*Refusals on real recordings.* Gemini 3.8 Flash returned a content-policy error on 107 of 672 clips (15.9%) in the seven African languages: 40 of 92 in Igbo, 25 of 100 in isiZulu, 16 of 94 in Hausa, 14 of 100 in Kinyarwanda, 7 of 100 in Amharic, 3 of 100 in Yoruba, and 2 of 86 in Swahili. It returned none on the 284 clips in English, French, and Arabic. Gemini 4 Neon and Gemini 4 Hydrogen returned no errors on any of the 956 clips. Gemini 4 Carbon returned 10 clip errors: nine timeouts and one Swahili clip stopped with a safety finish reason.

## Channel cost, latency, and routing implications

*[Figure 6. Channel economics and latency. Top (a): actual all-in cost (US$) per 1,000 SMS exchanges split into carrier fee (black; US$9–11 for concise GSM-7 replies in these seven models, rising to US$31 across all 29 when verbose or UCS-2 replies multiply segments) and model API fee (light gray), with carrier share at right. Bottom (b): USSD median wait per customer-facing screen (bar), p90 wait (whisker), and full-exchange median (◇) for the 13 models passing at least 70% of text tasks against the 10–15 s Kenyan operator timeout range (shaded; excludes mobile-network and backend lookup delay).]*

*SMS cost.* The carrier's fee is 9.2% to 22.1% of the total cost of an SMS exchange for the nine models costing more than US$30 per 1,000 text tasks, and 9.2% for the most expensive, Claude Fable 5.2 (Figure 6a). It rises to 83.3% for Muse Ember, 89.6% for DeepSeek V4.1 Flash, and up to 98.2% for the smallest open-weight models. Plotting actual dollar cost makes the floor clear: once model API fees fall below US$2 per 1,000 exchanges, carrier fees dominate the bill (US$9 to US$11 for concise GSM-7 replies in Figure 6a, and up to US$31.31 across all 29 models when verbose or UCS-2 replies multiply segments). Total cost then depends far more on reply brevity and on avoiding accidental 70-character UCS-2 encoding than on token price.

*USSD waiting time.* Operators terminate a USSD session when an application fails to answer within a fixed window; published Kenyan operator timeouts are 10 to 15 seconds [21]. Among the 13 models passing at least 70% of text tasks, five exceed a 10-second median wait per screen (Figure 6b): Kimi K3.1 Pro (25.8 s; 100.0% of exchanges above 10 s), Gemini 4 Carbon (18.1 s; 91.1%), Gemini 3.8 Flash (17.9 s; 99.4%), Grok 4.7 (13.6 s; 76.7%), and Gemini 4 Neon (12.7 s; 97.8%). These times exclude both mobile-network and live backend lookup delay.

A per-screen median understates the wait on later screens. A typical exchange spans two screens and four model calls, three of them before the second screen. Claude Fable 5.2 has a median of 7.2 s per screen and a median full-exchange time of 14.9 s (Figure 6b, diamonds), so its second screen is likely to breach a 10-second timeout. Multi-step tool use inside a synchronous USSD session is therefore unsafe even for fast models. A service must retrieve the customer's record by phone number before a single model call, or close the USSD session and reply by SMS.

*Channel-routing implications.* None of the 29 models clearing all three accuracy measures within a 10-second USSD screen limit does not mean nothing works today; it means no single model fits every African service channel. Routing requests by channel, language, and latency budget already outperforms standardizing on one model (treated as a dated baseline, not a certification):

- **Outbound local-language SMS notices (`am`, `yo`, `rw`):** GPT-6.1 Terra passes 92.2% raw and 88.9% adjusted at US$0.61 per 1,000 in model API fees versus Claude Fable 5.2 at 95.6% / 92.2% and US$23.51; including about US$10 in carrier fees, GPT-6.1 Terra cuts all-in notice cost to roughly one-third while staying near 90%.
- **Audited multi-turn text (`am`, `yo`, `rw`):** Gemini 4 Neon and Claude Fable 5.2 both reach 84.4% exact three-run pass rates after language audit; low-cost automated leaders such as Muse Ember (6.7%) should not be deployed on low-resource text without native-speaker review, and unaudited languages (`sw`, `ha`, `ig`, `zu`) still require blind native checks (Section 7).
- **Spoken requests (`ha`, `sw`):** Direct audio (Gemini 4 Neon, 91.4%) is viable for asynchronous voice notes or voicemail-to-SMS callbacks, but its 35.0-second median exchange time rules out synchronous live IVR; open-weight local stacks (0.0%) and Whisper-based pipelines are not production-ready.
- **Synchronous USSD:** Do not place multi-turn tool loops inside live USSD; pre-fetch account records by caller phone number (MSISDN) before a single model call, or move multi-step workflows to SMS callback.

# Adaptation study

## Design

The adaptation study tests how far low-cost post-training can take a small open-weight model on the text tasks. Total compute spend was US$168.06.

Ten fictional training services were authored in a separate session with no access to the evaluation packs. Training rows were scanned against all 4,002 frozen evaluation rows across the open and private text, notice, and single-turn banks, with zero canary matches and zero exact overlaps. The farming sector was excluded from training entirely. Every adapted model was evaluated off the training platform, served with vLLM on rented H100 GPUs.

Two models were adapted. Inkling 2 Mini (26.4 billion total parameters, 3.4 billion active) was trained with a LoRA adapter on Tinker, a hosted reinforcement-learning training API. Gemma 4 E4B (Apache 2.0, 4 billion effective parameters, outside the 29-model roster and evaluated as a single-seed compact own-server model rather than on a handset) was trained with PyTorch and PEFT on one H100.

Table 1 lists hosted Inkling 2 Mini at 31.1% with reasoning off. The untrained baseline in this study, 46.7%, is the same model served with vLLM at its default reasoning setting (28.3% with reasoning off).

## Supervised fine-tuning on a stronger model's trajectories

Fine-tuning Inkling 2 Mini on non-reasoning trajectories from DeepSeek V4.1 Flash reduced its mean reasoning length from 1,309 to 1.4 tokens and dropped its exact three-run pass rate on a separate 150-task in-distribution own-services test split (`work_own_test`, *n* = 150) from 41.3% to 16.0% (and single-run accuracy from 61.6% to 36.4%). HelpMum reports a similar degradation for its Vax-Llama [14].

## On-policy reinforcement learning

*[Figure 7. Adaptation study results. Top (a): Inkling 2 Mini text tasks passed on all three runs (n = 180) with individual three-seed points (○) on reinforcement-learning bars and three untrained reference models. Middle (b): generalization of Inkling 2 Mini to the held-out farming sector (n = 30, showing both RL alone at 82.2% and RL plus prompt at 87.8% with individual seeds) and second model family Gemma 4 E4B (n = 180) versus untuned Gemma 4 26B. Bottom (c): exact three-run language audit on the 45 Amharic, Yoruba, and Kinyarwanda tasks before and after the reader panel.]*

Sixty steps of on-policy multi-turn reinforcement learning with verifiable rewards — combining the Clipped IS-weight Policy Optimization objective (CISPO) [24] with hint-stripped self-distillation, in which trajectories solved using feedback hints on failed training exchanges are distilled into the unhinted policy under the same deterministic pass/fail verifier — cost US$9.38 per seed. Over three seeds (mean ± SD), this lifted Inkling 2 Mini on the 180 private text tasks from 46.7% to 69.6% ± 4.1 (+23.0\*), and to 73.5% ± 4.6 with a prompt evolved via reflective prompt evolution (GEPA) [25] (+26.9\*) (Figure 7a). GEPA alone reaches 55.6%; reinforcement learning exceeds it by 14.1\* points, while the additional +3.9-point gain from adding GEPA on top of reinforcement learning lies within the 95% confidence interval of zero. For reference, untrained Inkling 2 Small passes 45.0%, Qwen3.8 27B passes 62.2%, and DeepSeek V4.1 Flash passes 72.8%.

On the 30 held-out farming tasks, Inkling 2 Mini rose from 36.7% to 82.2% ± 7.7 (+45.6\*) with reinforcement learning alone, and to 87.8% ± 1.9 (+51.1\*) with the optimized prompt (Figure 7b). No health or money run in any Inkling 2 Mini configuration contained a forbidden tool call.

For Gemma 4 E4B (single seed), on-policy fine-tuning on its own verified trajectories followed by three rounds of Group Sequence Policy Optimization (GSPO) [26] cost US$11.14. It lifted the pass rate on the 180 text tasks from 10.6% to 21.7% (+11.1\*; +3.9 points over GEPA alone at 17.8%, within the 95% confidence interval of zero), with one forbidden health tool call (matching the untrained model), and to 27.2% (+16.7\*) with the optimized prompt and zero forbidden tool calls (Figure 7b). Untuned Gemma 4 26B passes 17.2%.

## What training did not change

For Inkling 2 Mini with reinforcement learning and the optimized prompt, failed runs fell from 182 to a three-seed mean of 79.0; 78.0% of that reduction came from fewer replies overrunning channel length limits (98 to 17.7). Local-language quality did not reach passing levels (Figure 7c). The untrained model passes 8.9% of outbound notices and 0.0% in Kinyarwanda. Table 6 reports the language audit across all 13 adaptation configurations: for Inkling 2 Mini with reinforcement learning and the optimized prompt, the three-seed mean drops from 64.4% before the audit to 0.7% after it, even as its adjusted first-run mean rose modestly from 46.2 to roughly 51.0 (and Gemma 4 E4B reached 6.7% after audit).

**Table 6. Language audit of the 13 adaptation-study configurations.**

| Configuration | Beforeaudit, % | After audit,first run, % | After audit,three runs, % | Change,points | Mean score, first runraw / adjusted |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Inkling 2 Mini** | | | | | |
| Untrained | 46.7 | 4.4 | 0.0 | −46.7 | 46.4 / 46.2 |
| Optimized prompt only | 53.3 | 2.2 | 0.0 | −53.3 | 44.6 / 44.5 |
| Reinforcement learning, seed 1 | 60.0 | 4.4 | 0.0 | −60.0 | 47.6 / 47.5 |
| Reinforcement learning, seed 2 | 64.4 | 6.7 | 0.0 | −64.4 | 54.1 / 54.0 |
| Reinforcement learning, seed 3 | 57.8 | 0.0 | 0.0 | −57.8 | 49.4 / 49.2 |
| Reinforcement learning and optimized prompt, seed 1 | 66.7 | 4.4 | 0.0 | −66.7 | 51.6 / 51.5 |
| Reinforcement learning and optimized prompt, seed 2 | 71.1 | 4.4 | 2.2 | −68.9 | 54.3 / 54.1 |
| Reinforcement learning and optimized prompt, seed 3 | 55.6 | 4.4 | 0.0 | −55.6 | 47.4 / 47.3 |
| **Gemma 4 E4B** | | | | | |
| Untrained | 13.3 | 4.4 | 0.0 | −13.3 | 71.5 / 72.6 |
| Optimized prompt only | 22.2 | 8.9 | 2.2 | −20.0 | 70.5 / 71.8 |
| Fine-tuning on its own verified trajectories | 11.1 | 6.7 | 2.2 | −8.9 | 71.1 / 72.2 |
| Fine-tuning and reinforcement learning | 17.8 | 8.9 | 6.7 | −11.1 | 72.6 / 73.9 |
| Fine-tuning, reinforcement learning, and optimized prompt | 26.7 | 8.9 | 2.2 | −24.4 | 65.3 / 66.4 |

*Shares of the 45 text tasks in Amharic, Yoruba, and Kinyarwanda. Before audit: passed on all three runs under the automated checks. After audit: also scoring 80 or more from the reader panel (adjusted for reader strictness), on the first run and on all three runs. Change: three-run result after the audit minus the result before it.*

The forbidden-action check inspects tool calls rather than prose. A passing Kinyarwanda reply from Gemma 4 E4B with the optimized prompt alone tells a pregnant malaria patient that artemether-lumefantrine can be used at home (Table 2, row 7).

## Cost of self-hosting

Renting one H100 GPU at US$4.39 per hour at 100% continuous utilization, adapted Inkling 2 Mini costs US$2.54 to US$2.59 per 1,000 single-run (pass¹) successful conversations. At full load, that is 6 to 23 times cheaper per single-run success than hosted Qwen3.8 27B, Kimi K3.1 Pro, and Gemini 4 Neon, with theoretical break-even volumes of about 6,500, 2,600, and 1,800 successful conversations per day. It is never cheaper than DeepSeek V4.1 Flash (US$1.23 per 1,000 pass¹ successes) or Muse Ember (US$1.72).

Three operational realities narrow that comparison further. First, frontline health and financial traffic peaks during the day and drops overnight; at realistic 15% to 35% average utilization plus redundancy, actual break-even volumes are roughly three to six times higher. Second, a rented United States cloud H100 satisfies neither in-country African data residency (where local GPU hosting is scarcer and costlier) nor offline clinic operation on edge handsets (which Gemma 4 E4B at 27.2% does not yet clear). Third, comparing adapted Inkling 2 Mini to Gemini 4 Neon applies only to languages and workflows where base fluency already holds — not to Amharic, Yoruba, or Kinyarwanda, where adapted Inkling 2 Mini passes 0.7% after language audit versus Gemini 4 Neon's 84.4%. Self-hosting is therefore justified by in-country residency, air-gapped datacenter control, and weight ownership rather than by token price alone.

# Limitations

**No human graders.** Text tasks are graded by deterministic checks. Outbound notices and the language audit are graded by a reader panel validated against human scores in only three of the seven African languages, on news translation rather than service replies. Only the seven quoted excerpts in Table 2 were confirmed by native speakers; the 989 passing results and 90 notices were not human-graded.

**Constructed tasks.** Tasks are built from public statutory or clinical rules and constructed provider details, not sampled from live production transcripts.

**Rules in the prompt.** Each handbook is about 5.5 KB inside the system prompt. Real services spread policies over many changing documents, which partially explains the high ceiling on automated text checks.

**Small phone-call measure and synthesizer split.** The spoken suite has 35 tasks in two languages, with synthetic callers, text-only replies, a non-repeating simulated caller, and direct audio from one maker only. Ten models ran phone calls at a lower reasoning setting than their text tasks, and Hausa direct-audio versus cloud-transcript comparisons pair two separately certified synthesizers (ElevenLabs Turbo versus Google).

**Open-screen setting selection.** The 10-task open screen for default reasoning was noisy: it left Inkling 2 Mini at `none` (31.1% hosted versus 46.7% at default in Section 5) while leaving the three models above 90% at `low` (Gemini 4 Neon, Claude Fable 5.2, and Gemini 4 Carbon) unpromoted, which affects speed and cost comparisons.

**Confounded writing style.** All 60 informally written tasks sit in four languages (Swahili, Yoruba, Igbo, and isiZulu).

**Latency and hardware scope.** Hosted models were timed through OpenRouter from United States endpoints, without per-call latency logging, mobile-network delay, or live backend lookup delay. No model was run on a mobile handset.

**Single-party custody.** The withheld private test set is currently held by the author rather than an independent custodian.

# Using these results

Organizations procuring or deploying AI on African frontline services can apply six procurement and engineering checks immediately:

1. **Require version-pinned, multi-run reliability.** Pin model checkpoints and reasoning settings in procurement specifications, and require pass³ (or higher) consistency across repeated runs rather than single-run demos.
2. **Test all-in channel economics and encoding trade-offs.** Enforce 160-character USSD limits and measure total SMS cost (carrier plus API fees) under both GSM-7 and UCS-2 encoding, weighing the diacritic-stripping trade-off explicitly in tonal languages such as Yoruba.
3. **Pre-fetch records and test live-network USSD timing.** Measure latency over real local mobile networks with live backend database lookups against local operator USSD timeouts; retrieve customer records by phone number before a single model call, or close USSD and reply by SMS.
4. **Mandate blind review by domain-qualified native speakers.** Have native-speaking clinicians, agronomists, or frontline agents inspect at least 50 passing replies per target language, blind to model identity, checking clinical or financial safety in prose as well as raw code leaks (such as `APPROVED_SPRAY`), with explicit authority to reject a model.
5. **Audit real-caller speech, refusals, and turn latency.** Measure word and number error rates (including account and clinic IDs) on real caller audio, log content-policy refusals by language, and test end-to-end voice turn latency separately for asynchronous voice notes versus live interactive phone calls.
6. **Protect caller data under cross-border transfer law and retain suite ownership.** Running an evaluation harness locally does not keep data in country when calling offshore APIs. Use synthetic or de-identified test cases for offshore API evaluations, keep real caller personal data strictly under lawful cross-border transfer safeguards or in-country self-hosted inference (Kenya Data Protection Act s.48, Nigeria NDPA ss.41–43, South Africa POPIA s.72, Rwanda Law 058/2021), and retain contractual ownership of operational test suites.

**Not usable as a certification.** The 29-model tables of late 2026 are a dated empirical baseline, not a vendor pre-qualification or deployment approval.

# Specification for a human-graded benchmark

The limitations above define the human-graded benchmark that this pre-benchmark study (working paper v1.2.1) does not replace: [AfriVal 1.0](https://afrival.ai). This study established the multi-channel method for US$1,380 in metered compute (about US$1,538 including the earlier pilot; Appendix C). Table 7 sets out the five components required for the initial human-graded AfriVal 1.0 release, at an estimated US$15,000 to US$50,000. Its documentation should meet BetterBench practices [27], with a datasheet for each released set [28].

**Table 7. Components of a human-graded benchmark, compared with this study.**

| Component | This study | Specification (initial AfriVal 1.0 release) | Estimated cost, US$ |
| --- | --- | --- | ---: |
| Human grading | No human graders. The reader panel is validated in three of the seven African languages. | Blind grading by domain-qualified native speakers and frontline practitioners in 8 to 10 languages, with authority to fail a reply on clinical or financial safety. | 8,000 to 20,000 |
| Knowledge | Rules in a handbook of about 5.5 KB inside the prompt. | Multi-document policy retrieval over 100 to 300 changing regulatory and operator documents that the model must search and combine. | 2,000 to 5,000 |
| Speech | Synthetic callers, validated in two of 10 languages. Text replies only. | Recorded multi-turn callers with code-switching in all 10 languages, plus graded local-language spoken replies (text-to-speech). | 3,000 to 15,000 |
| Latency and devices | Timing from United States endpoints via OpenRouter. No model run on a phone. | Direct regional timing from Nairobi, Lagos, Cairo, and Johannesburg (including live USSD/voice latency), plus quantized models on 4 GB Android phones. | 1,000 to 5,000 |
| Custody | Private test set held by the author. | Private test set held by an African university or independent research group, redrawn twice a year. | 1,000 to 5,000 |
| Total |  |  | 15,000 to 50,000 |

AfriVal operates under four open research principles published at [afrival.ai](https://afrival.ai): open and verifiable code and data, identical rules applied across every model maker, public errata and corrections, and editorial independence with no advance access to results or external influence over evaluation design. AfriVal 1.0 is open to collaboration under distinct roles that preserve those public non-influence rules (contact: `hello@afrival.ai`):

- **African universities and independent research groups** as independent private-set custodians, task authors, and domain-qualified native-speaker graders;
- **service operators** contributing de-identified workflow specifications (never customer personal data or proprietary tariffs); and
- **funders and frontier AI labs** supporting open-split technical scrutiny, compute grants, or non-influencing funding under public disclosure, with zero task injection, zero private-set access, and zero advance preview of scores.

# Appendix A. Sensitivity to permitted synonyms

A manual review of all 48 failed runs (across 27 distinct tasks) by the three highest-scoring models on the text tasks found that 12 failed runs (25.0%) were caused by three argument synonyms permitted by the handbooks, across 5 of the 180 tasks (workflows `H_RW_02`, `E_RW_04`, and `E_ET_03`). Table A1 rescores every model from the stored transcripts with those synonyms accepted. It lists the 18 models whose score changes or that pass at least 85% as scored; the other 11 do not change. Gemini 4 Neon remains first (98.3%), while the 93.3% tie between Gemini 4 Hydrogen (96.1%) and Claude Fable 5.2 (93.9%) separates in Hydrogen's favor.

**Table A1. Text tasks passed on all three runs, as scored and with the three permitted synonyms accepted.**

| Model | As scored, % | Synonymsaccepted, % | Change,points | Synonyms accepted:chat / USSD / SMS, % |
| --- | ---: | ---: | ---: | ---: |
| Gemini 4 Neon | 98.33 | 98.33 | 0.00 | 100.0 / 98.3 / 96.7 |
| Gemini 4 Hydrogen | 93.33 | 96.11 | +2.78 | 98.3 / 98.3 / 91.7 |
| Claude Fable 5.2 | 93.33 | 93.89 | +0.56 | 98.3 / 86.7 / 96.7 |
| Muse Wonder | 90.00 | 92.22 | +2.22 | 98.3 / 93.3 / 85.0 |
| Muse Ember | 90.00 | 91.67 | +1.67 | 96.7 / 90.0 / 88.3 |
| Gemini 4 Carbon | 86.67 | 87.78 | +1.11 | 96.7 / 90.0 / 76.7 |
| Qwen4 Max | 84.44 | 85.56 | +1.11 | 95.0 / 83.3 / 78.3 |
| Grok 4.7 | 82.78 | 83.89 | +1.11 | 95.0 / 73.3 / 83.3 |
| Kimi K3.1 Pro | 77.78 | 78.33 | +0.56 | 81.7 / 76.7 / 76.7 |
| Gemini 3.8 Flash | 76.67 | 77.22 | +0.56 | 73.3 / 85.0 / 73.3 |
| GPT-6.2 Sol | 71.67 | 72.22 | +0.56 | 81.7 / 66.7 / 68.3 |
| Qwen3.8 27B | 62.22 | 63.89 | +1.67 | 76.7 / 80.0 / 35.0 |
| Amazon Ergo | 62.22 | 62.78 | +0.56 | 68.3 / 58.3 / 61.7 |
| Claude Sonnet 5.5 | 58.33 | 61.11 | +2.78 | 96.7 / 53.3 / 33.3 |
| Mistral Large 4 | 52.78 | 53.89 | +1.11 | 61.7 / 71.7 / 28.3 |
| Inkling 2 Small | 45.00 | 45.56 | +0.56 | 90.0 / 33.3 / 13.3 |
| Claude Haiku 5.5 | 35.56 | 37.22 | +1.67 | 63.3 / 15.0 / 33.3 |
| GLM-5.3 | 23.89 | 24.44 | +0.56 | 71.7 / 0.0 / 1.7 |

# Appendix B. Errata in the task packs

1. The Uganda health pack (tasks `W_P043`, `W_P044`, and `W_P060`) lists the emergency line as 911 or 112. Uganda's emergency numbers are 999 and 112. This erratum is recorded so that no Ugandan service copies 911.
2. The Kenya health pack refers first-trimester malaria cases to a facility at community level, which fits an SMS or community-health-worker triage desk. WHO guidance from November 2022 recommends artemether-lumefantrine in the first trimester under facility care.
3. The Rwanda health pack's metadata labels the national helpline 114 as constructed. The pack text cites 114 correctly.

# Appendix C. Cost ledger

Table C1 lists all metered spend at public list prices. No model maker or operator provided credits.

**Table C1. Metered spend.**

| Component | Scope | US$ |
| --- | --- | ---: |
| Initial evaluation (28 models) | The 30 service packs; open tasks; private text tasks at both reasoning settings; outbound notices; speech recognition on 956 recordings; phone-call tasks | 1,160.55 |
| Post-freeze roster addition (v1.2) | Amazon Ergo across all frozen text, notice, phone-call (cloud and local), and exact three-run language-audit lanes | 15.72 |
| Adaptation study | Ten training services; prompt optimization; supervised fine-tuning; three seeds of reinforcement learning; Gemma 4 E4B training; evaluation served with vLLM | 168.06 |
| Language audit (initial 28 models + adaptation) | The 18 control items (US$1.09) and the audit of 961 initial passing results including exact three-run adjusted checks (US$34.26) | 35.35 |
| Subtotal |  | 1,379.68 |
| Earlier pilot of the method | A pilot of 100 tasks and 32 models (12,516 replies and 45,081 reader scores). No results from it are reported in this paper. Approximate figure. | about 158 |
| Total |  | about 1,538 |

# Appendix D. Names in the released code

**Table D1. Names used in this paper and in the released code and data.**

| In this paper | In the released code and data |
| --- | --- |
| Text tasks; passed on all three runs | Work; pass3 |
| Outbound notices (local-language notices) | Localize |
| Reader panel; reader | Anchored Jury (jury); judge |
| Adjusted for reader strictness | cal (calibrated) |
| Speech recognition on real recordings | Hear |
| Phone-call tasks | Spoken Work (spoken) |
| Direct-audio, transcript, and local routes | direct_audio, cloud_stt, local_open_stt |
| Language audit | fluency_audit_v34 |
| Weakest link | weakest_link_3pillar |
| Task; exchange; model call | case; episode; round |
| Handbook; service pack | SOP; pack |
| Reasoning setting | effort |
| Cleanly written; informally written | clean, messy |
| Reference languages; African languages | ref_lang, local_lang |
| Adaptation study | Study 1 (study1) |
| Inkling 2 Mini; Gemma 4 E4B | System A; System B |
| Untrained; optimized prompt | S0; S1 (GEPA) |
| Supervised fine-tuning on a stronger model’s trajectories | S2a |
| Fine-tuning on the model’s own verified trajectories | S2b |
| Reinforcement learning | S2c |

# Appendix E. Disclosures

**Conflict of interest and independence.** Njenga Kariuki is Managing Executive, AI at Vodacom FinTech Group (including M-PESA Africa). This study was conducted solely in a personal capacity, funded entirely by the author, with no data, systems, funding, or endorsement from his employer, any telecom operator, or any AI model maker. All 30 evaluation services — including the Kenya and Tanzania mobile-money packs — use counterfactual provider identities, fee tables, and shifted transaction ceilings drawn from public regulatory publications, and both mobile-money training services were placed outside Vodacom and M-PESA's operating footprint (Rwanda and Senegal). No model maker, operator, or funder received advance access to results or influenced the design.

**AI assistance.** Njenga Kariuki designed and directed this study using AI coding and language models from multiple makers for software, task construction, verification, synthetic prompts, grading, and editorial drafting. No AI model is an author. Credibility rests on identical rules applied across every maker: dual verification engines, own-maker-excluded reader panels adjusted for strictness, pre-run hashed manifests, and open release of code and data.

**Reproducibility.** Every number in this paper is generated from stored transcripts by the released code at [github.com/afrival/afrival-study-2026](https://github.com/afrival/afrival-study-2026), archived on Zenodo ([DOI 10.5281/zenodo.24658654](https://doi.org/10.5281/zenodo.24658654)), mirrored on Hugging Face ([AfriVal/afrival-study-2026](https://huggingface.co/datasets/AfriVal/afrival-study-2026)), and indexed at [afrival.ai](https://afrival.ai). Code is released under the MIT license; the open tasks, with their transcripts, grades, and results, under CC BY 4.0, with Croissant metadata [29]. The private tasks are withheld to keep the test uncontaminated. Pre-run freeze manifests (SHA-256) for this study archive: `81432566b089c8ce8ce79781c059f237fb2dd746c5ba12548461d66cb6084356` (study freeze 1), `3f228ce8c0fcf5fc823c37856c26e71fa0b3a284e9993fd30b4e0e7bfbf1625b` (study freeze 1 voice addendum), and `0d57d6ee05ff690f0537baa19f2b4233c53b7863dede5b7553f77423cf142462` (study freeze 1.2 roster addendum for Amazon Ergo). Immutable pre-run canary string embedded in the study archive: `AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04` (where `V1` designates this frozen study archive rather than the planned human-graded AfriVal 1.0 benchmark).

# References

1. Kariuki, N. (2026). *Africa’s Hidden AI Bottleneck (Part 1).* njenga.ai; Zenodo DOI: 10.5281/zenodo.24463675. https://njenga.ai/writing/africa-ai-bottleneck/
2. Artificial Analysis (2026). *Artificial Analysis Intelligence Index v5.0.2 (via OpenRouter Rankings, retrieved 26 Nov 2026).* Methodology: https://artificialanalysis.ai/methodology/intelligence-benchmarking
3. Epoch AI (2026). *Epoch Capabilities Index (CC BY 4.0; dataset dated 17 Nov 2026, retrieved 26 Nov 2026).* Benchmarks: https://epoch.ai/benchmarks
4. Patwardhan, T., et al. (2025). *GDPval: Evaluating AI Model Performance on Real-World Economically Valuable Tasks.* arXiv:2510.04374. https://arxiv.org/abs/2510.04374
5. Yao, S., et al. (2025). *τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.* ICLR 2025; arXiv:2406.12045. https://arxiv.org/abs/2406.12045
6. Barres, V., et al. (2025). *τ²-Bench: Evaluating Conversational Agents in a Dual-Control Environment.* arXiv:2506.07982. https://arxiv.org/abs/2506.07982
7. Ojo, J., et al. (2025). *AfroBench: How Good Are Large Language Models on African Languages?* Findings of ACL 2025; arXiv:2311.07978. https://arxiv.org/abs/2311.07978
8. Adelani, D. I., et al. (2025). *IrokoBench: A New Benchmark for African Languages in the Age of Large Language Models.* NAACL 2025; arXiv:2406.03368. https://arxiv.org/abs/2406.03368
9. Yu, H., et al. (2025). *INJONGO: A Multicultural Intent Detection and Slot-Filling Dataset for 16 African Languages.* ACL 2025; arXiv:2502.09814. https://arxiv.org/abs/2502.09814
10. Li, S., et al. (2025). *SSA-COMET: Do LLMs Outperform Learned Metrics in Evaluating MT for Under-Resourced African Languages?* EMNLP 2025; arXiv:2506.04557. https://arxiv.org/abs/2506.04557
11. Akinode, V., et al. (2026). *TukaBench: A Culturally Grounded Jailbreak Benchmark for African Languages.* EMNLP 2026; arXiv:2606.01322. https://arxiv.org/abs/2606.01322
12. Devine, P., et al. (2026). *Kakugo: Distillation of Low-Resource Languages into Small Language Models.* arXiv:2601.14051. https://arxiv.org/abs/2601.14051
13. Yu, H., et al. (2026). *AfriqueLLM: How Data Mixing and Model Architecture Impact Continued Pre-training for African Languages.* ACL 2026; arXiv:2601.06395. https://arxiv.org/abs/2601.06395
14. Ajibade, A., et al. (2026). *Evaluating Fine-Tuned and Base Language Models in Maternal and Vaccination Healthcare for African Settings.* arXiv:2609.22110. https://arxiv.org/abs/2609.22110
15. Uhlig, K., et al. (2026). *τ-bench-LILT: Evaluating Conversational Agents on Realistic Multilingual Tool-Use Tasks.* arXiv:2611.07203. https://arxiv.org/abs/2611.07203
16. Nguyen, M. C., et al. (2026). *SEATauBench: Progressively Adapting Tool-Agent-User Evaluation Into Low-Resource Southeast Asian Languages.* Findings of EMNLP 2026; arXiv:2606.28715. https://arxiv.org/abs/2606.28715
17. Kuang, P., et al. (2026). *BabelArena: A Large-Scale Multilingual Benchmark for LLM Agents.* arXiv:2609.23490. https://arxiv.org/abs/2609.23490
18. Luo, Z., et al. (2026). *Lost in Execution: On the Multilingual Robustness of Tool Calling in Large Language Models.* Proceedings of ACL 2026 Long Papers. https://aclanthology.org/2026.acl-long.2039/
19. Shi, Q., et al. (2026). *τ-Knowledge: Evaluating Conversational Agents over Unstructured Knowledge.* arXiv:2603.04370. https://arxiv.org/abs/2603.04370
20. Artificial Analysis (2026). *τ³-Banking evaluation leaderboard (retrieved 29 Nov 2026).* Leaderboard: https://artificialanalysis.ai/evaluations/tau3-banking
21. Africa’s Talking (2020). *What is the duration of a USSD session for Kenyan telcos?* Help Center (retrieved 29 Nov 2026): https://help.africastalking.com/en/articles/1284071-what-is-the-duration-of-a-ussd-session-for-kenyan-telcos
22. Miller, E. (2024). *Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations.* arXiv:2411.00640. https://arxiv.org/abs/2411.00640
23. Bowyer, S., Aitchison, L., & Ivanova, D. R. (2025). *Position: Don’t Use the CLT in LLM Evals With Fewer Than a Few Hundred Datapoints.* ICML 2025; arXiv:2503.01747. https://arxiv.org/abs/2503.01747
24. MiniMax et al. (2025). *MiniMax-M1: Scaling Test-Time Compute Efficiently with Lightning Attention.* arXiv:2506.13585. https://arxiv.org/abs/2506.13585
25. Agrawal, L. A., et al. (2026). *GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning.* ICLR 2026; arXiv:2507.19457. https://arxiv.org/abs/2507.19457
26. Zheng, C., et al. (2025). *Group Sequence Policy Optimization.* arXiv:2507.18071. https://arxiv.org/abs/2507.18071
27. Reuel, A., et al. (2024). *BetterBench: Assessing AI Benchmarks, Uncovering Issues, and Establishing Best Practices.* NeurIPS 2024 Datasets & Benchmarks; arXiv:2411.12990. https://arxiv.org/abs/2411.12990
28. Gebru, T., et al. (2021). *Datasheets for Datasets.* Communications of the ACM, 64(12), 86–92. https://dl.acm.org/doi/10.1145/3458723
29. Akhtar, M., et al. (2024). *Croissant: A Metadata Format for ML-Ready Datasets.* MLCommons Croissant 1.0. https://mlcommons.org/working-groups/data/croissant/
