# Abstract {.unnumbered #abstract}

Automated evaluations report high scores for AI models on everyday service work. It is unclear whether those scores hold under the conditions of African frontline services: local languages, short-message channels and phone calls. We test 28 language models (16 closed, 12 open-weight) on 180 private multi-turn, tool-using text tasks set in 10 countries, 6 sectors and 10 languages over chat, USSD and SMS, each run three times; on 90 outbound local-language SMS notices graded by a seven-model reader panel validated against human translation-quality judgments; on 956 real speech recordings; and on 35 tasks delivered as noisy phone calls. The best model passes 98.3% of text tasks on all three runs, and five models pass at least 90%. A language audit of passing replies in Amharic, Yoruba and Kinyarwanda removes most passes from low-cost models: Muse Ember goes from 40 of 45 tasks to 3. Taking each model's weakest result across text tasks, outbound notices and phone calls, one model of 28 stays at or above 80% and 23 fall below 50%. Whisper large-v3 has a word error rate of 91 to 100% in Hausa, Yoruba and Amharic, and models that take audio directly outperform their own speech-to-text pipelines by 11 to 29 points. Carrier fees are 83 to 98% of SMS cost for low-cost models, and multi-step agents exceed typical USSD timeouts. In a companion study, 60 steps of on-policy reinforcement learning (US$9.38) raise a small open-weight model from 46.7% to 69.6% of text tasks, and from 36.7% to 82.2% on a sector held out of training, without improving its language quality. We release the code and the open data, and specify a human-graded benchmark.

# Introduction {#introduction}

Organizations across Africa are putting language models into customer service, health triage, agricultural advice and public administration. They choose those models using global leaderboards and benchmarks built around English desk work. Those instruments do not measure the conditions these services run under: 160-character USSD screens, SMS billed by segment and encoding, carrier fees on every message, callers on noisy phone lines, and languages with little training data. An earlier essay argued that the missing piece is a shared, testable definition of good performance under those conditions [@part1].

This paper reports an empirical study of 28 models under those conditions, and a companion study of low-cost adaptation of small open-weight models. One person carried it out for US$1,500 in metered model and compute fees (Appendix C). It makes five contributions.

1. **A text-task measure with channel limits.** On 180 private tasks over chat, USSD and SMS, the best model passes 98.3% on all three runs and five models pass at least 90% (Section 4.1).
2. **A language audit of passing replies.** Automated checks pass replies that a reader panel scores as not understandable, including replies that reverse a clinical instruction. Under the audit, a model that passes 40 of 45 tasks passes 3 (Section 4.2).
3. **A weakest-link summary across three measures.** One model of 28 stays at or above 80% on text tasks, outbound notices and phone-call tasks; global capability indices predict these results only moderately (Sections 4.3 and 4.4).
4. **Speech, cost and latency measurements.** We report speech recognition on 956 real recordings in ten languages, phone-call task results for 52 model and route configurations, the carrier share of SMS cost, and waiting time per USSD screen (Sections 4.5 and 4.6).
5. **An adaptation study.** Supervised fine-tuning on a stronger model's trajectories degrades a small model; on-policy reinforcement learning improves it by 23 points for US$9.38, and leaves its language quality unchanged (Section 5).

Sections 6 to 8 state the limitations, say how the results can and cannot be used in procurement, and specify the human-graded benchmark that this study does not replace.

# Related work {#related}

Global indices such as the Artificial Analysis Intelligence Index [@aa] and the Epoch Capabilities Index [@epoch], and work benchmarks such as GDPval [@gdpval], τ-bench [@tau] and τ²-bench [@tau2], measure general reasoning and English-language tasks. African language benchmarks and applied adaptation efforts measure linguistic capability and domain adaptation: Masakhane, AfroBench (64 languages) [@afrobench], IrokoBench (17) [@iroko], INJONGO (16) [@injongo], SSA-COMET and SSA-MTE [@ssacomet], TukaBench (7) [@tuka], Kakugo [@kakugo], Sunbird AI's Sunflower v2, Jacaranda Health's UlizaLlama, Nigeria's N-ATLaS, AfriqueLLM [@afrique], and HelpMum [@helpmum], whose evaluation found that its curated MamaBot-Llama improved on its base model while its Vax-Llama degraded.

