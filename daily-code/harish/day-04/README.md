# Day 4 Checkpoint Notes

## Lab 7 - Package the agent

1. **What's in `payload` and what's in `context`?**
   - `payload` is the JSON request body sent by the caller (for example `prompt`, `authToken`, `sessionId`, `realm`).
   - `context` is the AgentCore Runtime request context (runtime metadata such as `session_id`, `aws_request_id`, and request headers).

2. **Where does the token enter invocation state, and what gives `AuthTokenHook` snake_case `auth_token`?**
   - `parse_runtime_invocation(payload, context)` extracts `parsed["auth_token"]` on line 43 of `agent/main.py`, and it enters `invocation_state` on line 55: `stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]})`.
   - On line 53, `hooks=[AuthTokenHook(inject_snake_case=True)]` configures `AuthTokenHook` to inject `auth_token` (snake_case) alongside `authToken` so FastMCP tools declaring `auth_token` receive it.

3. **Why must the entrypoint be an async generator?**
   - So `BedrockAgentCoreApp` can stream SSE events (`thinking`, `chunk`, `done`) incrementally as they arrive from Bedrock without blocking or buffering the entire response first.

## Lab 8 - Deploy & connect end to end

1. **Why ARM64, and what does the failure look like if you forget?**
   - AgentCore Runtime runs on Linux ARM64 (`PYTHON_3_13`). Building without `--platform manylinux2014_aarch64` packages x86/Windows/macOS wheels; the zip uploads, the runtime crashes on startup, and CloudFormation rolls back with `NotStabilized`.

2. **Why does the script put a timestamp in the S3 key?**
   - CloudFormation only updates the runtime when the S3 key changes; reusing the same key reports an empty changeset / no-op deploy and leaves old code running.

3. **Which permission lets the deployed runtime reach Sonnet 4.6, and in which account is each half set?**
   - In `Idexcel_Customers` (`614414489128`), the runtime's execution role must have `sts:AssumeRole` permission on `CROSS_ACCOUNT_ROLE`.
   - In `Los_Poc_Bedrock` (`382773571874`), `Los-Poc-Bedrock-CrssAcc-Role`'s trust policy must trust `Idexcel_Customers` / the runtime role, and its permissions policy must allow `bedrock:InvokeModelWithResponseStream` through the required guardrail.

4. **Why does the write tool need a second call, and what stops the model confirming on the user's behalf?**
   - The first call returns `requiresConfirmation: true`, a `preview`, and a `confirmationToken` bound to the exact arguments without mutating LOS; the second call supplies that token to pass `confirmation_gate(...)`.
   - The system prompt instructs the agent to show the preview and end its turn, and `confirmation_gate` requires the explicit `confirmationToken` matching the exact arguments.
