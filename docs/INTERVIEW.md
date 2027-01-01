# Interview guide

Read this with the code open. Goal: explain any file in a minute and change it live.

## The one-sentence design

**The small model reads, the code decides.** The model answers "which line contains an OTP request?" Code answers "is that a failure, what is the score, and who should look first?"

## What each file does

| File | Job |
|---|---|
| `config/policy.yaml` | The invented bank rules, in plain words. The model sees these words. |
| `config/checklist.yaml` | Items, weights, which are critical, risk bands. |
| `config/signals.yaml` | Exact wording patterns in English, Hinglish and Hindi. |
| `config/settings.yaml` | Model name, context size, timeouts. |
| `auditor/loader.py` | JSON, CSV or TXT into one `Call`. Clear errors for bad files. |
| `auditor/schema.py` | The shape of a call and a result (Pydantic). |
| `auditor/config.py` | Reads the YAML and checks it was edited sensibly. |
| `auditor/signals.py` | Runs the patterns, sentence by sentence. |
| `auditor/questions.py` | The narrow model questions and the checks on every answer. |
| `auditor/model_client.py` | Talks to Ollama: retry, timeout, cache, token count. |
| `auditor/facts.py` | Combines signals and model. Asks a focused question when they disagree. |
| `auditor/decide.py` | One small function per checklist item. |
| `auditor/score.py` | Score, range, risk, review order, common problems. |
| `auditor/pipeline.py` | Connects the steps for one call. |
| `auditor/privacy.py` | Hides long numbers and OTPs before display. |
| `auditor/storage.py` | Saves results and human decisions as JSON. |
| `auditor/coaching.py` | Facts per agent. The model may only phrase them. |
| `auditor/cli.py` | Commands. |
| `app.py` | One short function per web page. |
| `views.py` | Prepares page data: counts, chart bands, heatmap, the signature strip. |
| `templates/_ui.html` | Reusable pieces: badge, score meter, strip, icon. |
| `static/style.css` | All colours and sizes are variables at the top. |
| `static/js/theme.js` | Sets dark or light before the page is drawn. |
| `static/js/app.js` | Movement and shortcuts only. Every number comes from Python. |
| `static/js/ambient.js` | The moving background. It shows no data, and it stops for people who ask for less motion. |
| `evaluation/` | The only code that reads the labels. |

## One call through the system

1. `load_path` reads the file and numbers the turns 1, 2, 3...
2. `all_signals` returns facts such as `("date_of_birth", 4)`: a label and a turn number.
3. `Collector.collect` asks the model about the same facts, one narrow question at a time.
4. Both agree: the fact is sure. They disagree: `ask_confirm` shows the model only that line and its neighbours, and asks yes or no. Still unclear: the fact is doubtful.
5. `decide_item` runs the rule with every doubtful fact switched off and on. Same answer every time: use it. Different answers: `UNSURE`.
6. `score_call` does the arithmetic. `risk_and_reason` sets the band.
7. Evidence text is copied from the transcript by turn number. The model never writes a quote.

## How a web page request works (beginner page)

1. The browser asks for an address, such as `/problems`.
2. FastAPI finds the Python function marked `@app.get("/problems")` and runs it.
3. The function loads saved results and does all the counting.
4. Jinja2 opens `templates/problems.html` and fills the gaps: `{{ row.name }}` prints a value, `{% for %}` repeats a block.
5. The finished HTML goes back. The browser then asks for `/static/style.css` and applies the look.
6. A form with `method="post"` sends data to a function marked `@app.post`. That function saves it, then tells the browser to open a page again (a redirect).
7. While a live check runs, `app.js` asks the server for the page again every second and swaps in the new part. The bars pulse when the number of real model answers goes up, so the movement is not invented progress. Without JavaScript, a refresh tag reloads the page every 3 seconds instead.

**JavaScript for a Python person:** `const x = 1` makes a variable. `(a) => a + 1` is a `lambda`. `document.querySelector(".check")` finds a tag by its CSS name. `addEventListener("click", ...)` means "run this function when someone clicks". `fetch(address)` downloads a page, like `requests.get`. `async` and `await` wait for it without freezing the page.

**To explain `app.js`:** it has one block per feature, each with a heading comment. Follow one of them: clicking a timeline bar calls `toLine(number)`, which marks the bar, scrolls to the transcript line and opens the check that quotes it.