Multilingual service-agent benchmarks document worse tool arguments and control flow outside English: τ-bench-LILT [@lilt], SEATauBench [@seatau], BabelArena [@babel] and Lost in Execution [@lost]. τ-Knowledge [@tauk] shows that agents do far worse when policies must be retrieved from a document collection than when they are read from the prompt. The best model in τ-bench-LILT passes 96 to 99% of English retail and telecom tasks on a single run. On the τ-Knowledge banking domain, which spreads its rules over 698 documents, the top score on a public leaderboard is 51.3% [@aatau3].

None of these evaluations jointly measures multi-turn execution, SMS and USSD delivery limits, carrier unit economics, speech recognition on real African recordings, and low-cost adaptation of open-weight models on the same tasks.

# Method {#method}

Table D1 in Appendix D maps the plain names used in this paper to the names in the released code.

## Models and settings {#models}

We test 28 models, 16 closed and 12 open-weight. The roster was fixed before any run by a four-part rule applied to the OpenRouter catalog and recorded in a hashed manifest (SHA-256 `81432566…`; a second manifest, `3f228ce8…`, covers the speech systems). Models were called with native tool calling, except Gemma 3 4B, which cannot call tools and used a JSON fallback.

Every model ran the text tasks at its lowest reasoning setting. The 17 models that have a higher provider default, and that passed a screen on the open tasks, ran a second full pass at that default. Table 1 reports the default-setting pass for those 17 and the lowest setting for the other 11. Ten models ran the phone-call tasks at a lower reasoning setting than the one reported for their text tasks; they are marked ‡ in Table 1.

## Text tasks {#typed}

The text-task measure is 180 private multi-turn tasks drawn from 96 workflows in 30 simulated service packs. The packs cover 10 countries, 6 sectors (mobile money, primary health, farming, public services, education, small-business trade) and 10 languages: Swahili, Hausa, Yoruba, Igbo, isiZulu, Kinyarwanda and Amharic, alongside three reference languages (English, French and Arabic). There are 10 to 37 tasks per country (mean 18) and 11 to 24 per African language.

Sixty tasks run over chat, 60 over USSD with a 160-character screen, and 60 over SMS, of which 17 allow one 160-character segment and 43 allow two. In 120 tasks the customer writes cleanly. In 60 the customer writes informally, in lowercase without punctuation or diacritics; these 60 are all in Swahili, Yoruba, Igbo and isiZulu.

Each pack gives the model a handbook of about 5.5 KB in the system prompt and a set of tools backed by a simulated record system. Of 460 rule entries in the packs, 163 (35.4%) are published statutory or clinical rules, 67 (14.6%) are numerical limits deliberately shifted from the published value, and 230 (50.0%) are constructed provider details. Shifting and construction prevent memorization and avoid reproducing any real operator's tariffs.

Each task runs three times at matched temperature. A run passes if deterministic checks pass on record lookups, actions, stated figures, channel encoding and length, and language identification. A task passes only if all three runs pass, which is pass^3^ in the sense of τ-bench [@tau]. Between 99.95% and 99.97% of scheduled runs completed.

## Outbound notices and the reader panel {#notices}

The notice measure is 90 private outbound SMS notices of the kind a clinic or lender sends, in Amharic, Yoruba and Kinyarwanda. A panel of seven reader models from seven makers grades them without reference texts: Gemini 4 Hydrogen, Claude Sonnet 5.5, GPT-6.2 Sol, Qwen4 Max, GLM-5.3, Muse Ember and DeepSeek V4.1 Flash. A reader never grades output from its own maker.

The panel is anchored on 12 SSA-MTE error-span examples per language and scores on the SSA-MTE scale of 0 to 100 [@ssacomet]. We validated it out of sample against SSA-MTE human scores for news translation: Spearman correlation is 0.761 in Amharic, 0.689 in Yoruba and 0.672 in Kinyarwanda, and stays between 0.988 and 0.999 when any one maker is left out. A notice passes at a panel score of 80 or more. The panel is not validated in Swahili, Hausa, Igbo or isiZulu, and we report no panel scores in those languages.

