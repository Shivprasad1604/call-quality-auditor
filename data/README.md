# The data

All 30 calls are invented. Tarangvan Bank, its customers, agents, amounts and ID numbers do not exist.

The specification first named the bank "Suryoday Nagar Bank". A web check found a real, listed Suryoday Small Finance Bank, so the name was changed to Tarangvan Bank, for which the search found no match.

| Folder | Calls | Written by | Used for |
|---|---|---|---|
| `dev/` | 12 | AI, in the builder session | Building and fixing the system |
| `test/` | 18 | AI, in a separate isolated session that did not see the code, prompts or dev calls | Measuring only |

- Each call was written individually, not made from a template with swapped names.
- File names and IDs are random and do not hint at the answer.
- `labels/*.csv` holds the expected answers. They were written and committed before the system ran on those calls.
- `labels/test.lock` holds SHA-256 hashes of the test calls and answers. The evaluation refuses to run if they changed.
- **`reviewed_by_human` is the honest status of each label.** "no" means the label is still an AI proposal. Run `python -m evaluation.review_labels --split dev` (then `--split test`) to review them.
