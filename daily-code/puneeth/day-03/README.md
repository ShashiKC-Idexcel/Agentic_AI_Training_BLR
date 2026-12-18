# Day 03 – MCP server and client

## What are covered
- Lab 5: MCP server (FastMCP) and Strands MCP client; host vs client vs server; `auth_token` naming
- Lab 6: gateway interceptor, `params._meta`, SigV4 auth for deployed agents

## How to run
```bash
cd code
python server.py          # terminal 1
python client.py          # terminal 2
```

## Key learnings / questions
- MCP roles are distinct: the host owns the agent and model, the MCP client manages the HTTP connection, and the MCP server exposes and executes tools.
- Authentication names must match across the hook and MCP tool parameters; mismatched camelCase and snakeCase names can silently drop the tenant token.
- Gateway deployments use SigV4 for service authentication, while an interceptor carries the tenant JWT through `params._meta` and replaces caller-supplied metadata to prevent token or tenant injection.