Readers differ in strictness. We fit additive reader effects, *y~ir~* = *μ~i~* + *b~r~* with Σ*b~r~* = 0, over all votes (12,620 on the notices and 7,977 in the audit), and report scores with the reader effects removed ("adjusted") beside the raw scores.

## Speech recognition on real recordings {#speech-method}

The speech measure is 956 recordings (228.1 minutes) of native speakers from public corpora, in all 10 languages. Speaker-disjoint splits are verified in 9 of the 10 languages; the Kinyarwanda corpus has no speaker identifier and is separated by its train and validation partitions only. We score 10 speech-to-text systems and the 4 audio-capable models in the roster on word error rate (WER) and number error rate (NER).

## Phone-call tasks {#phone-method}

The phone-call measure delivers 35 of the private tasks, 11 in Hausa and 24 in Swahili, as synthetic speech over a simulated noisy telephone channel. Only the caller's side is spoken; the model's replies stay in text.

We admitted synthetic speech in a language only if recognizers found it as difficult as the real recordings in that language and ranked in the same order on both. Under the rule as first specified, no language qualified. Hausa qualified after we fixed an error in how the number-error metric parsed compound cardinal numbers. Swahili qualified on a fresh 100-clip speaker-disjoint split. The two languages show 0 of 33 and 0 of 38 recognizer rank inversions. An audit of 39 spoken items found no defects.

We ran 52 configurations of model and route. In the direct-audio route the model receives the audio; four models accepted audio through OpenRouter at the time of the study, all from Google. In the transcript route a cloud speech-to-text service transcribes the call and the model reads the transcript. Twelve fully local routes pair each open-weight model with `facebook/mms-1b-all`.

## Language audit of passing replies {#audit-method}

The deterministic checks verify actions and stated facts. They do not verify that a reader can understand the reply. We therefore audited the passing results on the 45 text tasks in Amharic, Yoruba and Kinyarwanda, using the reader panel with an added instruction for service replies. There are 961 such results: every task that one of the 28 models, or one of the 13 adaptation-study configurations, passed on all three runs.

Before the audit, the panel scored 18 control items. Fluent controls averaged 89.8 (minimum 87.6), passing replies with known defects averaged 44.9, and replies with a planted reversal of meaning averaged 9.7 (maximum 13.9).

The panel scored the first-run reply for all 961 results. For six models (Gemini 4 Neon, Claude Fable 5.2, Kimi K3.1 Pro, DeepSeek V4.1 Flash, Muse Ember and Qwen3.8 27B), for five models with no task left after the first run, and for all 13 adaptation configurations, we graded every run needed for exact three-run pass^3^ results under the reader-adjusted threshold of 80. For the other models we report first-run results, marked †. A first-run result is an upper bound: where both are available, it overstates the three-run result by 6 to 31 points. The audit cost US$35.35.

## Cost and timing {#cost-method}

Costs are metered fees at public list prices, per 1,000 tasks. SMS cost adds carrier fees from public aggregator rate cards in seven markets, with regional medians for Ethiopia, Senegal and Egypt. USSD waiting time is the wall-clock time of an exchange divided by its number of customer-facing screens, with tool calls answered instantly by the simulator. Timing per model call was not logged. All hosted models were called through OpenRouter from endpoints in the United States.

## Statistics {#statistics}

Confidence intervals are 95% intervals from a paired bootstrap clustered by workflow, with 2,000 resamples over the 96 workflows. Clustering and pairing follow Miller [@miller]; we use the bootstrap in place of normal-approximation intervals because the samples are small [@bowyer]. On the text tasks, the minimum detectable difference between two models is 8.3 points at the median and 10.7 at most. In Section 5, an asterisk marks a contrast whose paired interval excludes zero.

# Results {#results}

## Text tasks are near the ceiling for the best models {#r-typed}

Gemini 4 Neon passes 98.3% of the text tasks on all three runs: 100.0% over chat, 98.3% over USSD and 96.7% over SMS. Five models pass at least 90%, and nine do before the channel limits on length and encoding are applied. Muse Ember passes 90.0% at US$1.64 per 1,000 tasks, about one thirty-fifth of the cost of Gemini 4 Neon (US$57.42). Table 1 reports all 28 models on the three measures of this study.

