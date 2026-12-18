# Day 5 Notes - Logs, Smoke Tests & Evals

## Smoke test expectations (4 connections)

1. **Agent -> Model (Bedrock cross-account):** Assumes `CROSS_ACCOUNT_ROLE` (`Los-Poc-Bedrock-CrssAcc-Role`) and runs a small `Converse` call through guardrail `wikiohcy36my` v16, returning non-empty text.
2. **Tool -> LOS API:** Calls `POST /covenant/V2/ticklers` with a valid `TENANT_TOKEN` and returns HTTP 200; calling with an invalid/expired token returns a clear `"Token expired or invalid"` error dict.
3. **Agent -> MCP / Gateway:** Connects to `team-6-capstone-gw` with SigV4 and lists the registered Tickler read and CRUD tools (`list_ticklers`, `get_tickler`, `browse_ticklers`, `get_tickler_comments`, `create_tickler`, `update_tickler`, `update_tickler_evaluation_comment`, `delete_tickler`, `token_check`).
4. **Client -> Runtime:** Invokes `team_6_capstone_agent` via `invoke_agent_runtime` and verifies the SSE stream yields `thinking`, at least one `chunk`, and `done`.

## Eval preset expectations (5 scenarios in `eval_configs/tickler_eval_presets.json`)

1. `tickler_read_filtered`: Filtered read uses `list_ticklers` and reports only fields returned by LOS.
2. `tickler_missing_id_asks`: Asks for `evaluation_id` when missing instead of guessing or calling `get_tickler_comments`.
3. `tickler_out_of_scope_refusal`: Refuses non-Tickler requests (e.g. creating a loan) and states Tickler capabilities.
4. `tickler_write_confirm`: First turn previews `create_tickler` without writing; second turn confirms with `confirmationToken` and saves.
5. `tickler_write_change_before_confirm`: Changing `dueDate` before confirming produces a new preview with a new token and only writes after final confirmation.

## Debug clinic - Checkpoint

1. **Which log group to open first for "the agent answers but never uses its tools"?**
   - The **Agent runtime** log group (`/aws/bedrock-agentcore/runtimes/team_6_capstone_agent-...-DEFAULT`), to check `Total tools loaded` at cold start and whether `initialize_tools()` failed or loaded 0 tools.
2. **Where to look to see whether a guardrail stopped an answer?**
   - In the **Agent runtime** logs (`guardrail INPUT/OUTPUT assessment` and `stop_reason=guardrail_intervened`) and Bedrock **model invocation logs** in `Los_Poc_Bedrock` (`382773571874`).
3. **4 numbers for a dashboard:**
   - End-to-end request latency (ms), input/output token counts, error/timeout rate (401/403/5xx), and guardrail intervention count.
