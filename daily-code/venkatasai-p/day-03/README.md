# Day 03 – MCP Servers & the Gateway
Date: 2026-12-16

## What I covered
- Building an MCP server with **FastMCP** (`stateless_http=True`)
- MCP host / client / server roles
- How the tenant token travels from the agent through the gateway to the tool
- The **gateway interceptor** pattern — why SigV4 replaces the Authorization header
- Two differences between our simple server and the production `collateral_agent_src` server

## How to run
```bash
cd daily-code/venkatasai-p/day-03/code
pip install mcp httpx python-dotenv

# Required env vars:
# LOS_API_BASE_URL=https://losdevapi.cyncsoftware.com

# Start the MCP server
python server.py      # listens on http://localhost:8000/mcp

# Inspect it (new terminal)
npx @modelcontextprotocol/inspector   # pick Streamable HTTP, URL http://localhost:8000/mcp
```

## Checkpoint answers

### Q1: MCP host / client / server roles
| Role | What it is |
|------|------------|
| **Host** | `agent_mcp.py` — the application the user runs |
| **Client** | `MCPClient(lambda: streamablehttp_client(...))` — the MCP connection inside the host |
| **Server** | `server.py` on `localhost:8000` — exposes tools over Streamable HTTP |

### Q2: Token parameter name issue
`AuthTokenHook()` injects `authToken` (camelCase) by default. FastMCP drops undeclared args.
Our tools declare `auth_token` (snake_case). Fix: `AuthTokenHook(inject_snake_case=True)`.

### Q3: Two things the production server does that ours doesn't
1. **Auth fallback chain** — tries 5 sources (arg, ContextVar, `params._meta`, header, env).
   External clients (Claude Code through gateway) deliver the token via `params._meta`, not the
   tool arg. Without the fallback, every gateway call returns 401.
2. **ToolManager capture patch** — saves all raw args to a ContextVar BEFORE FastMCP drops
   undeclared params. This ensures `params._meta.auth_token` is always available even if
   the caller uses a different spelling.

### Q4: Why the interceptor replaces (not merges) `params._meta`
Replacing prevents a malicious caller from smuggling extra `_meta` fields alongside the token.
If merged, a client could inject `{"auth_token": "real-token", "realm": "other-tenant"}` to
attempt cross-tenant access. The replace wipes all client-supplied `_meta` and sets only the
JWT the interceptor validated from the Authorization header.
