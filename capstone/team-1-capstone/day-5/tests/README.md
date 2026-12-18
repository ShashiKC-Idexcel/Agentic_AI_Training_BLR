# Smoke tests and eval presets

**Claude Code: 🛠 Builder** - but you write the *expected behaviour* yourself; Claude Code only turns it into code.

## Smoke tests - one per connection

| Connection | What the test proves |
|---|---|
| Agent -> model | Cross-account session works; one tiny Converse call returns text |
| Tool -> LOS API | One read call with a valid token returns 200 (and 401 is turned into a clear message) |
| Agent -> MCP / gateway | The expected tools are listed |
| Client -> runtime | One invocation streams `thinking`, `chunk`, `done` |

Unit tests mock the LOS client (practice `ex10_mocking.py` shows how); smoke tests hit the real POC.
Reference: `collateral_agent_src/tests/conftest.py`.

## Eval presets

Turn your 5 tricky questions from Lab 4 into presets, like `collateral_agent_src/eval_configs/*.json`:
question + expected behaviour (right tool, refusal, asks instead of guessing, names the source).

## Steps

1. Write the 4 smoke-test descriptions and 5 preset expectations **in your own words** in `participants/<YOUR_NAME>/notes/day-5.md`.
2. Brief Claude Code to turn them into pytest tests and an eval config.
3. For every test it writes, check: does the assertion actually prove the thing? (A test that asserts `response is not None` proves nothing.)
4. Run them. Fix, redeploy, re-run.
