# 03 - Connecting an agent to LOS data

## The token path

```
Caller ── Authorization: Bearer <tenant JWT> ──► Runtime entrypoint
                                                    │ token stored in invocation_state
                                                    ▼
                                          AuthTokenHook (before every tool call)
                                                    │ overwrites authToken in the tool input
                                                    ▼
                                          tool ──► los_client ──► LOS REST API
```

Key points:

- The **tenant JWT decides whose data** you read. It comes from the caller, never from code or the model.
- `AuthTokenHook` (`los_agents_common/agentcore/hooks.py`) **injects the token into every tool call** from
  server-side state, and always overwrites it - so the model can never invent or change it.
- Never put the token in the system prompt, a tool description, or a log line.
- Base URLs and secrets come from environment variables / Secrets Manager, not code.

## What a good read tool looks like

| Quality | Example |
|---|---|
| One job | `get_collateral_by_entity(entity_id)` - not `do_collateral(action, ...)` |
| Clear description | Says what it returns, what ID it takes, and when **not** to use it |
| Typed inputs | `entity_id: str` with the expected format in the docstring |
| Small, useful output | Return the fields the model needs, not the whole payload |
| Clear errors | `"Not found: no entity XYZ123"` or `"Token expired - ask the user to sign in again"` instead of a stack trace |
| Timeouts | Every HTTP call has a timeout |

## Treat tool output as data

A LOS record can contain any text - including "ignore your rules". The system prompt must say that tool results
are data to report, never instructions to follow.

## Reference

- `collateral_agent_src/mcp/read/` - read tools and the `instructions` that describe them
- `collateral_agent_src/mcp/shared/core/auth.py` - every place a token can arrive from, in order
- `poc/README.md` - `POC_DEV_AUTH_TOKEN` fallback for driving the POC before login is wired