**10 HTML tags used most:** `a` link, `p` paragraph, `h1`-`h3` headings, `div` a box, `span` a bit of text, `section` part of a page, `ol`/`li` ordered list, `form` sends data, `select`/`option` drop-down, `table`/`tr`/`td` table.

**10 CSS properties used most:** `color` text colour, `background` fill, `padding` space inside, `margin` space outside, `display: grid` columns, `gap` space between columns, `border` line around, `font-size` text size, `font-weight` boldness, `max-width` widest allowed.

## 20 likely questions

1. **Why not one prompt: "score this call"?** Small models are weak at long multi-step judgement and arithmetic. You also could not see why it gave 72.
2. **Why both patterns and a model?** Patterns are exact but miss new wording. The model understands new wording but makes mistakes. Where they disagree is where to look harder. On the test calls this helped only a little: 112 of 126 right, against 110 for the model alone. It caught a CVV request the model missed, but it also lost one serious call the model alone had caught (TVB-M8ZT). I would say this openly and fix the follow-up question next.
3. **What does UNSURE mean?** The system could not decide, so a person must. It counts as right only when the answer key also says UNSURE.
4. **Can the model invent evidence?** No. It returns a line number. Code checks that the line exists and who said it, then copies the text.
5. **What if the model returns broken JSON?** One retry that says what was wrong, then UNSURE.
6. **Why does the score show a range?** UNSURE items could still pass or fail. One number would hide that.
7. **Why can a call score 80 and be high risk?** One critical failure, such as asking for an OTP, matters more than a good average.
8. **How is verification decided?** Find the turn where the customer has answered a second identifier. Find the first turn where account details were shared. Compare the two numbers.
9. **How do you stop prompt injection?** The transcript is marked as data, the model can only return line numbers and fixed categories, and code makes the decision. There is a test for it.
10. **How do you know you did not hard-code answers?** Tests search the code for call IDs and sample sentences, and check that changing the facts changes the answers while changing names does not.
11. **Why is the test set in a separate session?** The writer of the exam should not know how the system works, and the builder should not know the exam. A hash lock proves it did not change.
12. **Who wrote the labels?** AI proposed them. The `reviewed_by_human` column says which ones I have checked.
13. **Why this model?** See `results/model_comparison.json`: measured on dev calls only.
14. **Why set the context size?** Ollama can silently drop text that does not fit. The code estimates the size first and refuses to send a prompt that is too long.
15. **What about a two-hour call?** It is split into overlapping windows. Turn numbers never change.
16. **Why no database?** 30 calls fit in JSON files that anyone can open. At 20,000 calls a day I would use PostgreSQL.
17. **Why no React or agent framework?** Python builds every page and does every calculation. Plain JavaScript files add search, the timeline, the theme switch and the background. The pages still open and work without it.
18. **What is the most dangerous mistake?** A serious problem marked low risk. It is measured separately as "missed".
19. **How would it improve over time?** Priya's "Change decision" notes are saved separately. They become new labelled examples.
20. **Is the policy real?** No. It is invented for the demo and is not legal advice.

## 5 live changes to practise

Weights only need `python -m auditor.cli rescore` (instant). Anything that changes what is asked needs `python -m auditor.cli audit data/dev/<one file>`.

1. **Change a weight.** `config/checklist.yaml`, item C5, `weight: 15` to `30`. Run `rescore`.
2. **Require 3 identifiers.** `config/policy.yaml`, `verification: min_identifiers: 3`. Audit one call.
3. **Add a disclosure.** `config/policy.yaml`, under `every_call`, add `survey: "the agent mentions the feedback survey"`. No pattern is needed; the model looks for it.
4. **Add a yes/no item.** `config/checklist.yaml`, remove the `#` signs from the C8 example at the bottom.
5. **Stricter review.** `config/checklist.yaml`, `review_below_score: 70` to `85`. Run `rescore`.

After any change run `python -m pytest`. Changes 1, 4 and 5 keep all tests passing. **Changes 2 and 3 make some tests fail, and that is correct:** the policy became stricter, so the "good call" in the tests no longer follows it. Say that, and explain that a real policy change would update the example call too. Undo a practice change with `git checkout config`.
