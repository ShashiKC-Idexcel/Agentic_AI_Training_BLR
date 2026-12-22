# Day 03 – MCP server

**Date:** 2026-12-17

## What I covered
- **Lab 5** (`code/mcp/server.py`): the tools as a FastMCP streamable-HTTP server (`ping`, `describe_token`,
  `get_relationship`, `list_loan`, `get_loan`). `code/agent/mcp_agent.py`: the agent using them through a Strands
  `MCPClient`.
- Tools declare `auth_token`; FastMCP drops undeclared arguments, so the agent uses
  `AuthTokenHook(inject_snake_case=True)`.

## How to run (bootcamp folder, venv active)
```bash
cd mcp && python server.py                                  # terminal 1
python agent/mcp_agent.py "Call describe_token"             # terminal 2
python agent/mcp_agent.py "Which loans are open?"
```

## Key learnings / questions
- Plain `AuthTokenHook()` -> `token_received: false`; `inject_snake_case=True` -> the token arrives.
