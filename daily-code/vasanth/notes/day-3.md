# Checkpoint

## Lab 5

### Name the host, client and server when your agent calls your MCP server.

Host is the Python script that runs Strands Agent.
Client is the MCP server that listens to http://localhost:8000/mcp
Server is the FastMCP Server that listens to 8001 port, written on mcp/server.py

### What went wrong (or right) with the token parameter name in step A3, and why?

By not adding inject_snake_case initially, our hook was inserting authToken and server was failling.

### List two things the real collateral server does that yours doesn't, and why they matter.


## Lab 6

### Why does the interceptor exist? What would break without it?

### Does the interceptor merge or replace params._meta? What's the consequence?

It replaces the params._meta completely.

### How does a deployed agent (not Claude Code) authenticate to the gateway?
