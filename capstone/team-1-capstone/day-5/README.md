# Day 5 - Logs, debugging, tests & capstone

**Read first:** [06-logs-and-debugging](../docs/06-logs-and-debugging.md), [08-global-assist-patterns](../docs/08-global-assist-patterns.md#monitoring)

| Time | Mins | Session | Type | Claude Code |
|---|---|---|---|---|
| 10:00 | 30 | Short recap + 20-question final test | Recap & Test | - |
| 10:30 | 30 | Logs & monitoring of the deployed agent | Theory | - |
| 11:00 | 45 | [Debug clinic](debug/README.md) + [smoke tests & evals](tests/README.md) | Hands-on | 💡 debugging, 🛠 tests |
| 11:45 | 60 | [Capstone demos](../capstone/README.md) | Assessment | - |
| 12:45 | 15 | Close & clean-up | Wrap-up | - |

## Tasks

- [ ] Follow one request of your deployed agent through every log group
- [ ] Fix the trainer's 3 planted faults from the logs - root cause written for each
- [ ] Smoke test per connection + 5 eval presets, reviewed
- [ ] Capstone demo
- [ ] Delete your stacks in the POC agents account
- [ ] **End of day:** `python setup/check_day.py 5` - fix any FAIL, then post the summary line in the bootcamp channel

## Achieved today

You can trace every hop of your deployed agent in the logs, fix broken connections yourself, and demo a working,
tested agent - and you know how POC work moves to the real pipeline (owned by the core team).

## After the bootcamp (30 days)

Build one more connection on your domain - this time with Claude Code as a Builder - and walk the team through
it in office hours. You should be able to explain every line.
