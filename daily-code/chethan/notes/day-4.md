# Day 4 - Lab 7: Package the agent

Line numbers refer to `teams/team-4/capstone/agent/main.py` unless a file is named.

## Part A - hello_runtime.py

`participants/chethan/agent/hello_runtime.py` streams `thinking`, two `chunk` events and `done`.
`curl -N` against `http://localhost:8080/invocations` showed each event as a `data: {...}` line.

## Part B - reading the starter's main.py

Compared with `hello_runtime.py`, the starter's entrypoint has the same shape: an `@app.entrypoint`
async generator that yields events. It differs in that it builds a real agent and streams the model's
output instead of yielding fixed events.

**Where does the model get its cross-account session?**
`create_agent(...)` (line 41) builds a `BedrockModel` through `create_bedrock_model()` in
`los_agents_common/agentcore/session.py`. That calls `get_bedrock_session()` in `bedrock_session.py`,
which reads the `CROSS_ACCOUNT_ROLE` environment variable (line 91) and calls `sts.assume_role(...)`
(line 105). It is the same `assume_role` I wrote in Lab 1's `model_account_session()`, driven by an
environment variable.

## Checkpoint

### 1. What's in `payload` and what's in `context`?

- `payload` is the request body from the caller. The comment on line 37 lists `prompt`, `authToken`,
  `sessionId` and `realm`. `parse_runtime_invocation` (`session.py:328`) also reads `user_input`,
  `userId`, `requestId` and `callerAgent`.
- `context` is runtime information. The code only uses `context.session_id` (fallback session ID) and
  `context.aws_request_id` (fallback request ID).
- `hello_runtime.py` used only `payload.get("prompt")` and ignored `context`.

### 2. Where does the token enter invocation state, and where does `AuthTokenHook` get snake_case `auth_token`?

- Token enters invocation state at **line 47**: `stream_model_events(agent, parsed["user_message"],
  {"authToken": parsed["auth_token"]})`. The third argument is the invocation state. `parsed["auth_token"]`
  was read from the payload (`inv.get("authToken") or inv.get("auth_token")`), and `stream_model_events`
  passes the dict to `agent.stream_async(..., invocation_state=...)`. The model never sees the token.
- The snake_case `auth_token` comes from **line 45**: `hooks=[AuthTokenHook(inject_snake_case=True)]`.
  Without the flag the hook injects only `authToken`, and FastMCP silently drops it because the MCP tools
  declare `auth_token`. This is the same problem I hit in Lab 5.

### 3. Why must the entrypoint be an async generator?

- `async def` is needed because the body uses `async for` over `stream_model_events`, which awaits the
  model stream.
- `yield` makes it a generator, so each event (`thinking`, `chunk`s, `done`) is sent to the caller as soon
  as it is produced. That is the stream of `data:` lines `curl -N` showed.
- A plain `return` would send nothing until the model had finished the whole answer, so there would be no
  streaming.

## Capstone (team-4, domain: Covenant)

- Copied `capstone/starter` to `teams/team-4/capstone` and set `TEAM_PREFIX=team-4` in `config.env`.
- Filled in the domain in `agent/prompts/system_prompt.txt` and `mcp/mcp_instance.py`.
- `mcp/tools/read_tools.py` has the covenant read tools `list_covenants` (by `entity_id` or `loan_id`)
  and `get_covenant` (by covenant ID). They call `/covenant/covenants` on the LOS API host, based on the
  production covenant read server. Not yet checked against the live API (needs a fresh `TENANT_TOKEN`).
- `pytest tests -q` passes, including the new offline tests in `tests/test_covenant_tools.py`.
- `ARTIFACT_BUCKET=agentic-ai-training-blr` is set in `config.env`.

### Build status (`./build_and_deploy.sh --build-only`)

Done, using a Linux container.

- On Windows the script cannot build the agent package: `No matching distribution found for
  pywin32>=311; sys_platform == "win32" (from mcp)`. pip checks that marker against the Windows host, not the
  Linux ARM64 target. The script is written for macOS/Linux. Git Bash also has no `zip`.
- WSL was not installed (it needs admin rights). Docker Desktop needed the Virtual Machine Platform feature.
- Fix: run the script inside `python:3.13-slim` with the repo mounted. The files have Windows line endings, so a
  helper script (kept outside the repo) copies the capstone folder to a temporary place, strips the carriage
  returns from `build_and_deploy.sh`, `config.env` and `bootcamp.env`, sets `SERVICE_REPO`, runs the script,
  and copies `.build/` back. Both zips are produced (agent about 46 MB, MCP about 9 MB).

### Deploy log

1. First deploy: `AgentRuntime` failed with `The runtime process exited unexpectedly`. The runtime log showed
   `TypeError: aws_iam_streamablehttp_client() got an unexpected keyword argument 'sse_read_timeout'`: an unpinned
   `mcp-proxy-for-aws` was newer than `los_agents_common` expects.
