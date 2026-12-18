# Day 3 notes - harish

## Token flow through the gateway (Day 3 task)

```
Claude Code / agent --(Authorization: Bearer <JWT> / SigV4)--> AgentCore Gateway --(raw request + headers)--> Interceptor Lambda (reads Authorization, sets params._meta={"auth_token": ...}) --> MCP Server on Runtime (current_auth_token reads params._meta.auth_token, strips "Bearer ") --> LOS API (Authorization: <JWT>)
```

---

## Lab 5 - Tools as an MCP server

### Step A3 prediction (`authToken` vs `auth_token`)

- Plain `AuthTokenHook()` injects only `authToken` (camelCase), whereas `describe_token(auth_token: str = "")` declares `auth_token` (snake_case).
- Because FastMCP silently drops undeclared arguments, `describe_token` receives `""` (`token_received: False`) unless `AuthTokenHook(inject_snake_case=True)` is used.

### Checkpoint

1. Name the host, client and server when your agent calls your MCP server.

   - **Host:** the Python process running `participants/harish/agent/main.py` (the Strands `Agent` runtime).
   - **Client:** `MCPClient` wrapping `streamablehttp_client("http://localhost:8000/mcp")` inside `main.py`.
   - **Server:** the `FastMCP("bootcamp-starter")` process running `participants/harish/mcp/server.py` on `:8000/mcp`.

2. What went wrong (or right) with the token parameter name in step A3, and why?

   - Initially `describe_token` used `auth_token` while `AuthTokenHook()` only injected `authToken`, so FastMCP dropped `authToken` and `describe_token` saw no token. Passing `AuthTokenHook(inject_snake_case=True)` in `main.py` and standardizing all MCP tools in `server.py` to `auth_token: str = ""` fixed it.

3. List two things the real collateral server does that yours doesn't, and why they matter.

   - **Offloads sync tools to worker threads (`offload_sync_tools(mcp)` in `collateral_agent_src/mcp/read/server.py`):** because `requests` calls block, running them directly on the asyncio event loop would stall concurrent requests on a long-lived Runtime.
   - **Captures raw tool arguments (`current_tool_arguments`) and splits `core/` + `tools/` modules (`collateral_agent_src/mcp/shared/core/auth.py`):** capturing raw args catches `authToken` even if a caller didn't pass `auth_token`, and separating `core/mcp_instance.py` from `tools/` keeps large tool suites maintainable and testable.

---

## Lab 6 - Through the gateway

### Step 4 - Interceptor line

- In `globalassist_agent_src/mcp/interceptor.py`, line 62 sets:
  `params["_meta"] = {"auth_token": auth_header}`

### Checkpoint

1. Why does the interceptor exist? What would break without it?

   - AgentCore Gateway invokes the MCP Runtime target using a SigV4-signed request, and the caller's `Authorization` header does not survive that hop. Without the interceptor copying the `Authorization` header into `params._meta`, every LOS tool call on the MCP server would arrive without a tenant token and fail with 401.

2. Does the interceptor merge or replace `params._meta`? What's the consequence?

   - It **replaces** `params._meta` (`params["_meta"] = {"auth_token": auth_header}`, lines 54–62). The consequence is twofold: (a) a malicious caller cannot smuggle or preserve their own `_meta` keys past the gateway, and (b) any legitimate client-supplied `_meta` fields are wiped out on that hop.

3. How does a deployed *agent* (not Claude Code) authenticate to the gateway?

   - A deployed agent uses `initialize_tools()` (`los_agents_common/agentcore/mcp_tools.py`), which connects via `MCPClient` over `aws_iam_streamablehttp_client` using **AWS SigV4** (the agent's IAM execution role), rather than a static `Authorization: Bearer` header in Claude Code config.
