# Call Quality Auditor: rules for any AI assistant working here

Full specification: `PROMPT.md`. These rules must never be broken.

1. **No predetermined answers.** Pipeline code never branches on a call ID, file name, agent name or exact sample sentence, and never reads labels. Only `evaluation/` reads labels.
2. **No invented evidence.** The model returns turn numbers, never quotes. Code copies the quote.
3. **No AI arithmetic.** Scores, counts, rates, costs and rankings are calculated in Python.
4. **No silent guessing.** Missing, invalid or contradictory model output becomes `UNSURE`.
5. **No fake numbers.** Every published number comes from a results file made by a real run. Otherwise write "not measured".
6. **No peeking.** The builder does not open `data/test/` or `data/labels/test.csv` before the frozen test run, and never tunes on test results.
7. **No reuse of earlier projects** (CallGuard or any other repository).
8. **Synthetic data only.**
9. **No secrets in the repo.** Use `.env`; commit only `.env.example`.
10. **Honest git history.** Small real commits. Never backdate, fake or squash.
11. **Do not guess library or model facts.** Check them.
12. **Simple over clever.** No agent frameworks, no JavaScript. Pipeline and app under about 1,500 lines.

Main principle: **the small model reads, the code decides.**