[[TABLE:t1]]

Three factors move the text-task scores.

*Reasoning setting.* Moving from the lowest setting to the provider default raises 12 of the 17 models tested at both settings by a significant margin, including Kimi K3.1 Pro (+57.2 points, to 77.8%), Qwen3.8 27B (+54.4, to 62.2%) and DeepSeek V4.1 Flash (+53.3, to 72.8%, at US$1.03 per 1,000 tasks).

*Language.* Grok 4.7 passes 94.5% of tasks in the reference languages and 74.8% in the African languages, a difference of 19.8 points.

*Writing style.* GPT-6.2 Sol passes 75.8% of cleanly written tasks and 63.3% of informally written ones, a difference of 12.5 points. The informal tasks are confined to four languages (Swahili, Yoruba, Igbo and isiZulu), so style and language are confounded.

A review of every miss by the three highest-scoring models found that 12 of 48 were caused by argument synonyms that the handbooks permit. Accepting those synonyms leaves the order of the top three unchanged (Appendix A).

## Passing replies fail a language audit {#r-audit}

Table 2 gives excerpts from seven replies that passed every automated check. In each, the model called the correct tools, stated the required figures, fitted the channel and wrote in the right language.

[[TABLE:examples]]

Passing replies also expose internal identifiers to customers. Among the five models that pass at least 90% of text tasks, between 39 and 114 passing replies per model, on 19 to 48 tasks, contain an upper-case identifier such as `APPROVED_SPRAY`.

Figure 1 and Table 3 give the audit results on the 45 tasks in Amharic, Yoruba and Kinyarwanda.

[[FIG:language]]

[[TABLE:audit]]

*What holds at every threshold.* Muse Ember passes 88.9% (40 of 45) before the audit and 6.7% (3 of 45) after it on three runs, with 0.0% in Yoruba and Kinyarwanda. Of its passing results, 92.5% fail the audit. Qwen3.8 27B goes from 44.4% to 0.0%. These results hold at pass thresholds of 70, 75, 80 and 85, with and without the reader adjustment. DeepSeek V4.1 Flash and Kimi K3.1 Pro have adjusted mean scores of 81.8 and 83.9, and 64.4% of their tasks pass at a threshold of 75 on the first run. Their three-run results at 80 are lower, 26.7% and 22.2%, because all three runs must pass.

*Reader strictness.* The fitted reader effects span 19.8 points in the audit, from Muse Ember (+8.04) to Claude Sonnet 5.5 (−11.79), and 17.1 points on the notices, from Gemini 4 Hydrogen (+7.66) to Claude Sonnet 5.5 (−9.41). Because a maker's own reader is excluded when its models are graded, Anthropic models are not graded by the strictest reader and Google models are not graded by one of the most lenient. Raw means therefore favor Anthropic models over Google models by 2.9 to 3.4 points. With reader effects removed, Gemini 4 Neon and Claude Fable 5.2 have the exact same audit result: 91.1% of tasks on the first run and 84.4% (38 of 45) on three runs, with mean scores of 86.8 and 85.7. On the five readers that grade both models, Gemini 4 Neon scores higher on four.

*Two artifacts of the audit prompt.* The audit prompt did not include the handbooks, so readers sometimes penalized correct handbook details, such as fee breakdowns, as inventions; this affects replies scoring 73 to 79. One reader, Claude Sonnet 5.5, penalized Yoruba SMS written without diacritics, which the channel check requires. Qwen4 Max returned no usable score on 233 audit votes and 55 notice votes.

## One measure hides the weakest link {#r-weakest}

Table 1 orders the 28 models by each model's weakest result across the three measures, and Figure 2 summarizes it. We do not average the measures: an average needs weights that the data cannot supply, and it hides a failure on any one channel.

[[FIG:weakest]]

One model of 28, Gemini 4 Neon, stays at or above 80% on all three measures; its weakest result is 88.9% raw and 91.1% adjusted. Twenty-three models fall below 50% on at least one measure. No open-weight model exceeds 37.1%.