2. Fix: `agent/requirements.txt` now pins `mcp-proxy-for-aws==1.8.0`, `strands-agents==1.55.1` and
   `bedrock-agentcore==1.23.0`, the versions the service repo's agents use. The second deploy succeeded
   (`team-4-capstone`), and `invoke.py` returned a correct answer from the `token_check` tool.
3. Real data calls then answered "session expired". Direct calls to the LOS API with a valid token returned 200
   (`/covenant/covenants?loanId=...` gave `[]`, `/covenant/types` gave data), and the tenant JWT lasts only about
   14 minutes. The agent log also showed `McpError: Session terminated` on calls made over an hour after the tools
   were loaded at cold start. The gateway ends MCP sessions after 900 s (`SessionTimeoutInSeconds`), so I changed
   `agent/main.py` to reload the tools when they are older than 10 minutes. **Not yet redeployed or tested.**

## Lab 8: Deploy and connect end to end

### What `build_and_deploy.sh` does (one line per step)

1. Loads `config.env` (team values), then fills any missing variables from `bootcamp.env`.
2. Finds `SERVICE_REPO` and checks that `los_agents_common` exists there.
3. Derives the names: `RUNTIME_PREFIX` (hyphens to underscores), the stack name `<TEAM_PREFIX>-capstone`, a
   timestamp `VERSION`, and two S3 keys that include it.
4. Builds the MCP zip: installs `mcp/requirements.txt` for Linux ARM64 Python 3.13 into `.build/mcp`, copies the
   server code and tools, and zips it.
5. Builds the agent zip the same way, installs `los_agents_common` from a copy of the repo, adds `main.py` and
   the prompts, and zips it.
6. With `--build-only` it stops here, with no AWS calls.
7. Otherwise checks that `ARTIFACT_BUCKET`, `RUNTIME_ROLE_ARN`, `CROSS_ACCOUNT_ROLE` and `LOS_API_BASE_URL` are set.
8. Uploads both zips to `s3://<bucket>/bootcamp/<TEAM_PREFIX>/` under the versioned keys.
9. Runs `sam deploy` with the template and all parameters (role ARNs, model, guardrail, bucket, keys, LOS URL).
10. Prints the stack outputs, including `AgentRuntimeArn`, which `invoke.py` uses.

### Write tool

`create_covenant_type(name, definition)` in `mcp/tools/crud_tools.py` calls `POST /covenant/types`
(limits from `chatbot_retrieve.py`: name 50 characters, definition 500). The first call returns a preview, a
`requiresConfirmation` flag and a `confirmationToken` bound to the exact arguments and writes nothing. The write
happens only on a second call that carries a matching token. Offline tests are in `tests/test_covenant_write.py`.
Not yet exercised against the POC test tenant.

### Checkpoint (draft, reword in my own words)

1. **Why ARM64, and what does the failure look like?** AgentCore Runtime runs on Linux ARM64. A package built for
   another architecture still uploads, but the runtime cannot start it, and CloudFormation rolls back with
   `NotStabilized`. This is why the script passes `--platform manylinux2014_aarch64`.
2. **Why a timestamp in the S3 key?** If the key does not change, CloudFormation sees no difference in the
   template, reports success, and the runtime keeps running the old code. A new key on every build forces a real
   update.
3. **Which permission lets the runtime reach Sonnet 4.6, and where is each half set?** The runtime role needs
   permission to assume `CROSS_ACCOUNT_ROLE` (an identity policy in the POC account, 614414489128), and that role
   must trust the runtime role (a trust policy in the model account, 382773571874). Both halves are needed.
   *To confirm with the trainer.*
4. **Why does the write need a second call, and what stops the model confirming for the user?** The first call
   only returns a preview and a token, so nothing is saved before the user has seen the details. The token is bound
   to the exact arguments, so changing anything needs a new preview. The prompt tells the model to end its turn after
   the preview. The starter's gate does not bind the token to the user or the turn, so a model could still call again
   with the token in the same turn; the real gate in `collateral_agent_src` closes that gap.

### Status

- Done: script notes; Linux build; stack `team-4-capstone` deployed (`RUNTIME_ROLE_ARN` is the shared
  `AgentCoreGatewayExecutionRole`); `invoke.py` reaches the agent and the `token_check` tool; offline tests.
- Pending: redeploy with the `main.py` tool-reload fix and confirm the new behaviour; an `invoke.py` answer that
  returns real covenant data; the write tools through preview and confirm against the POC test tenant (needs the
  trainer's OK; `update` and `delete` are permanent, so only touch a type created for the test); the trainer's
  confirmation of checkpoint question 3.
