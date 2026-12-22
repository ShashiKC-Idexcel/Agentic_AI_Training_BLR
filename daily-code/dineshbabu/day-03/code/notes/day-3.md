# Day 3 checkpoints

## Lab 5
1. Name the host, client and server when your agent calls your MCP server.
   - Host: my Strands agent (`agent/mcp_agent.py`), the app that owns the conversation and the model.
   - Client: the Strands `MCPClient` over `streamablehttp_client("http://localhost:8000/mcp")` inside it.
   - Server: my FastMCP server `mcp/server.py` (`dineshbabu-commitments`), which runs the tools and calls the LOS API.

2. What went wrong (or right) with the token parameter name in step A3, and why?
   - Prediction: with plain `AuthTokenHook()` the tool would get nothing, because the hook writes `authToken` and my
     MCP tools declare `auth_token`.
   - Result: right. With `AuthTokenHook()` alone, `describe_token` returned `token_received: false, token_length: 0`.
     With `AuthTokenHook(inject_snake_case=True)` it returned `token_received: true, token_length: 5115`.
   - Why: FastMCP silently drops arguments a tool did not declare, so `authToken` vanished with no error.
     `inject_snake_case=True` makes the hook also write `auth_token`.

3. List two things the real collateral server does that yours doesn't, and why they matter.
   - It captures the raw tool arguments (`current_tool_arguments`), so a token sent as `authToken` is still found even
     though FastMCP drops it. Mine depends on the caller using the exact name `auth_token`.
   - It splits the code into `core/mcp_instance.py`, `tools/*` and `server.py`, and dispatches to the same handlers the
     Lambda uses (`core/dispatch.py`). One implementation serves both paths, so they cannot drift apart. Mine has
     everything in one file.
   - (Also: a disconnect-log filter, sync tools offloaded to threads, a separate CRUD server, and much more detailed
     `instructions` that say which ID each tool takes.)

## Lab 6
1. Why does the interceptor exist? What would break without it?
   The gateway calls the MCP runtime with its own SigV4-signed request, so the caller's `Authorization` header does not
   survive that hop. The interceptor reads the header and puts it into `params._meta.auth_token`. Without it, an external
   client like Claude Code would reach the tools with no token, and every LOS call would fail with 401.
   I saw the local version of this: Claude Code calling `my-local` directly (no header, no interceptor) got
   `token_received: false`.

2. Does the interceptor merge or replace `params._meta`? What's the consequence?
   It replaces it: `params["_meta"] = {"auth_token": auth_header}` in `_inject_auth` in
   `globalassist_agent_src/mcp/interceptor.py`. Anything the client put in `_meta` is thrown away. A caller cannot smuggle
   in their own values (for example another tenant's realm). The cost is that a legitimate client value in `_meta` does not
   reach the tool either.

3. How does a deployed agent (not Claude Code) authenticate to the gateway?
   With AWS IAM, not a Bearer token. `initialize_tools()` in `los_agents_common/agentcore/mcp_tools.py` builds a Strands
   `MCPClient` over `aws_iam_streamablehttp_client`, which signs each request with SigV4 using the runtime role, against
   `AGENTCORE_GATEWAY_URL`. It also strips the `target___` prefix from tool names. The tenant token travels separately in
   the invocation payload and `AuthTokenHook` puts it into each tool call.

Token path for Claude Code through the gateway:
`Authorization: Bearer <jwt>` header -> gateway -> interceptor copies it into `params._meta.auth_token` -> MCP tool reads
`_meta.auth_token` (my `resolve_token` step 2) -> LOS API.

## Lab 6 run through the gateway
- URL used: `https://mcpdev.cyncsoftware.com/mcp/xyz` (my token's realm is `xyz`; the token comes from
  `losdevapi.cyncsoftware.com`, the MCP path must match the token's realm).
- Prediction: tool names prefixed with the target name and `___`.
- Result: right. Claude Code shows e.g. `mcp__poc-gateway__Los-Dev-loan-read___get_inprocess_loans`:
  `mcp__poc-gateway__` is Claude Code's own prefix (server name), `Los-Dev-loan-read___` is the gateway target,
  `get_inprocess_loans` is the tool. Targets seen: loan, collateral, covenant, CRM, deals, exceptions, relationship,
  risk rating, spreading (read and CRUD servers). `initialize_tools()` strips the `target___` part for agents.
- Read call: `get_inprocess_loans` (snapshot) for XYZ0000044968COMM returned real data: Demo Facility,
  2,000,000 USD, In-Process, borrower Demo Holdings LLC. The token went header -> gateway -> interceptor
  (`params._meta.auth_token`) -> tool -> LOS.
- There is no `get_commitment` tool on the gateway; that one is only on my local server.
- First attempt failed: the entry still held an older token (they last about 15 min). Fix: remove and re-add with a
  fresh token right before use.
- Removed afterwards with `claude mcp remove poc-gateway`.
