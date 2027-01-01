# Decisions

| # | Decision | Alternatives | Reason |
|---|---|---|---|
| 1 | The small model reads, the code decides | One prompt that scores the whole call | Small models are weak at multi-step judgement and arithmetic, and nobody can check a bare "72" |
| 2 | The model returns line numbers, never quotes | Let it quote | It could invent a quote. Code copies the text, so the evidence is always real |
| 3 | Patterns and model both look; a focused question settles disagreement | Trust one of them | Patterns miss new wording, the model makes mistakes. Disagreement shows where to look harder |
| 4 | Doubtful lines are tried both ways; if the answer changes, it is UNSURE | A confidence percentage | A model's own confidence is not a real probability |
| 5 | Show a score range when items are UNSURE | One number | One number would hide what we do not know |
| 6 | Any critical failure is High risk, whatever the score | Rank by score only | Asking for an OTP is serious even in a call that scores 90 |
| 7 | A critical item that is PARTIAL is at least "Needs review" | Treat it as low risk | A missed serious problem costs Priya more than one extra review |
| 8 | C3 is PARTIAL from half of the needed disclosures, FAIL below half | FAIL for any missing one | Separates "forgot one" from "skipped most". It is one number in `policy.yaml` |
| 9 | A false sales claim is a FAIL even if corrected later | PASS with a note | The customer heard it. The reviewer can weigh the correction |
| 10 | Bank renamed from Suryoday Nagar Bank to Tarangvan Bank | Keep the name | A web search on 31 Dec 2026 found a real, listed Suryoday Small Finance Bank and no Tarangvan Bank |
| 11 | `evaluate` runs as a separate program | Import it from the CLI | The auditor package must never touch the labels |
| 12 | The lock covers the test calls and answers, but not the `reviewed_by_human` column | Lock the whole file | A person can confirm a label later without breaking the lock; changing an answer still breaks it |
| 13 | Added `rescore`, which applies new weights without the model | Rerun every call | The cache is tied to the config, so a weight change would otherwise cost a full model run |
| 14 | The transcript goes first in every prompt, the question last | Question first | Ollama can reuse its work on the shared beginning, which makes later questions faster |
| 15 | Ollama called with Python's standard library | The `ollama` package | One less dependency, and the request is visible |
| 16 | JSON files, no database | SQLite, PostgreSQL | 30 calls. Easy to open and explain |
| 17 | HTML from Python, plus one small plain JavaScript file | React, a build step | My first rule was no JavaScript at all. I changed it on 1 January 2027 for the redesign, because search, the theme switch and the timeline need it. It has no framework and calculates no results. The pages still work without it, and a browser rule blocks any script that is not ours |
| 18 | Uploads never use saved model answers | Use the cache | A live check must be live |
| 19 | qwen3 4B Instruct | gemma3 4B, llama3.2 3B | On 5 dev calls (35 decisions) with both sources: qwen3 32 right, gemma3 31, llama3.2 26. gemma3 was also about nine times slower on this laptop. See `results/model_comparison.json` |
| 20 | A model "no" cannot dismiss exact wording on critical items; the line becomes doubtful | Let the model overrule the pattern | A small model can talk itself out of an OTP request that is there in plain words |
| 21 | Code picks the coaching topic, the model only words it | Let the model choose | It picked minor topics. A note with a number in it, or without the topic name, is replaced by a template |
| 22 | Each call gets a signature strip: one bar per line, agent above, customer below, problems in colour | An audio waveform | There is no audio. The strip is drawn from the real transcript, and the page says that height means text length |
| 23 | A recording notice matched by code is final, like a greeting | Let the model dispute it | It is a fixed phrase. The model kept rejecting "on a recorded line". Found by a live-model test, not by the test calls. It can only settle cases that were UNSURE |
| 24 | Published results are in `results/published/`, not `results/public/` as the specification says | Keep the name | The first deployment showed no calls: Vercel left the folder named `public` out of the app |
