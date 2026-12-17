# Day 03 - MCP server and client

## What I covered
- Lab 5: moved the loan tools into a FastMCP server over streamable HTTP.
- Wrote a client agent that connects to the server and uses its tools.
- Checked how the token reaches the tools through the hook.
- Lab 6 checkpoint is answered below, it was done with Claude Code and the gateway so there is no code for it.

## Files
- `code/server.py` is the MCP server with `ping`, `describe_token`, `list_loans` and `get_loan`.
- `code/client.py` is the Strands agent that uses the server tools.
- `code/server_direct.py` is a variant that keeps the Strands tools in the same file.
- `code/lab1_model.py` is the Day 1 session code, reused here.

## How to run
- `cd code`
- Terminal 1: `python server.py`
- Terminal 2: `python client.py "List the latest in-process loans"`

## Lab 5 - Host, client and server
- Host is my agent program, `client.py`. It owns the Strands `Agent`, the Bedrock model and `AuthTokenHook`, and decides when to call a tool.
- Client is the Strands `MCPClient` inside the host. It opens the streamable HTTP connection to `http://localhost:8000/mcp`, lists the tools and sends each `tools/call`.
- Server is my FastMCP server in `server.py`. It exposes `ping`, `describe_token`, `list_loans` and `get_loan`, and calls the LOS API when a tool runs.

## Lab 5 - The token parameter name in step A3
- The MCP tool parameter name must match the key the hook injects.
- `AuthTokenHook()` injects `authToken` (camelCase) by default, the starter `describe_token` declares `auth_token` (snake_case).
- A tool that declares `authToken`, like my `list_loans` and `get_loan`, receives the token.
- `describe_token(auth_token)` reports `token_received: false`, because FastMCP drops arguments a tool did not declare and nothing fails.

## Lab 5 - Two things the real collateral server does that mine does not
- It looks for the token in several places in order: the `auth_token` argument, the raw captured arguments (which also catch `authToken`), `params._meta.auth_token` from the gateway, then the `Authorization` header. Mine only works when the hook injects the exact name. This matters because the gateway sends the token a different way than my local client.
- It strips the `Bearer ` prefix and has no hardcoded fallback token. A fallback could serve one tenant's data to a caller whose token failed. Mine passes the token as it comes.
- It also splits tools into `read` and `crud` servers with a shared core, which keeps write tools apart from read only ones.

## Lab 6 - Why the interceptor exists
- The gateway calls the MCP runtime with a SigV4 signed request, so the caller's `Authorization` header does not survive that hop.
- The interceptor reads the header first and puts the token in `params._meta`.
- Without it the tool would not get the tenant token and every LOS call would fail with 401.

## Lab 6 - Merge or replace `params._meta`
- It replaces it with `{"auth_token": ...}`.
- So anything else a client put in `_meta` is lost, and tools must not depend on other `_meta` values.

## Lab 6 - How a deployed agent authenticates to the gateway
- Not with a pasted bearer token like Claude Code.
- It uses `initialize_tools()` from `los_agents_common`, an `MCPClient` over a SigV4 signed streamable HTTP client with `AGENTCORE_GATEWAY_URL`.
- The tenant token still travels with the call so the tools can use it.

## Key learnings
- The tool parameter name must match the key the hook injects, which is `authToken`.
- If a tool declares `auth_token` instead, the token is dropped silently and nothing fails.
- Host is the agent program, client is the MCP client inside it, server is the FastMCP app.
