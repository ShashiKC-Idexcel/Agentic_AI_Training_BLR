# Day 3 Checkpoints - abhishek

## Lab 5 Checkpoint

### 1. Name the host, client and server when your agent calls your MCP server

- **Host** = the app the user is working in -> your agent script (`client.py`)
- **Client** = the thing that makes the MCP connection -> `MCPClient` (from Strands)
- **Server** = the thing that exposes the tools -> your `server.py` running on `http://localhost:8000/mcp`

```
client.py (Host)
  -> MCPClient (Client) connects over HTTP
  -> server.py / FastMCP (Server) exposes tools
  -> tool calls LOS API and returns data
```

### 2. Token parameter name - what went wrong (or right) in step A3

- `AuthTokenHook()` by default only injects `authToken` (camelCase)
- MCP tools use `auth_token` (snake_case) - FastMCP silently drops arguments a tool didn't declare
- So if the tool has `auth_token` but the hook only injects `authToken` -> token never arrives!

The fix:
```python
hooks=[AuthTokenHook(inject_snake_case=True)]
```

### 3. Two things the real collateral server does that ours doesn't

**Thing 1 - Offloads sync tools to worker threads (`offload_sync_tools`)**
- Our tools use `requests.get(...)` which BLOCKS the event loop
- The real server wraps every sync tool in a thread so they run in parallel

**Thing 2 - Multi-source token resolution (`current_auth_token` in `auth.py`)**
- Our server only reads `auth_token` from the tool parameter
- The real server tries 5 different places: parameter, raw args dict, params._meta, Authorization header, env var
- Without this, gateway calls (where token arrives in params._meta) would always get a 401

---

## Lab 6 Checkpoint

### 1. Why does the interceptor exist?

The gateway replaces the original `Authorization` header with SigV4 signing.
The tenant JWT disappears before it reaches the MCP tool.
The interceptor reads the original header first and saves the token into `params._meta.auth_token`.
Without the interceptor every tool call through the gateway would get an empty token -> 401.

### 2. Does the interceptor merge or replace `params._meta`?

It REPLACES entirely:
```python
params._meta = {"auth_token": token}  # replaces everything
```
Any other data in `params._meta` before the interceptor runs is lost.

### 3. How does a deployed agent authenticate to the gateway?

A deployed agent uses `initialize_tools()` which creates an MCPClient with SigV4 signing.
SigV4 uses the agent's IAM role credentials - the same role the Lambda/container runs as.
Claude Code uses a Bearer token because it's a human tool; a deployed agent uses SigV4 because it's a service.