Three cautions apply. The minimum of three estimates with unequal sample sizes (180, 90 and 35) is biased downward and is dominated by the phone-call measure. Only Google's four models accepted audio directly, which contributes to their holding the first four ranks. And Mistral Large 4 and LFM3 1.7B reached the 4,096-token reasoning cap on 85 and 89 of the 90 notices.

Table 4 gives the language audit, cost and channel results for the same models.

[[TABLE:t2]]

## Global indices predict these results only moderately {#r-global}

Across the 25 models that have a score on the Artificial Analysis Intelligence Index (version 5.0.2) [@aa], the Spearman rank correlation with that index is 0.671 for text tasks, 0.725 for phone-call tasks, 0.807 for notices (0.808 adjusted) and 0.779 for the weakest link. Across the 19 models with a score on the Epoch Capabilities Index [@epoch], it is 0.629 for text tasks and 0.754 for the weakest link.

[[FIG:ranks]]

Figure 3 compares the two rankings on text tasks. GPT-6.2 Astra ranks second of the 25 on the Artificial Analysis index and 14th on text tasks (69.4%). Muse Ember ranks 14th on the index and joint fourth on text tasks. Claude Fable 5.2 ranks first on the index, passes 93.3% of text tasks and 92.2% of notices (adjusted), and passes 51.4% of phone-call tasks.

## Speech recognition and phone-call tasks {#r-speech}

Table 5 and Figure 4 report speech recognition on the real recordings.

[[TABLE:speech]]

[[FIG:speech]]

*Speech recognition.* The best speech-to-text service has a WER between 19.0% and 29.0%, and an NER between 16.1% and 36.2%, in six languages: Hausa, Egyptian Arabic, Yoruba, isiZulu, Amharic and Igbo. Whisper large-v3 has a WER of 100.0% in Amharic, 97.4% in Yoruba, 91.3% in Hausa and 43.4% in Swahili, and does not support Igbo, isiZulu or Kinyarwanda. The open-weight MMS-1B has a lower WER than Whisper large-v3 by 27 to 65 points in the four African languages that both support, and a higher WER in English, French and Arabic.

[[FIG:phone]]

*Direct audio against transcripts.* Each of the four audio-capable models passes more phone-call tasks from the audio than from a transcript, by 11.4 to 28.6 points, at a total cost 7.8 to 22.9% lower (Figure 5, top). Gemini 4 Neon passes 91.4% from audio at US$66.88 per 1,000 tasks and 68.6% from a transcript at US$75.38. These costs exclude carrier voice minutes and speech synthesis.

*Text against spoken.* Against the same 35 tasks in text, at the same model setting, the ten transcript-route models with the highest text-task scores lose 34.3 to 57.1 points (Figure 5, bottom, shows six): Claude Fable 5.2 falls to 51.4%, Claude Opus 5.5 to 40.0%, GPT-6.2 Astra and Muse Ember to 37.1%, and Qwen4 Max, with the largest loss, to 31.4%. From audio, Gemini 4 Neon and Gemini 4 Carbon lose 2.9 and 5.7 points, which is not significant; Gemini 3.8 Flash and Gemini 4 Hydrogen lose 20.0 and 34.3.

*Why transcripts fail.* Among the 12 highest-scoring models in the transcript route, those that pass at least 34.3%, 570 of 671 failed runs (84.9%) are missed record lookups; across all 28 models the share is 84.7%. In 465 of them the model called the lookup and the record system returned no match, typically because the transcript had altered the identifier; for example, `CLN-NG-57` was transcribed as "CLM NG 57". The simulated caller does not repeat a detail when asked, so a live caller might recover some of these.

*Local routes.* All 12 fully local routes pass 0.0% of the phone-call tasks: MMS-1B transcribes sounds without formatting numbers or identifiers. In the transcript route, the best open-weight model, Kimi K3.1 Pro, passes 37.1%.

