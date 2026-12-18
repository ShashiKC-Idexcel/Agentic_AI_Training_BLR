# Lab 3 - Tool that calls a LOS API - 60 min

**Goal:** replace one Lab 2 fake tool with a **read** tool that calls a real LOS API from the POC agents account,
with the tenant token injected by `AuthTokenHook`, never supplied by the model.

**Before you start:** your `TENANT_TOKEN` in `.env` (the LOS URL is already in `bootcamp.env`), plus the trainer's API list for your domain.

## Part A - wire the token yourself (35 min) - Claude Code: 💡 Tutor

You write this. Claude Code may explain and point to reference code, not write it.

1. Read `AuthTokenHook` in `los_agents_common/agentcore/hooks.py` (about 40 lines). **Predict:** if the model put
   `authToken: "abc"` in a tool call, what would your tool receive?
2. Write one tool `get_<thing>(<id>: str, authToken: str = "")` that calls one endpoint with `requests`:
   base URL from env, token in the `Authorization` header, `timeout=10`.
3. Register `AuthTokenHook()` on the agent and pass the token as invocation state - see how
   `collateral_agent_src/src/agentcore/crud/cl_crud_agent_main.py` does it.
4. Ask a question only real data can answer. Then try an ID that doesn't exist.
5. Add clear messages for 401 / 404 / timeout (practice `ex07` has `friendly_error`).

## Part B - more tools (20 min) - Claude Code: 🛠 Builder

Brief Claude Code to add **one more** read tool for another endpoint, following *your* Part A tool.
Review with the [checklist](../../docs/07-claude-code.md#review-checklist-before-you-run-anything) and answer the
questions it asks you about the code.

## Done when

- [ ] A real LOS answer comes back through your hand-written tool
- [ ] The token is not in the prompt, the tool description, or any log line
- [ ] 404 and 401 produce clear messages to the model
- [ ] Checkpoint answered

## Checkpoint (`participants/<YOUR_NAME>/notes/day-2.md`, no Claude Code)

1. Trace the token from the caller to the LOS API in 4 steps.
2. What was your answer to the prediction in step A1, and were you right?
3. What does the model see on a 401 from your tool, and why does that wording matter?

Hints: [hints.md](hints.md)
