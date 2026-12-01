In [Part 1](https://njenga.ai/writing/africa-ai-bottleneck/) I argued that Africa has a hidden AI bottleneck, one that sits alongside the visible constraints of power, compute and capital. It is the lack of a shared, testable definition of what good AI looks like under African working conditions: local languages, tight channels such as USSD and SMS, noisy phone calls, and unit economics with no margin for waste. I wrote that I had not yet seen a test built for our work.

So I built a small one, with US$1,500 of my own money.[^cost] It asks two questions. Can today's AI models do the everyday work that drives our economies? And can a small team cheaply train an open model to do it?

The short answer to both is: partly, and less than the scores suggest. The best model passed 98% of 180 text tasks across chat, SMS and USSD. Once the language of the passing replies was graded, a low-cost model that had passed 40 of 45 tasks passed 3. When the same tasks arrived as a phone call, strong models that had to work from a transcript lost 34 to 57 points. Only one of the 28 models passed at least 80% on text tasks, outbound notices and phone calls alike.

On training, the picture is just as split. US$10 of training lifted a small open model from 47% to 70% on text tasks, while its local-language writing stayed as weak as before.

This study is a structured first measure, not yet a definitive industry benchmark. Its tasks are built from public regulations and clinical guidelines rather than live operator records, and language quality is graded by a validated panel of AI models rather than native speakers. Even so, it is rigorous enough to show where automated scores mislead, what works today, and what a benchmark people can trust would take. The [technical paper](#materials) has the full tables and methods.

## A reply can pass every check and still be wrong {#checks}

I built 30 simulated services across ten African countries and six sectors: mobile money, primary health, farming, public services, education and small-business trade. Their rules and safety protocols come from public regulations and clinical guidance. Their names, fees and some of their limits are invented, so no model can have memorized them.

I gave 28 models, 16 closed and 12 with open weights, the same 180 private text tasks: 60 over chat, 60 over USSD and 60 over SMS, across ten languages: Swahili, Hausa, Yoruba, Igbo, isiZulu, Kinyarwanda and Amharic, alongside English, French and Arabic. In each task the model talks with a customer over several turns, looks up records, takes an action and replies within the limits of the channel. Automated checks grade the records it fetched, the action it took, the facts it had to state, the character limit and the language. Every task ran three times, and it counts as passed only if all three runs pass.

On that test, Google's Gemini 4 Neon passed 98% of the tasks. Five models passed at least 90%. One of the five was Meta's Muse Ember, at US$1.64 per 1,000 tasks, about 35 times cheaper than Gemini 4 Neon.

That looks like the headline: frontier-grade service for under two tenths of a cent a conversation. Then I opened the passing replies.

[[FIG:exhibit_1]]

[[PULL:A model can fetch the right record, quote the right numbers, fit the character limit, write in the right language, and still address a pregnant woman as “not pregnant”.]]

The same failures showed up in Igbo and isiZulu as well.

[[FIG:exhibit_2]]

[[FIG:exhibit_3]]

Two things make a text test look more solved than it is. First, each task hands the model a short handbook, about 5,500 characters, inside the prompt. That tests whether a model can follow rules it has just been given, and strong models already can. On a recent test of English retail and telecom service tasks, the best model passed 96 to 99% on a single run. On a banking test that spreads the rules across about 700 documents, the top published score is near 51%. Second, the automated checks confirm that a reply is in the right language and states the right facts. They cannot tell whether a customer could understand it.

To measure that gap, I used a panel of seven reader models from seven makers, and no model graded a reply from its own maker. The panel is validated against human translation-quality scores in three languages, Amharic, Yoruba and Kinyarwanda, so I make language-quality claims only there. I first tested it on 18 replies of known quality: it gave fluent replies 90 out of 100 on average, and replies with a planted reversal of meaning 10. Then it graded every passing result on the 45 text tasks in those three languages: 961 in all, from the 28 models and the training study. A reply needed 80 to count as understandable.

[[FIG:language]]

Muse Ember had passed 40 of the 45 tasks. With the language graded, it passed 3, and none in Yoruba or Kinyarwanda. Qwen3.8 27B, the strongest laptop-size open model I tested, went from 20 to 0. Two larger open models landed in between: DeepSeek V4.1 Flash went from 33 to 12, and Kimi K3.1 Pro from 30 to 10. Most of their individual replies read well, but all three runs of a task have to pass the language check.

At the top, Gemini 4 Neon and Claude Fable 5.2 each kept 38 of 45, at 35 to 59 times Muse Ember's price. The pattern does not depend on the pass mark. At 70, 75, 80 or 85, the same models collapse.

One calibration step keeps that panel fair. Its seven readers differ in strictness by 17 to 20 points, and no maker grades its own models, which tilts raw averages depending on who sits out. Every panel score in this essay is adjusted for reader strictness, leaving Gemini 4 Neon and Claude Fable 5.2 tied at the top.

Any organization that buys a low-cost model on automated scores, without native speakers reading the replies, will ship failures like these and not know it.

## One score hides the weakest link {#weakest}

A service does not run on text tasks alone. I measured three things a deployment needs: the 180 text tasks; 90 outbound SMS notices of the kind a clinic or lender sends, written in Amharic, Yoruba and Kinyarwanda and graded by the reader panel; and 35 of the tasks delivered as noisy phone calls in Hausa and Swahili.

I did not average them. An average invents weights and hides the failure that matters: a model that passes 95% of text tasks and 30% of phone calls still fails most of the customers who call. I took each model's weakest result of the three.

[[STRIP]]

[[FIG:weakest]]

Only one of the 28 models passed at least 80% on all three: Gemini 4 Neon, whose weakest result was 91%. Twenty-three fell below 50% on at least one, among them Claude Opus 5.5 (40%), GPT-6.2 Astra (37%), Muse Wonder (34%) and Muse Ember (23%). The best open-weight model reached 37%.

One reason Google's models hold the top spots is audio access: only Google's four models accepted audio directly when I ran the tests, while every other model had to work from a transcript.

Leading global leaderboards measure general reasoning well, but rankings shift when the work moves into African channels and languages. On the Artificial Analysis Intelligence Index, a widely cited global benchmark, GPT-6.2 Astra ranks second among the models I tested, yet fourteenth on my text tasks at 69%. Claude Fable 5.2 ranks first on that index, passes 93% of text tasks and 92% of notices, and falls to 51% when the customer speaks instead of writes. Muse Ember ranks fourteenth on the index and joint fourth on text tasks.

[[FIG:ranks]]

Two quieter traps sit inside these rankings. The first is the reasoning setting. Moving from the lowest setting to the provider's default lifted 12 of 17 models significantly, including Kimi K3.1 Pro by 57 points to 78%, Qwen3.8 27B by 54 points to 62%, and DeepSeek V4.1 Flash by 53 points to 73%, at US$1.03 per 1,000 tasks. Anyone testing open models with reasoning off is reading an old map.

The second is the customer's own language and style, which cost mid-ranked models points before language quality is even graded. Grok 4.7 passed 95% of the tasks in English, French and Arabic and 75% in the seven African languages. GPT-6.2 Sol passed 76% of cleanly written tasks and 63% of those written the way people text in Swahili, Yoruba, Igbo and isiZulu: lowercase, without punctuation or accents.

## The phone call is the hardest test {#phone}

Across much of Africa, the front door to a service is not a chat window. It is a phone call. I tested it in two steps.

The first was speech recognition on real speech: 956 recordings of native speakers from public datasets, in all ten languages, run through ten speech-recognition systems and four models that accept audio. The second was the 35 phone-call tasks. Their callers are synthetic voices on a noisy phone line, used only in Hausa and Swahili, the two languages where the synthetic speech proved as hard for recognizers as the real recordings. Each model had to understand the caller and act, and its replies stayed in text. I ran 52 combinations of model and listening route.

[[FIG:speech]]

**Even the best paid services still miss about one word in four.** In six of the ten languages, the best commercial speech-to-text service had a word error rate, roughly the share of words it gets wrong, between 19% and 29%. Numbers fared no better: in Amharic the best service got 36% of them wrong. Those are the account numbers, doses and amounts that money and health services run on.

**The open-source default most teams reach for, Whisper large-v3, fares far worse.** On real speech its word error rate was 100% in Amharic, 97% in Yoruba, 91% in Hausa and 43% in Swahili, and it does not support Igbo, isiZulu or Kinyarwanda. Teams that put default speech recognition on African audio without testing are building on sand.

[[FIG:phone]]

**Models that hear the caller beat models that read a transcript.** All four models that accept audio did better listening to the call than reading a transcript of it, by 11 to 29 points, at 8 to 23% lower cost. Gemini 4 Neon passed 91% of the phone tasks by listening and 69% from a transcript. Strong models limited to transcripts lost 34 to 57 points against the same tasks in text: Claude Fable 5.2 fell from 86% to 51%, and Qwen4 Max from 89% to 31%.

The failures have one main cause. Among the twelve strongest models working from transcripts, 85% of failed runs (570 of 671) never found the customer's record, most often because the transcript had garbled a reference code: CLN-NG-55 arrived as “CLM NG 57”. The lesson for call centers is architectural. Identify callers by their phone number, a keypad entry or a fuzzy match, not by asking them to read a code aloud.

**A fully local, open voice stack scored zero.** Meta's open-weight MMS-1B recognizer beat Whisper large-v3 by 27 to 65 points on Amharic, Yoruba, Hausa and Swahili, but it writes out sounds without formatting numbers or codes. Paired with each open-weight model, all 12 local stacks passed none of the 35 tasks. Even behind a paid speech-to-text service, the best open-weight model, Kimi K3.1 Pro, passed 37%.

One finding surfaced only because the recordings were real. Gemini 3.8 Flash refused 107 of 672 ordinary clips in the seven African languages as content-policy violations, including 43% of the Igbo clips and 25% of the isiZulu ones. It refused none of the 284 clips in English, French and Arabic. The newer Gemini 4 Neon and Gemini 4 Hydrogen refused none in any language. Regional defects like this stay invisible until someone measures them.

## The channel, not the model, decides cost and speed {#channel}

Three facts about running these services appear on no leaderboard.

[[FIG:sms]]

**On a low-cost model, the carrier is the bill.** With an expensive model, the model is most of the cost of an SMS conversation: for Claude Fable 5.2, the carrier's fee is 9% of the total. With a low-cost model it flips. The carrier takes 83% of the total for Muse Ember and 90% for DeepSeek V4.1 Flash. At that point a cheaper model barely moves the bill. Message length does: a wordy reply that spills into a second message, or a single accented letter that switches the SMS from 160 characters to 70 and doubles or triples the messages you pay for.

[[FIG:ussd]]

**Multi-step agents are too slow for USSD.** A USSD session drops if the service takes too long to answer. Operators typically allow 10 to 15 seconds, and I use 10 as the limit. A model that must look up a record, check a rule and compose a reply makes several calls before the customer sees the next screen.

Measured per screen, with instant test systems and no network delay, Gemini 4 Neon took a median 12.7 seconds, Gemini 4 Carbon 18.1 and Kimi K3.1 Pro 25.8. Five of the 13 models that passed at least 70% of text tasks had a median wait above 10 seconds a screen. Faster models are not safe either. Claude Fable 5.2's median was 7.2 seconds a screen, but its typical exchange took 14.9 seconds over two screens, and three of the four model calls sit behind the second.

The rule is simple. Do not run a multi-step agent inside a live USSD session. Fetch the customer's record by phone number first, so that one model call is enough, or close the session and send the answer by SMS.

**The right architecture is a router, not one model.** No model was best everywhere. GPT-6.1 Terra's outbound notices passed the reader panel 89% of the time for US$0.61 per 1,000 in model fees. Claude Fable 5.2 reached 92% for US$23.51. Yet GPT-6.1 Terra passed only 68% of the text tasks. Multi-step work in local languages still needs a top model. Noisy phone calls need a model that hears audio directly, and the best one took a median 35 seconds per call. Routing each request by channel, language and time budget beats paying one top price for every message.

## What US$10 of training buys, and what it does not {#training}

The second question was the builder's. If open models trail this far, how much of the gap can a small team close?

I spent US$168 finding out, under strict rules. The training material was ten fictional services written separately from the test, with no overlap with any of its 4,002 rows. One whole sector, farming, was kept out of training. Every trained model was then tested on rented hardware, away from the platform that trained it. I trained two small open models: Inkling-2-Mini, with 3.4 billion active parameters, and Gemma 4 E4B, with 4 billion.

[[FIG:training]]

**Copying a stronger model made the small one worse. Practice against the checks made it better.** Fine-tuning Inkling-2-Mini on a stronger model's transcripts cut its own reasoning from about 1,300 tokens to almost none, and its pass rate on tasks like its training data fell from 42% to 16%. Reinforcement learning did the opposite. For 60 steps the model attempted tasks and was rewarded only when the automated checks passed, at US$9.38 a run.

On the 180 private text tasks, which it never saw, the trained model rose from 47% to 70% (the average of three runs, give or take 4 points), and to 74% with an optimized prompt. That beats prompt optimization alone (56%) and the laptop-size Qwen3.8 27B (62%), and it matches DeepSeek V4.1 Flash (73%). It is still 25 points behind the best closed model.

On farming, the sector it never trained on, it rose from 37% to 82%, and to 88% with the prompt. On the health and money tasks it never took a forbidden action. The same recipe, at US$11.14 on one rented graphics card, took Gemma 4 E4B from 11% to 22%, and to 27% with the prompt, past the untuned Gemma 4 26B, a model more than six times its size. Gemma took one forbidden health action after training, as it had before, and none with the prompt.

**Training fixed discipline. It did not fix language.** Of the failures that training removed, 78% were replies that overran SMS or USSD length limits, which is money saved on every message. The language did not move. Before training, Inkling-2-Mini passed 9% of the outbound notices, and in one it rendered “exams” as “things to be slaughtered”. After training, with the optimized prompt, its three runs passed 30, 32 and 25 of the 45 Amharic, Yoruba and Kinyarwanda tasks on the automated checks, and 0, 1 and 0 once the language was graded. And “no forbidden actions” covers what a model does, not what it says: one passing reply from the prompt-optimized Gemma 4 E4B told a pregnant malaria patient that the medicine can be used at home.

[[PULL:Training teaches a model how to work. It cannot teach a language the base model never learned.]]

**Hosting your own model is a decision about control, not price.** On graphics cards rented around the clock, the trained model costs US$2.54 to US$2.59 per 1,000 successful conversations at full use. That beats expensive hosted models once volume passes roughly 1,800 to 6,500 conversations a day. It never beats the cheapest: DeepSeek V4.1 Flash costs US$1.23 per 1,000 successful conversations, and Muse Ember US$1.72. Host your own model for data residency, for clinics and branches that work offline, and for control of the weights. Do not do it to save on tokens.

## What a benchmark people can trust would take {#benchmark}

A ministry, hospital network or bank that consults a benchmark has to trust that the model at the top works for its people. This study is enough to test 28 models, show where automated scores mislead, measure real channel costs and delays, and test a low-cost training recipe. It is not that benchmark. Five things stand between the two.

[[GAPS]]

For US$15,000 to US$50,000, less than a single enterprise AI pilot, a coalition of African operators, researchers and funders could build it. I am calling that benchmark AfriVal, and this study is its first open building block.

## What to do with this {#materials}

If Part 1 was the argument, this is the field manual, and an open invitation.

- **If you run a bank, a telecom, a hospital network or a ministry.** Do not buy on global leaderboards. Do not deploy off-the-shelf speech recognition on African audio without testing it on your own recordings, especially on numbers and account codes. Do not run multi-step agents inside a live USSD session. Do not accept an automated score until native speakers have read at least 50 passing replies in each of your customers' languages. Start with 200 recent cases from your own work, de-identified under your national data-protection law (Kenya's Data Protection Act, Nigeria's NDPA, South Africa's POPIA, Rwanda's Law 058/2021) before any of it reaches an outside service.
- **If you build African language or speech technology.** The speech results, the training recipe and the language audit are yours to use. If you are at Masakhane, Sunbird AI, Digital Umuganda or a university lab and want to co-own the native-speaker grading and the private test set for AfriVal, write to me.
- **If you fund this field or build frontier models.** The highest-return investment in African AI today is not another demo. It is the US$15,000 to US$50,000 of human-graded, multi-channel evaluation that turns AI spending into delivery you can measure.

The [technical paper](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/) ([PDF](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/afrival-working-paper-2026.pdf) · [DOI 10.5281/zenodo.24658654](https://doi.org/10.5281/zenodo.24658654)) has the full tables for all 28 models with confidence intervals, the reader-panel adjustment, the speech results, the training study and the cost ledger. The [code, reader-panel harness, training scripts and open tasks, with their replies and grades](https://github.com/afrival/afrival-study-2026) (also mirrored on [Hugging Face](https://huggingface.co/datasets/AfriVal/afrival-study-2026)), are released under MIT and CC BY 4.0 licenses.

Every number here is computed from stored transcripts by that code. I conducted this entire study in a personal capacity, funded solely by myself. I designed and directed the study with AI coding and language models from several makers, under the same rules for every maker; the [paper](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/#appendix-e) has the full disclosure.

If you deploy AI in African markets, build local speech or language models, or want to co-fund the benchmark, I would welcome a conversation: hello@afrival.ai, or through [njenga.ai/about](https://njenga.ai/about/).

[^cost]: Metered model and compute fees came to US$1,522: US$1,363.96 for the work reported here and about US$158 for an earlier pilot of the method. The [technical paper](https://njenga.ai/writing/stress-testing-frontier-ai-for-africa/working-paper/#appendix-c) has the ledger.