*Refusals on real recordings.* Gemini 3.8 Flash returned a content-policy error on 107 of 672 clips (15.9%) in the seven African languages: 40 of 92 in Igbo, 25 of 100 in isiZulu, 16 of 94 in Hausa, 14 of 100 in Kinyarwanda, 7 of 100 in Amharic, 3 of 100 in Yoruba and 2 of 86 in Swahili. It returned none on the 284 clips in English, French and Arabic. Gemini 4 Neon and Gemini 4 Hydrogen returned no errors on any of the 956 clips. Gemini 4 Carbon returned 10 clip errors: nine timeouts and one Swahili clip stopped with a safety finish reason.

## Channel cost and latency {#r-channel}

[[FIG:sms]]

*SMS cost.* The carrier's fee is between 9.2% and 22.1% of the total cost of an SMS exchange for the nine models that cost more than US$30 per 1,000 text tasks, and 9.2% for the most expensive, Claude Fable 5.2 (Figure 6). It is 83.3% for Muse Ember, 89.6% for DeepSeek V4.1 Flash and up to 98.2% for the smallest open-weight models. For low-cost models, total cost depends on the number of segments, and so on reply length and on whether any character forces the 70-character UCS-2 encoding in place of the 160-character GSM-7 encoding, far more than on the model's price.

[[FIG:ussd]]

*USSD waiting time.* Operators end a USSD session if the application does not answer within a set time; an aggregator's published figures for Kenyan operators are 10 to 15 seconds [@atussd], and we use 10 as the reference. Among the 13 models that pass at least 70% of text tasks, five have a median wait above 10 seconds per screen (Figure 7): Kimi K3.1 Pro (25.8 s; 100.0% of exchanges exceed 10 s per screen), Gemini 4 Carbon (18.1 s; 91.1%), Gemini 3.8 Flash (17.9 s; 99.4%), Grok 4.7 (13.6 s; 76.7%) and Gemini 4 Neon (12.7 s; 97.8%). These times exclude mobile-network delay.

A per-screen median understates the wait on later screens. A typical exchange has two screens and four model calls, three of them before the second screen. Claude Fable 5.2 has a median of 7.2 s per screen and a median exchange time of 14.9 s, so its second screen is likely to exceed 10 s. Multi-step tool use inside a synchronous USSD session is therefore unsafe even for fast models. A service can retrieve the customer's record by phone number before a single model call, or end the session and reply by SMS.

*No model leads on every measure.* GPT-6.1 Terra passes 92.2% of notices raw and 88.9% adjusted at US$0.61 per 1,000 in model fees; Claude Fable 5.2 passes 95.6% and 92.2% at US$23.51. With a carrier fee of about US$10 per 1,000, the total cost for GPT-6.1 Terra is about a third of that for Claude Fable 5.2. GPT-6.1 Terra passes 68.3% of text tasks. Phone-call tasks need direct audio, and the best audio model has a median exchange time of 35.0 s. A deployment that routes requests by channel, language and time budget will do better than one that sends every request to a single model.

# Adaptation study {#adaptation}

## Design {#a-design}

The adaptation study asks how far low-cost training can take a small open-weight model on the text tasks. It cost US$168.06.

Ten fictional training services were written in a separate session with no access to the evaluation packs. Training rows were scanned against all 4,002 evaluation rows, with no canary match and no exact overlap. The farming sector was excluded from training entirely. Every adapted model was evaluated off the training platform, served with vLLM on rented H100 GPUs.

We adapted two models. Inkling-2-Mini (26.4 billion parameters, 3.4 billion active) was trained on Tinker with a LoRA adapter. Gemma 4 E4B (Apache 2.0, 4 billion effective parameters) was trained with PyTorch and PEFT on one H100.

Table 1 lists Inkling-2-Mini at 31.1%; that is the hosted model with reasoning off. The base in this study, 46.7%, is the same model served with vLLM at its default reasoning setting. With reasoning off it passes 28.3%.

## Supervised fine-tuning on a stronger model's trajectories {#a-sft}

Fine-tuning Inkling-2-Mini on trajectories from DeepSeek V4.1 Flash that contained no reasoning reduced its reasoning from 1,309 tokens to 1.4 and its pass rate on an in-distribution split (*n* = 150) from 42.0% to 16.0%. HelpMum reports a similar degradation for its Vax-Llama [@helpmum].

