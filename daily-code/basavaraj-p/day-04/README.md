# Day 04 - Running the agent in the POC account

## What I covered
- Lab 7 Part A: a bare AgentCore Runtime entrypoint written by hand that streams events.
- Lab 7 Part B: read the capstone starter and compared it with my entrypoint.
- Lab 8: read the build and deploy script and the template, and answered the checkpoint from them.
- The team capstone lives in `capstone/team-2-collateral`, so there is no second copy of it here.

## Files
- `code/hello_runtime.py` has one async generator entrypoint that yields `thinking`, two `chunk` events and `done`.

## How to run
- `cd code`
- `python hello_runtime.py` and leave it running
- In a second terminal: `curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi there"}'`

## What I ran
- `hello_runtime.py` streamed `thinking`, then chunks `hi t` and `here`, then `done`.
- The bootcamp starter tests gave 7 passed and 1 skipped, run in a temp copy with `mcp<2`.
- `./build_and_deploy.sh --build-only` built both zips, agent about 42 MB and MCP about 9 MB.
- I did not deploy anything for Lab 8. The Lab 8 answers come from reading the script and template.

## Lab 7 - What is in payload and what is in context
- `payload` is the request body the caller sends, so the prompt, `authToken`, `sessionId` and `realm`.
- `context` is runtime information, like the session id and request headers.
- In the starter, `parse_runtime_invocation(payload, context)` reads both. The session id comes from the payload first, then from `context.session_id`.
- My `hello_runtime.py` only uses `payload["prompt"]` and ignores `context`.

## Lab 7 - Where the token enters and where the snake_case name comes from
- The token enters invocation state at `agent/main.py` line 47, in `stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]})`.
- The snake_case name comes from line 45, `hooks=[AuthTokenHook(inject_snake_case=True)]`.
- It is needed because the MCP tools declare `auth_token`, and FastMCP drops arguments a tool did not declare. This is the same problem I hit in Day 3.
- My Day 3 `client.py` used `AuthTokenHook()` without the flag, which is why `describe_token` showed `token_received: false`.

## Lab 7 - Why the entrypoint must be an async generator
- The runtime turns every `yield` into a server sent event, so the caller sees `thinking` and `chunk` events as they happen.
- I saw this when I ran it: each yield came back as its own `data:` line.
- A normal function with one `return` would send everything only at the end, so no live streaming.
- It also lets the agent wait on the model and tools without blocking other requests.

## Lab 8 - Why ARM64 and what the failure looks like
- AgentCore Runtime runs on Linux ARM64 with Python 3.13.
- The script builds with `--platform manylinux2014_aarch64 --only-binary=:all:`.
- If I forget, pip builds Mac or x86 wheels. The zip uploads fine but the runtime cannot start it, and CloudFormation rolls back with `NotStabilized`.
- The build only works with those flags, so I always build through the script.

## Lab 8 - Why the S3 key has a timestamp
- The key is `bootcamp/<team>/agent_package-<date-time>.zip`.
- If the same key is reused, CloudFormation sees no change, reports success, and the old code keeps running.
- A new key each time forces the runtime to pick up the new zip.
- I can confirm new code is live from `lastUpdatedAt` in `get-agent-runtime`.

## Lab 8 - Which permission lets the runtime reach Sonnet 4.6
- It is an `sts:AssumeRole` link with two halves in two accounts.
- In the POC account (614414489128), the shared runtime execution role (`RUNTIME_ROLE_ARN`) must be allowed to call `sts:AssumeRole` on `CROSS_ACCOUNT_ROLE`.
- In the model account (382773571874), that role's trust policy must trust the runtime role. Its permission policy must allow `bedrock:InvokeModel*` on the model.
- The template creates no roles because the account is at its limit, so it only passes the role ARNs in as parameters.
- Every call also needs the guardrail id and version, or the account policy denies it.

## Lab 8 - Why the write tool needs a second call
- The first call only returns a preview, `requiresConfirmation` and a `confirmationToken`. Nothing is written.
- The agent shows the preview and ends its turn, so the user can read it and answer.
- The second call repeats the same arguments with the token, and only then does the write happen.
- The model cannot confirm for the user because the token is made by the tool, as a hash of the action and the exact arguments. A changed argument gives a different token and is rejected.
- The system prompt also tells the agent to end its turn after the preview.
- The starter gate is simplified. The real gate also binds the token to the user and the conversation turn, so a token cannot be used before the user has actually replied.

## Key learnings
- Payload is what the caller sends and context is what the runtime adds.
- The same parameter name rule from Day 3 applies in the runtime, so the starter turns on `inject_snake_case`.
- Always build and deploy with the script, never by hand and never with the same key.
- Writes need a preview step that the model cannot skip.
