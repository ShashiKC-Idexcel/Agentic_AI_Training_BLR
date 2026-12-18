# Day 2 - Connecting agents to LOS resources

**Read first:** [03-los-connection](../docs/03-los-connection.md)

| Time | Mins | Session | Type | Claude Code |
|---|---|---|---|---|
| 10:00 | 30 | Recap Day 1 + 5-question test | Recap & Test | - |
| 10:30 | 30 | How an agent reaches LOS data (token path, secrets, prompt injection) | Theory | - |
| 11:00 | 60 | [Lab 3 - Tool that calls a LOS API](lab3/README.md) | Hands-on | 💡 Part A, 🛠 Part B |
| 12:00 | 45 | [Lab 4 - Prompt, tool descriptions & guardrails](lab4/README.md) | Hands-on | 💡 Tutor |
| 12:45 | 15 | Wrap-up + capstone domain | Wrap-up | - |

**Stretch (early finishers):** [Lab 3b - Embed and retrieve](lab3b/README.md) - how Global Assist searches help docs and policies.

## Tasks

- [ ] Explain the token path: caller -> invocation state -> `AuthTokenHook` -> tool -> LOS API
- [ ] Lab 3: your hand-written tool returns **real** LOS data; one more tool added with Claude Code and reviewed
- [ ] Lab 4: 5/5 tricky questions handled correctly
- [ ] Checkpoints in `participants/<YOUR_NAME>/notes/day-2.md`
- [ ] Team confirms its capstone domain (relationship, loan, collateral, covenant, risk rating) and its read + write APIs
- [ ] **End of day:** `python setup/check_day.py 2` - fix any FAIL, then post the summary line in the bootcamp channel

## Achieved today

Your agent reads real LOS data through a tool that forwards the tenant token, and stays inside its rules
(scope, refusals, no guessing). You've used Claude Code as a tutor and as a builder - and reviewed its code.

## Homework

- For your team's domain ([capstone](../capstone/README.md)): list the 3-5 read APIs and the create / update APIs;
  write the tool descriptions yourself.
- Practice `ex07_errors_retries.py` and `ex11_chunk_and_rank.py`.
- Lab 3b if not done in class.