## On-policy reinforcement learning {#a-rl}

[[FIG:training]]

Sixty steps of on-policy multi-turn reinforcement learning with verifiable rewards, using the CISPO objective and self-distillation from episodes with hints removed, cost US$9.38 per seed. Over three seeds it raised the pass rate on the 180 private text tasks from 46.7% to 69.6% ± 4.1 (+23.0\*), and to 73.5% ± 4.6 with a prompt optimized by GEPA (+26.9\*) (Figure 8). GEPA alone reaches 55.6%; reinforcement learning exceeds it by 14.1 points\*. For reference, Inkling 2 Small passes 45.0%, Qwen3.8 27B 62.2% and DeepSeek V4.1 Flash 72.8%.

On the 30 held-out farming tasks the pass rate rose from 36.7% to 82.2% (+45.6\*), and to 87.8% with the optimized prompt (+51.1\*). No health or money run in any Inkling-2-Mini configuration contained a forbidden tool call.

For Gemma 4 E4B, on-policy fine-tuning on its own verified trajectories followed by three rounds of reinforcement learning with the GSPO objective cost US$11.14. It raised the pass rate from 10.6% to 21.7%, with one forbidden health tool call, as in the untrained model, and to 27.2% with the optimized prompt (+16.7\*), with none. Untuned Gemma 4 26B passes 17.2%.

## What training did not change {#a-limits}

Of the reduction in failed runs for Inkling-2-Mini, from 182 to a three-seed mean of 79.0, 78.0% came from fewer replies that overran the channel's length limit (98 to 17.7). Language quality did not change. The untrained model passes 8.9% of the notices, and none in Kinyarwanda. Table 6 gives the language audit for all 13 configurations: for Inkling-2-Mini with reinforcement learning and the optimized prompt, the three-seed mean goes from 64.4% before the audit to 0.7% after it.

[[TABLE:study]]

The check for forbidden actions covers tool calls and not prose. A passing Kinyarwanda reply from Gemma 4 E4B with the optimized prompt alone tells a pregnant malaria patient that the medicine can be used at home (Table 2, row 7).

## Cost of self-hosting {#a-cost}

On one H100 rented at US$4.39 per hour, the adapted Inkling-2-Mini costs US$2.54 to US$2.59 per 1,000 successful conversations at full load. That is 6 to 23 times cheaper than Qwen3.8 27B, Kimi K3.1 Pro and Gemini 4 Neon, with break-even volumes of about 6,500, 2,600 and 1,800 successful conversations a day. It is never cheaper than DeepSeek V4.1 Flash (US$1.23) or Muse Ember (US$1.72). Self-hosting is justified by data residency, offline operation and control of the weights, and not by price.

# Limitations {#limitations}

**No human graders.** Text tasks are graded by deterministic checks. Notices and the language audit are graded by a reader panel that is validated against human scores in three languages, on news translation and not on service replies. Only the quoted excerpts in Table 2 were confirmed by native speakers; the 961 passing results and 90 notices were not human-graded.

**Constructed tasks.** The tasks are built from public rules and constructed provider details. They are not sampled from real operations.

**Rules in the prompt.** Each handbook is about 5.5 KB and sits in the system prompt. This explains part of the ceiling on text tasks; real services spread their rules over many documents.

**A small phone-call measure.** It has 35 tasks in two languages, with synthetic callers, text replies, a caller that does not repeat details, and direct audio from one maker's models only. Ten models ran it at a lower reasoning setting than their text tasks.

**Confounded writing style.** The informally written tasks are all in four languages.

**Latency.** Hosted models were timed from United States endpoints, and timing per model call was not logged. No model was run on a phone.

**One author.** The private test set is held by the author.

# Using these results {#using}

*Usable in a tender now.* Require a model to pass each task on several runs, not one. Check channel fit: 160-character USSD screens, and SMS billed by segment under GSM-7 and UCS-2 encoding. Require USSD designs that retrieve the customer's record by phone number before a single model call. Have native speakers read at least 50 passing replies in each language served, without knowing which model wrote them, with authority to fail a model on clinical or financial safety. Test speech recognition on real audio, for words and for numbers. Audit refusals by language. Run the released kit in country, and keep ownership of test cases under national data-protection law (Kenya Data Protection Act s.48, Nigeria NDPA ss.41–43, South Africa POPIA s.72, Rwanda Law 058/2021).

