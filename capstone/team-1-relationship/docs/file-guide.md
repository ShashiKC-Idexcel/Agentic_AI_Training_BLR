# File guide - what each file does and what the panel may ask

Read with the code open. Every team member should be able to answer the "Ask" line for every file.

## Deployment

| File | What it does | Ask |
|---|---|---|
| `template.yml` | Four resources: MCP Runtime, Gateway, Gateway target, Agent Runtime. No IAM roles (the account is at its limit); `RuntimeRoleArn` is shared. All three session timeouts are 3600 s. | Why does `AgentRuntime` `DependsOn` the gateway target? (Tools load once at cold start; the target must exist first.) |
| `build_and_deploy.sh` | Builds two zips for Linux ARM64 / Python 3.13, uploads them under a timestamped S3 key, runs `sam deploy`. | Why ARM64 flags? (Without them pip builds Windows/x86 wheels and the runtime fails to start - `NotStabilized`.) Why a timestamp in the key? (A reused key deploys "successfully" and changes nothing.) |
| `.env` (from `.env.example`) | The ONE settings file: team values, AWS profile/region, model, guardrail, bucket, runtime role, LOS URL, token. Every script reads only this file. Git-ignored. | Why one file? (Three files meant duplicated values - `TEAM_PREFIX` was in two of them - and unclear precedence.) |
| `src/agent/requirements.txt` | Pins `bedrock-agentcore==1.23.0`, `strands-agents==1.55.1`, `mcp-proxy-for-aws==1.8.0`. | Why pinned? (Unpinned, `mcp-proxy-for-aws` 2.x dropped `sse_read_timeout` and the runtime crashed on start.) |

## Agent

| File | What it does | Ask |
|---|---|---|
| `src/agent/main.py` | Runtime entrypoint. Loads tools from the gateway at cold start; per message builds `invocation_state` (`authToken`, `sessionId`, a new `requestId`), creates the agent with `AuthTokenHook`, streams `thinking`/`chunk`/`done`, keeps conversation history per session. | Why a new `requestId` per message? (It is the turn id the confirmation gate checks.) Why can't the model choose the token? (The hook overwrites `auth_token`/`session_id`/`request_id` in every tool call.) |
| `src/agent/prompts/system_prompt.txt` | Rules: answer only from tools, never guess IDs, writes only on request with preview + confirm, "sign in again" only for a real token error, never ask for a token, refuse out-of-scope. | What stops a write as a side effect of a question? (The prompt rule, and the gate - nothing writes without a token from an earlier turn.) |

## MCP server

| File | What it does | Ask |
|---|---|---|
| `src/mcp/server.py` | Imports every tool module so `@mcp.tool()` registers them, serves streamable HTTP on port 8000 `/mcp`. | Why import modules you never call? (Registration happens on import.) |
| `src/mcp/mcp_instance.py` | The shared `FastMCP` instance (`stateless_http=True`) and the instructions sent to every client. | What do the instructions say about IDs? (Relationship ID vs `relationshipNoteId`; `createdBy` is a user ID, not a name.) |
| `src/mcp/tools/read_tools.py` | `token_check`, `get_relationship_notes`, `get_relationship`, `search_relationships`, `list_relationship_profiles`; `_base_url()` adds `/relationship` to the shared host; `_friendly_error` maps 401/403/404/5xx. | Why does the URL have `/relationship/relationships`? (Service prefix + route; adding the prefix twice gave 403.) |
| `src/mcp/tools/crud_tools.py` | The confirmation gate; `_send` (no token -> error, write timeout -> "may or may not have been saved", 400/409/422 -> LOS's reason); `create_relationship`, `update_relationship` (duplicate check, profile lookup, read-back after PUT, refuses individual/EIN records). | Walk through the gate. (Below.) Why read back after the PUT? (LOS answers 200 even when it stored nothing.) |
| `src/mcp/tools/relationship_note_crud.py` | Create / update / delete a note. Note text is sent as percent-encoded HTML. Update refuses notes with attached contacts (`recipients`) or files, because the PUT would remove them. | Why refuse notes with recipients? (The PUT replaces the note's contacts with what we send.) |
| `src/mcp/tools/relationship_payload.py` | Builds the full create body and the PUT body the Relationship page sends (merge changes onto the current record, reshape fields the GET returns differently). | Why always send `ein: null`? (The PUT keeps an EIN only if encrypted; we can't, so the update tool refuses records that have one.) |

## The confirmation gate vs production

| | Ours (`crud_tools.confirmation_gate`) | Production (`collateral_agent_src/.../cl_crud_tools.py` `_confirmation_gate`) |
|---|---|---|
| Bound to arguments | Yes | Yes |
| Bound to conversation | `session_id` | `userId` |
| Bound to turn | Yes - token carries the issuing turn hash; rejected in that same turn | Yes - same idea |
| Expiry | No | Issue time inside the token |
| No turn available (local Inspector) | Bound to arguments only | Falls back to `confirmed=true` |

Why it matters: without the turn check, the model could preview and confirm in one turn, on the user's behalf.

## Tests, evals, UI

| File | What it does |
|---|---|
| `src/tests/test_starter.py` | Starter checks: tools registered, take `auth_token`, have descriptions, prompt filled in. |
| `src/tests/test_tools.py` | One group per tool with LOS faked at the `httpx` level; the gate (same turn rejected, later turn accepted, other conversation / changed details / forged tokens rejected). |
| `src/tests/test_project.py` | 5+ eval presets incl. confirm and change-before-confirm; no JWTs/AWS keys in code; logs never include token or body. |
| `src/evals/relationship_capstone_agent.json` | 5 read/safety presets + 2 write presets with expected behaviour. |
| `src/evals/run_presets.py` | Runs the presets against the deployed agent (`--include-writes` for the write ones). |
| `src/ui.py` | Local Streamlit chat UI for the deployed agent. Not deployed. |
| `docs/connection-diagram.md` | Every hop and credential, plus a real log trace. |
| `docs/evals.md` | The eval presets in plain words. |
| `setup/make_pywin32_stub.py` | Windows build helper: empty `pywin32` wheel so pip can build the Linux packages. |
