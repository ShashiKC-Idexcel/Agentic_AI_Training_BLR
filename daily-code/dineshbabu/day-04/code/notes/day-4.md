# Day 4 checkpoints

## Day 4 tasks: payload vs context, and the model permission
- payload = the request body the caller sends: `prompt`, `authToken`, `sessionId`, `realm`.
- context = runtime information AgentCore adds: the session and the request headers.
- The runtime reaches the model because its execution role (`RUNTIME_ROLE_ARN`, account <POC_AGENTS_ACCOUNT>) is allowed to
  `sts:AssumeRole` on `CROSS_ACCOUNT_ROLE`, and that role (account <BEDROCK_ACCOUNT>) trusts it and allows
  `bedrock:InvokeModel` on Sonnet 4.6 through the guardrail.

## Lab 7 (Part A: `agent/hello_runtime.py`)
Ran it and called it with curl: `thinking` -> `chunk` "hi there" -> `chunk` " trainer" -> `done`, each as a
`data: {...}` server-sent event.

1. What's in `payload` and what's in `context`?
   payload: the JSON body of `POST /invocations` (in hello_runtime only `prompt`; in the capstone also `authToken`,
   `sessionId`, `realm`). context: runtime info from AgentCore - session id and request headers - not something the
   caller puts in the body.

2. The line in the starter's `main.py` where the token enters invocation state, and the line that gives
   `AuthTokenHook` the snake_case `auth_token`:
   - Token enters invocation state, line 47:
     `stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]})`
     (line 38 `parse_runtime_invocation(payload, context)` reads it from the payload first).
   - snake_case, line 45: `hooks=[AuthTokenHook(inject_snake_case=True)]`.
   - Cross-account session: `create_agent(...)` (line 41) -> `create_bedrock_model()` -> `bedrock_session.py`
     `sts.assume_role(RoleArn=CROSS_ACCOUNT_ROLE, ...)`.

3. Why must the entrypoint be an async generator?
   So it can stream: each `yield` sends one event (`thinking`, `chunk`, `done`) to the caller as soon as it exists,
   instead of making the user wait for the whole answer. Async so the model and tool calls (network I/O) don't block the
   runtime while it waits.

## Lab 7 (Part B: team capstone `teams/team-5/capstone`)
- Starter copied, `TEAM_PREFIX=team-5` in `config.env` (git-ignored), `<DOMAIN>` = commitments.
- Read tools: `get_commitment` (my Lab 3/5 tool), `get_commitment_loans`, `get_commitment_borrowers`,
  `get_commitment_debt_structure`, `token_check`.
- `pytest tests -q`: 31 passed. `./build_and_deploy.sh --build-only`: both zips (agent 42 MB, MCP 9.2 MB).

## Lab 8: `build_and_deploy.sh`, one line per step
1. `set -euo pipefail` - stop on any error, unset variable or failed pipe.
2. Load `config.env` (team values) - fail if it is missing.
3. Find `bootcamp.env` above the folder and load every shared setting that `config.env` did not set.
4. Default `SERVICE_REPO` to the git root (the service repo) and check `TEAM_PREFIX`, `AWS_REGION`, `SERVICE_REPO`.
5. Check `shared/python/los_agents_common` exists there.
6. Derive names: `RUNTIME_PREFIX` (`-` -> `_`, runtime names allow no hyphens), stack `team-5-capstone`,
   `VERSION` = timestamp, S3 keys `bootcamp/team-5/agent_package-<VERSION>.zip` and `mcp_package-<VERSION>.zip`.
7. `PIP_ARGS`: Python 3.13, binary wheels only, platform `manylinux2014_aarch64` (Linux ARM64).
8. Clean `.build/`.
9. MCP package: pip install `mcp/requirements.txt` for ARM64, copy `*.py` and `tools/`, drop `__pycache__`, zip.
10. Agent package: pip install `agent/requirements.txt` for ARM64, install `los_agents_common` from a copy (so pip
    writes nothing into the service repo), copy `*.py` and `prompts/`, drop `__pycache__`, zip.
11. `--build-only` stops here.
12. Check `ARTIFACT_BUCKET`, `RUNTIME_ROLE_ARN`, `CROSS_ACCOUNT_ROLE`, `LOS_API_BASE_URL` are set and not placeholders.
13. Upload both zips to S3 under the versioned keys. `--no-deploy` stops here.
14. `sam deploy` `template.yml` as stack `team-5-capstone` with every parameter (prefix, role, cross-account role,
    model, guardrail, bucket, the two new keys, LOS URL, reasoning).
15. Print the stack outputs (`AgentRuntimeArn`, `McpRuntimeArn`, `GatewayUrl`).

## Lab 8 checkpoint
1. Why ARM64, and what does the failure look like if you forget?
   AgentCore Runtime runs Python 3.13 on Linux ARM64. Without the platform flags pip on a Mac installs macOS wheels; the
   zip uploads fine, but the runtime cannot import the compiled packages, never starts, and CloudFormation rolls back
   with `NotStabilized`.

2. Why does the script put a timestamp in the S3 key?
   The runtime runs whatever zip is at the key in the template. If the key stays the same, CloudFormation sees no
   change, reports success and the old code keeps running. A new key every build forces a real update.

3. Which permission lets the deployed runtime reach Sonnet 4.6, and in which account is each half set?
   - In Idexcel_Customers (<POC_AGENTS_ACCOUNT>): the runtime role (`RUNTIME_ROLE_ARN`) has a policy allowing `sts:AssumeRole`
     on `CROSS_ACCOUNT_ROLE`.
   - In Los_Poc_Bedrock (<BEDROCK_ACCOUNT>): `CROSS_ACCOUNT_ROLE` trusts the runtime role and allows `bedrock:InvokeModel`
     on Sonnet 4.6 (calls must carry the guardrail).

4. Why does the write tool need a second call, and what stops the model confirming on the user's behalf?
   The first call only returns a preview and a `confirmationToken` bound to the exact arguments, so the user sees what
   will be written before anything is sent. Only a second call with the same arguments and that token writes; any change
   gives a new preview. In our capstone what stops the model confirming by itself is the prompt rule "show the preview
   and END YOUR TURN". The production gate is stronger: it also binds the token to the user and the conversation turn,
   so a token used before the user has replied is rejected.

## Lab 8 status
- Steps 2-5 (deploy, invoke, redeploy a description change, write through preview -> confirm on the deployed agent):
  waiting for `ARTIFACT_BUCKET` and `RUNTIME_ROLE_ARN` from the trainer (empty in `bootcamp.env`).
- Write tools already done and tested locally: `update_commitment`, `create_debt_class`, `delete_debt_class`.
