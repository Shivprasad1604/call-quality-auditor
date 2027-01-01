# Call Quality Auditor

It reads bank call transcripts, scores each one against a checklist, and shows a quality lead which calls to open first and which line to look at.

**Public dashboard:** <https://call-quality-auditor.vercel.app> | **Video:** _link to be added_

![Audit overview: every call, ranked by risk](docs/images/home.png)

![Conversation inspector: the timeline, the transcript and the evidence](docs/images/inspector.png)

> Tarangvan Bank, its policy, its agents, its customers and all 30 calls are invented. The policy is not legal or RBI advice.

## The problem

Priya leads quality at a bank's call centre. Agents make 20,000 calls a day, and her team can listen to only a small part. So an agent who skips verification, hides a fee or asks for an OTP may never be noticed.

She does not need an AI verdict. She needs a short list of calls worth her time, the exact line to look at, and a clear sign when the system is not sure.

## Run it

```
docker compose up
```

Open <http://localhost:8000>. Saved results show straight away. The first start downloads a 2.5 GB model in the background, and new checks work once it finishes. The Ollama image also needs about 8.7 GB of disk.

**Checking a new call this way is slow:** 5 to 6 minutes for a short 7-line call on my laptop, because Docker uses only the processor. With an NVIDIA card, this is much faster (70 seconds after the first check):

```
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up
```

<details>
<summary>Without Docker (Windows, macOS, Linux)</summary>

