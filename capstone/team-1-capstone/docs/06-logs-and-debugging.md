# 06 - Logs and debugging the deployed agent (Day 5)

Only useful once the whole agent is deployed. Each hop writes to its own CloudWatch log group.

## Where to look, hop by hop

| Hop | Log group | What you should see |
|---|---|---|
| Runtime (your agent) | Your agent runtime's log group | Request received, model call started, tool calls, final answer |
| Model call | Same runtime log group | Cross-account credential refresh line; Bedrock errors |
| Gateway interceptor | Interceptor Lambda log group | Token found / missing; request forwarded |
| MCP server | Your MCP runtime's log group | Tool name, arguments (no token!), LOS status code |
| LOS API | Response status in MCP / agent logs | 200 / 401 / 404 / timeout |

Follow **one request**: note the time and session/request ID in the runtime log, then find the same window in the next group.

## Failure -> symptom -> fix

| Failure | Symptom in logs | Fix |
|---|---|---|
| Runtime role cannot assume model role | `AccessDenied ... sts:AssumeRole` in runtime log | Execution role permission + model role trust policy |
| Model not enabled / wrong region / wrong ID | Bedrock `AccessDeniedException` or `ValidationException` | Check `MODEL_ID`, `AWS_REGION`, model access |
| Expired / missing tenant token | LOS 401 in MCP log; interceptor "no token" | New token from caller; check `Authorization` header |
| Wrong LOS base URL / network | Connection error or timeout in MCP log | Env var on the MCP runtime; VPC/network reach |
| Old code still running | Behaviour unchanged after deploy | Versioned S3 key; check `lastUpdatedAt` |
| Tool not visible to agent | Agent says it has no such tool | Gateway target registered? Tool name prefix stripped? |

## Rules for your own logging

- Log IDs, tool names, status codes, timings.
- Never log tokens, full payloads with PII, or prompts containing customer data.
