# Day 03 – MCP server and the gateway

## What I covered
- **Lab 5** (`code/mcp/server.py`): the tools as a FastMCP streamable-HTTP server (`ping`, `describe_token`,
  `get_commitment`, `list_loans`, `search_docs`); token resolved from the `auth_token` argument, `params._meta`, then
  the `Authorization` header. `code/agent/mcp_agent.py`: the agent using them through a Strands `MCPClient`.
  Proven: plain `AuthTokenHook()` -> `token_received: false`; `inject_snake_case=True` -> the token arrives, because
  FastMCP drops undeclared arguments.
- **Lab 6**: Claude Code as an MCP client - `my-local`, then the dev gateway with a Bearer header; tools appear as
  `<target>___<tool>`; read real commitment data through it; entry removed afterwards (the token sits in the config).
- Day check: 7/7 passed. Checkpoint answers: `code/notes/day-3.md`.

## How to run (from the bootcamp folder, venv active)
```bash
cd participants/dineshbabu/mcp && python server.py                                   # terminal 1
python participants/dineshbabu/agent/mcp_agent.py "Call describe_token"               # terminal 2
```

## Key learnings / questions
- The gateway's SigV4 hop drops the caller's header; the interceptor replaces `params._meta` with the token.
- A deployed agent authenticates to the gateway with IAM (SigV4), not with the tenant token.