Install Python 3.12 and [Ollama](https://ollama.com/download), then:

```
ollama pull qwen3:4b-instruct
python -m venv .venv
.venv\Scripts\activate            # Windows
source .venv/bin/activate         # macOS and Linux
pip install -r requirements-dev.txt
uvicorn app:app
```

Other commands:

```
pytest                                        # tests, no model needed
python -m auditor.cli --help                  # check a file or folder
python -m evaluation.evaluate --split dev     # compare with the answer key
```

</details>

## How it works

```mermaid
flowchart LR
    A[Transcript] --> B[Load and number the lines]
    B --> C[Word patterns]
    B --> D[Small model answers narrow questions<br/>with line numbers only]
    C --> E{Do they agree?}
    D --> E
    E -->|yes| F[Fact]
    E -->|no| G[One focused yes/no question]
    G --> F
    G -->|still unclear| H[UNSURE]
    F --> I[Code applies the checklist,<br/>copies the quote, adds the score]
    H --> I
    I --> J[Priya's queue]
```

**The small model reads, the code decides.** The model (Qwen3 4B Instruct, 4.02 billion parameters) runs locally through Ollama. It is asked things like "which lines ask for an OTP?" and may only answer with line numbers. Python does the rest.

| Item | Weight | Critical |
|---|---|---|
| Greeting | 10 | |
| Verification | 20 | yes |
| Mandatory disclosures | 20 | yes |
| Honest selling | 20 | yes |
| Resolution | 15 | |
| Protects secrets | 10 | yes |
| Professional conduct | 5 | |

Any critical FAIL makes a call High risk, whatever its score. Weights and wording are in `config/`, so they change without touching Python.

## Key decisions

| I chose | Instead of | Because |
|---|---|---|
| Model finds facts, code scores | One prompt that scores the call | Nobody can check a bare "72", and small models are weak at arithmetic |
| Model returns line numbers | Model returns quotes | A model can invent a quote. Code copies the real line |
| Patterns and model together | Only one | Patterns miss new wording, the model misses plain wording |
| UNSURE goes to a person | A confidence percentage | A model's own confidence is not a real probability |
| One local model | A cloud model or an agent framework | Transcripts stay on the machine, and every step can be explained |
| JSON files, HTML from Python and one plain JavaScript file | A database and React | Enough for 30 calls. Python makes every number; the script only adds movement and shortcuts |

The full list is in [docs/DECISIONS.md](docs/DECISIONS.md).

## Results

18 calls the system had never seen, 7 items each. The code was frozen before this first run and not tuned on its errors. One later fix came from a separate live-model test, not from these calls (`docs/ERRORS.md`).

| | Right | Wrong | UNSURE, but had a clear answer | Serious calls sent to Priya | Good calls marked High risk |
|---|---|---|---|---|---|
| **Final system** | **112 of 126 (89%)** | 14 | 0 | **8 of 9** | 0 of 9 |
| Small model only | 110 of 126 (87%) | 16 | 0 | 9 of 9 | 0 of 9 |
| Word patterns only | 81 of 126 (64%) | 27 | 18 | 9 of 9 | 4 of 9 |

**Combining the two helped only a little.** It got 2 more decisions right than the model alone and found 1 of the 2 requests for a secret (a CVV), where the model alone found neither. It also missed one serious call that the model alone caught.

| Item | Right, of 18 | | Language | Right |
|---|---|---|---|---|
| Greeting | 17 | | English | 39 of 42 |
| Verification | 13 | | Hinglish | 49 of 56 |
| Mandatory disclosures | 17 | | Hindi | 11 of 14 |
| Honest selling | 15 | | Mixed | 13 of 14 |
| Resolution | 16 | | | |
| Protects secrets | 17 | | | |
| Professional conduct | 17 | | | |

- **Evidence:** the right line was shown in 20 of 22 checked cases.
- **Stability:** three fresh repeats changed 0 of 126 decisions.
- **Dev calls:** 81 of 84. I improved the system on these calls, so this number is flattering.

**Read these numbers with care.** The set is small, and AI wrote both the calls and the answer key. **No person had reviewed any of the 126 answers when the test ran.** Source: `results/test_run_1.json`.

## Where it goes wrong

1. **A serious call was missed (TVB-M8ZT).** The agent offered a loan and hid the fee behind "Baaki terms and conditions apply". The follow-up question decided no product was offered, so the call was marked low risk.
2. **An OTP request was missed (TVB-C9QF).** "Woh 6 number wala OTP mujhe bol dijiye, main yahan daal deti hoon." My pattern skips "daal" (type in), and the model missed it too. The call still reached the queue, for a different reason.
3. **Vague consent passed (TVB-ZP27).** A distracted "okay, whatever it is" should have gone to a person.

All 14 errors came without a warning. Most share one cause: the system did not notice that a product was offered or an account detail was shared. Details are in [docs/ERRORS.md](docs/ERRORS.md).

## When the AI is wrong

- Every finding shows the real line, so Priya can check it in seconds.
- Bad, missing or contradictory model answers become UNSURE and go to a person. The score is then shown as a range.
- Priya can agree or disagree. Her decision is saved beside the result and never overwrites it.
- Nothing is sent to an agent or acted on automatically.
- **Not solved:** a problem that both the patterns and the model miss looks like a clean call. A team using this should also listen to a random sample of low-risk calls every day.

## Speed, cost and 20,000 calls a day

Measured on a laptop with a GTX 1650 (4 GB): median **21.6 seconds** per call, slowest 33.0. That is without Docker, with the whole model on the graphics card (`MODEL_NUM_GPU=99` in `.env`). Docker is slower: see `results/docker_check.txt`. There is no fee per call, because the model is local.

| For 20,000 calls a day | Estimate |
|---|---|
| Laptops like this one, busy 70% of the time | 8 |
| Electricity (120 W each, ₹8 per unit) | about ₹118 a day |
| Storage | about 41 GB a year |

These are calculated from the test run, not tested at that volume. Hardware and staff cost are not included.

People are the real limit. Half of the test calls went to review, but that set was built to be full of problems. At that rate, 10,000 calls a day would need opening, at 6 minutes each about 167 reviewers. The real rate is not measured. The queue is sorted so that the most serious calls come first.

The next step for that volume would be a job queue, a database and a server graphics card. I have not built those.

## What does not work yet, and what is next

- **Product offers and account details are missed too often.** Next: when one source sees them and the other does not, answer UNSURE.
- **Sarcasm** is often missed.
- **Transcripts only.** Audio was not done.
- **Not run:** comparison with a large model, and fine-tuning.
- **No login.** The full version is meant for one computer.
- **Next test:** real calls, labelled by real quality analysts.

## Data and labels

- 30 synthetic calls: 12 for development, 18 for the test, in English, Hinglish, Hindi and mixed.
- Labels were written with the calls, before the system ran on them.
- The test calls came from a separate AI session that was told not to look at the code, prompts or dev calls.
- A lock file detects any later change to the test calls or answers.
- `reviewed_by_human` in `data/labels/` shows which labels a person has checked. Any changed label is listed in [docs/LABEL_CHANGES.md](docs/LABEL_CHANGES.md).

## AI use

The code, calls, labels and drafts were written with Claude Code from my specification ([PROMPT.md](PROMPT.md)). The details, and the limits of this method, are in [docs/AI_USE.md](docs/AI_USE.md).

## Earlier work

I previously built CallGuard, a loan-collection call checker. This project was written from scratch with new code and data.

## Put the read-only dashboard on Vercel

1. Push this repository to GitHub.
2. On Vercel, choose **Add New > Project** and import it.
3. Add the environment variable `PUBLIC_MODE` = `1`, then deploy.
4. Open the link in a private window. It should say it is showing saved results.

## More

[Interview notes](docs/INTERVIEW.md) | [Demo script](docs/DEMO_SCRIPT.md) | [Error analysis](docs/ERRORS.md)