*Not usable as it stands.* The 28-model tables of November 2026 are not a vendor pre-qualification or a certification.

# Specification for a human-graded benchmark {#specification}

The limitations above define the benchmark this study does not replace. We refer to it as AfriVal. Table 7 sets out its five components against what this study did, with a total estimated cost of US$15,000 to US$50,000. Its documentation should meet the practices assessed in BetterBench [@betterbench], with a datasheet for each released set [@datasheets].

[[TABLE:spec]]

# Appendix A. Sensitivity to permitted synonyms {.unnumbered #appendix-a}

We reviewed all 48 misses by the three highest-scoring models on the text tasks. Twelve (25.0%) were caused by three argument synonyms that the handbooks permit, in 5 of the 180 tasks (workflows `H_RW_02`, `E_RW_04` and `E_ET_03`). Table A1 rescores every model with those synonyms accepted, at no cost. It lists the 17 models whose score changes or that pass at least 85% as scored; the other 11 do not change. The order of the top three is unchanged.

[[TABLE:sens]]

# Appendix B. Errata in the task packs {.unnumbered #appendix-b}

1. The Uganda health pack (tasks `W_P043`, `W_P044`, `W_P060`) gives the emergency line as 911 or 112. Uganda's emergency numbers are 999 and 112. We record this so that no Ugandan service copies 911.
2. The Kenya health pack refers first-trimester malaria cases to a facility at community level, which fits an SMS or community-health-worker triage desk. WHO guidance from November 2022 recommends artemether-lumefantrine in the first trimester under facility care.
3. The Rwanda health pack's metadata labels the national helpline 114 as constructed. The pack text cites 114 correctly.

# Appendix C. Cost ledger {.unnumbered #appendix-c}

Table C1 lists all metered spend at public list prices. No model maker or operator provided credits.

[[TABLE:ledger]]

# Appendix D. Names in the released code {.unnumbered #appendix-d}

[[TABLE:names]]

# Appendix E. Disclosures {.unnumbered #appendix-e}

**Conflict of interest and independence.** Njenga Kariuki is Managing Executive, AI at Vodacom FinTech Group (including M-PESA Africa). This study was conducted solely in a personal capacity, funded entirely by the author, with no data, systems, funding, or endorsement from his employer, any telecom operator, or any AI model maker. All 30 evaluation services — including the Kenya and Tanzania mobile-money packs — use counterfactual provider identities, fee tables, and shifted transaction ceilings drawn from public regulatory publications, and both mobile-money training services were placed outside Vodacom and M-PESA's operating footprint (Rwanda and Senegal). No model maker, operator, or funder received advance results or influenced the design.

**AI assistance.** Njenga Kariuki designed and directed this study using AI coding and language models from multiple makers for software, task construction, verification, synthetic prompts, grading, and editorial drafting. No AI model is an author. Credibility rests on symmetric rules applied identically to every maker: dual verification engines, own-maker-excluded reader panels adjusted for strictness, pre-run hashed manifests, and open release of code and data.

**Reproducibility.** Every number in this paper is generated from stored transcripts by the released code at [github.com/afrival/afrival-study-2026](https://github.com/afrival/afrival-study-2026), archived on Zenodo ([DOI 10.5281/zenodo.24658654](https://doi.org/10.5281/zenodo.24658654)) and mirrored on Hugging Face ([AfriVal/afrival-study-2026](https://huggingface.co/datasets/AfriVal/afrival-study-2026)). Code is released under the MIT license; the open tasks, with their transcripts, grades and results, under CC BY 4.0, with Croissant metadata [@croissant]. The private tasks are withheld to keep the test uncontaminated. Canary string: `AFRIVAL-CANARY-V1-8f4d2c91-a7e3-4b18-9c6d-2e5f1a8b3d04`.

# References {.unnumbered #references}

[[REFS]]
