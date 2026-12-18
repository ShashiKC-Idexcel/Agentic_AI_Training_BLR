# 04 - MCP servers and the gateway

## MCP in one minute

| Term | Meaning | Example |
|---|---|---|
| Host | The app the user works in | Claude Code, Global Assist |
| Client | The MCP connection inside the host | Strands `MCPClient`, Claude Code's MCP client |
| Server | Exposes tools/resources | Your FastMCP server |
| Tools | Actions the model can call | `get_collateral_snapshot` |
| Transport | How client and server talk | `stdio` (local subprocess) or **streamable HTTP** (remote - what Cync uses) |

## A FastMCP server (shape)

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(name="team-a-read", host="0.0.0.0", stateless_http=True,
              instructions="Read-only tools for ...")

@mcp.tool()
def get_thing(thing_id: str, auth_token: str = "") -> dict:
    """Return one thing by its ID. Use only when the user gives a thing ID."""
    ...

if __name__ == "__main__":
    mcp.run(transport="streamable-http")   # serves http://localhost:8000/mcp
```

The service repo splits this into `core/mcp_instance.py` (the instance) + `tools/*` (tools) + `server.py` (imports and runs).

## How the token reaches an MCP tool

`collateral_agent_src/mcp/shared/core/auth.py` tries, in order:

1. the `auth_token` argument (local runs and Strands agents with `AuthTokenHook`),
2. the raw captured arguments (catches `authToken`),
3. `params._meta.auth_token` - **external clients through the gateway**,
4. the `Authorization` header,
5. an environment fallback for **local stdio only**.

## The gateway path

```
Claude Code / agent ──SigV4 or Bearer──► AgentCore Gateway ──► interceptor λ ──► MCP server on Runtime
                                                                   │
                                     reads Authorization header, REPLACES params._meta with {"auth_token": ...}
```

- The interceptor **replaces** `params._meta`; it does not merge.
- Agents load gateway tools with `initialize_tools()` (`los_agents_common/agentcore/mcp_tools.py`), which uses
  a SigV4-signed streamable HTTP client and strips the `target___` prefix from tool names.

## Gateway target types

| Target type | Credential provider |
|---|---|
| MCP server (`Mcp.McpServer`) | **Needs** an IAM credential provider |
| Lambda (`Mcp.Lambda`) | **Must not** have one - it is rejected |

## Test locally first

```bash
npx @modelcontextprotocol/inspector     # connect to http://localhost:8000/mcp (streamable HTTP)
```
