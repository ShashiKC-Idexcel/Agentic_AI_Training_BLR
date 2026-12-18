# Day 4 - Running the agent in the POC account

**Read first:** [05-runtime-in-poc](../docs/05-runtime-in-poc.md)

| Time | Mins | Session | Type | Claude Code |
|---|---|---|---|---|
| 10:00 | 30 | Recap Day 3 + 5-question test | Recap & Test | - |
| 10:30 | 30 | Runtime, memory & what gets deployed | Theory | - |
| 11:00 | 45 | [Lab 7 - Package the agent](lab7/README.md) | Hands-on | 🚫 Part A, 🛠 Part B |
| 11:45 | 60 | [Lab 8 - Deploy & connect end to end](lab8/README.md) | Hands-on | 🛠 Builder, commands by hand |
| 12:45 | 15 | Status round | Wrap-up | - |

Lab 7 Part A is individual; Lab 7 Part B and Lab 8 are your **capstone team's** build - one stack per team.
All deployments go to **Idexcel_Customers (614414489128)** with your team prefix. Nothing in the dev pipeline changes.

## Tasks

- [ ] Explain payload vs context, and which permission lets the runtime reach the model
- [ ] Lab 7 (you): hand-written `hello_runtime.py` streams
- [ ] Lab 7 (team): every member's tool moved into the team's [capstone starter](../capstone/starter/README.md); tests pass
- [ ] Lab 8 (team): `<TEAM_PREFIX>-capstone` deployed with `build_and_deploy.sh`; end-to-end answer; first write tool works through preview -> confirm
- [ ] Checkpoints in `participants/<YOUR_NAME>/notes/day-4.md`
- [ ] **End of day:** `python setup/check_day.py 4` - fix any FAIL, then post the summary line in the bootcamp channel

## Achieved today

Your agent runs on AgentCore Runtime in the POC account, uses Sonnet 4.6 through the cross-account role and its MCP
tools, and is called end to end - without touching the dev pipeline.

## Homework

- Get the capstone to "works end to end".
- Write 5 test questions with expected behaviour; draft 5 eval presets with Claude Code.
