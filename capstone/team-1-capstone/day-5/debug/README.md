# Debug clinic - logs and monitoring of the deployed agent

**Claude Code: 💡 Tutor.** It may explain a log line or an error. **You** find the cause and make the fix.

## Part 1 - follow one request (15 min)

1. Send one question to your deployed agent. Note the time and session ID.
2. Find it in each log group in **Idexcel_Customers** (614414489128) - runtime, gateway interceptor, MCP server.
   Write down one line from each that proves the hop worked.
3. Monitoring view (trainer demo or `poc-bedrock` profile): Bedrock **model invocation logs** in **Los_Poc_Bedrock**
   (382773571874). Find your call. Which `requestMetadata` would let you tie it to a tenant and user?
4. Note for your call: latency, input/output tokens, `stopReason`.

## Part 2 - three planted faults (20 min)

The trainer breaks a deployed copy of your agent three times. For each, **predict** from the symptom, then confirm from the logs:

| # | Symptom | Your prediction | Log line that proves it | Fix |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

Use the failure table in [docs/06-logs-and-debugging.md](../../docs/06-logs-and-debugging.md#failure---symptom---fix) only after you've predicted.

## Checkpoint (no Claude Code)

1. Which log group would you open first for "the agent answers but never uses its tools"? Why?
2. Where would you look to see whether a guardrail stopped an answer?
3. What would you put on a dashboard for this agent? Name 4 numbers.
