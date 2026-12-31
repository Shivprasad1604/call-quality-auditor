# AI use

**Tool:** Claude Code (Anthropic), running Claude Opus 5.6.

| Part | What AI did | What I did |
|---|---|---|
| Specification | Followed it | Supplied `PROMPT.md`: the problem, rules, architecture, policy and checks |
| Code, tests, dashboard | Wrote the code from the specification | Set the rules it had to follow |
| 12 dev calls and labels | Wrote the calls and proposed the labels | Review status is in the `reviewed_by_human` column |
| 18 test calls and labels | Written by a separate, isolated AI session that was told not to open the code, prompts or dev calls | Review status is in the `reviewed_by_human` column |
| Documents | Drafted | To do: rewrite the problem and key decisions in the README in my own words |

**Inside the product:** a small open model, run locally through Ollama, reads the calls. No cloud AI is used, and no transcript leaves the computer.

**Limit of this method:** the calls, the labels and the code were all written by the same family of AI model. Separate sessions stop copying, but they may share blind spots. Real calls labelled by real quality analysts would be a stronger test.
