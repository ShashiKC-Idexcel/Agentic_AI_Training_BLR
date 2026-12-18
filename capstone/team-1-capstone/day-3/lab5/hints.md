# Lab 5 hints

<details><summary>Hint 1 - Strands agent talking to a local MCP server</summary>

```python
from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.tools.mcp import MCPClient

client = MCPClient(lambda: streamablehttp_client("http://localhost:8000/mcp"))
with client:
    tools = client.list_tools_sync()
    agent = Agent(model=model, tools=tools, hooks=[AuthTokenHook(inject_snake_case=True)])
    print(agent("..."))
```
The agent must be used **inside** the `with client:` block.
</details>

<details><summary>Hint 2 - token never arrives (`describe_token` says false)</summary>

The MCP tool parameter is `auth_token` (snake_case). `AuthTokenHook()` injects only `authToken` unless you pass
`inject_snake_case=True`. FastMCP silently drops arguments a tool didn't declare.
</details>

<details><summary>Hint 3 - Inspector can't connect</summary>

Pick **Streamable HTTP** (not SSE, not stdio) and include the `/mcp` path. Check the port.
</details>

<details><summary>Hint 4 - "Address already in use"</summary>

Another server is still running on that port - probably your earlier one. Stop it (Ctrl+C), or start this one with another port, e.g. `MCP_PORT=8001`.
</details>
