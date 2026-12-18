# Lab 5 - Tools as an MCP server - 60 min

**Goal:** move your Lab 3 tool(s) into a FastMCP server, run it locally, inspect it, and have your agent use it
through an MCP client.

## Part A - one tool, by hand (35 min) - Claude Code: 💡 Tutor

1. Create `participants/<YOUR_NAME>/mcp/server.py` from the [starter code](#starter-code) below, run it and inspect it:
   ```bash
   cd participants/<YOUR_NAME>/mcp
   python server.py                                          # http://localhost:8000/mcp  (MCP_PORT=8001 to use another port)
   npx @modelcontextprotocol/inspector                       # Streamable HTTP, URL http://localhost:8000/mcp
   ```
   Call `ping` and `describe_token`.
2. In the same file, **add your Lab 3 tool yourself** as an `@mcp.tool()`
   with an `auth_token: str = ""` parameter. Restart and call it in Inspector with a token.
3. **Predict**, then connect your agent with a Strands `MCPClient` (hint 1). Which token parameter name will arrive -
   `authToken` or `auth_token`? Use `describe_token` to check.
4. Compare your server with `collateral_agent_src/mcp/read/` - what does the real one do that yours doesn't?

## Part B - the rest of your tools (20 min) - Claude Code: 🛠 Builder

Brief Claude Code to move your other tools into the server, using **your** Part A tool as the pattern and the
token resolution order from `collateral_agent_src/mcp/shared/core/auth.py`. Review and answer its questions.

## Done when

- [ ] Your tools visible and callable in MCP Inspector
- [ ] Agent answers using the MCP tool, not the in-process one
- [ ] Checkpoint answered

## Checkpoint (`participants/<YOUR_NAME>/notes/day-3.md`, no Claude Code)

1. Name the host, client and server when your agent calls your MCP server.
2. What went wrong (or right) with the token parameter name in step A3, and why?
3. List two things the real collateral server does that yours doesn't, and why they matter.

Hints: [hints.md](hints.md)

## Starter code

Save as `participants/<YOUR_NAME>/mcp/server.py`. It runs as is; you add your tool in step 2.

```python
"""Smallest useful MCP server - run it, inspect it, then grow it with Claude Code.

    cd participants/<YOUR_NAME>/mcp && python server.py        # streamable HTTP on :8000/mcp
"""

import os
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    name="bootcamp-starter",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions="Starter server for the bootcamp. Read-only demo tools.",
)


@mcp.tool()
def ping() -> str:
    """Health check. Returns 'pong' and the server time in UTC."""
    return f"pong {datetime.now(timezone.utc).isoformat(timespec='seconds')}"


@mcp.tool()
def describe_token(auth_token: str = "") -> dict:
    """Shows whether a tenant token reached this tool (never returns the token itself).

    Use it to check that your client or the gateway forwards the token.
    """
    token = auth_token.removeprefix("Bearer ").strip()
    return {"token_received": bool(token), "token_length": len(token)}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
```
