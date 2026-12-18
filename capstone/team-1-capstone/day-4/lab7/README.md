# Lab 7 - Package the agent - 45 min

**Goal:** understand the entrypoint by writing a tiny one (**on your own**), then - **as a capstone team** - move your
tools into the team's [capstone starter](../../capstone/starter/README.md), the zip-package template every team deploys with.

## Part A - a bare entrypoint by hand (15 min) - individual - Claude Code: 🚫 Off

Write `participants/<YOUR_NAME>/agent/hello_runtime.py` yourself (~15 lines): a `BedrockAgentCoreApp` with one
`@app.entrypoint` async generator that yields `{"type": "thinking"}`, then the prompt back as two `chunk` events,
then `{"type": "done"}`. Run it and call it:

```bash
cd participants/<YOUR_NAME>/agent
python hello_runtime.py                 # leave it running; in a second terminal:
curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi"}'
```

Shape reference: [docs/05-runtime-in-poc.md](../../docs/05-runtime-in-poc.md#the-entrypoint), practice `ex05` part 3.

## Part B - into the starter (30 min) - capstone team - Claude Code: 🛠 Builder

One capstone folder per team: agree who holds `teams/<TEAM_PREFIX>/capstone` (the trainer will tell you how to share
it). Every member adds their own Lab 5 read tool and reviews the others'.

1. Copy the starter and set your team's `TEAM_PREFIX` in `config.env` (bucket, roles and URLs come from `bootcamp.env`):
   ```bash
   cp -r capstone/starter teams/<TEAM_PREFIX>/capstone
   cd teams/<TEAM_PREFIX>/capstone && cp config.env.example config.env
   ```
2. Read `agent/main.py` and compare it with your `hello_runtime.py`: where does the token enter invocation state?
   Where does the model get its cross-account session? (Answer from the code, not Claude Code.)
3. Each member moves their own Lab 5 read tool into `mcp/tools/read_tools.py` (Claude Code may do the moving; you review).
   Fill in `<DOMAIN>` in `agent/prompts/system_prompt.txt` and `mcp/mcp_instance.py`.
4. Run locally and test:
   ```bash
   python mcp/server.py            # MCP Inspector -> http://localhost:8000/mcp
   pytest tests -q
   ./build_and_deploy.sh --build-only
   ```

## Done when

- [ ] Your hand-written `hello_runtime.py` streams events
- [ ] Your read tools run in the starter's MCP server; `pytest tests -q` passes
- [ ] `--build-only` produces both zips
- [ ] Checkpoint answered

## Checkpoint (`participants/<YOUR_NAME>/notes/day-4.md`, no Claude Code)

1. What's in `payload` and what's in `context`?
2. Point to the line in the starter's `main.py` where the token enters invocation state, and the line that gives
   `AuthTokenHook` the snake_case `auth_token`.
3. Why must the entrypoint be an async generator?
