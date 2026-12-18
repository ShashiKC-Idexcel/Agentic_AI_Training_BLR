# Day 03 – An MCP server

**Date:** 2026-12-17

## What I covered
- Lab 5: moved the loan tools into an MCP server (FastMCP, streamable HTTP) and tested them in the MCP Inspector.

## How to run
```bash
cd code/mcp
python server.py        # serves http://localhost:8000/mcp
```
Then connect the MCP Inspector to `http://localhost:8000/mcp`.

## Key learnings / questions
- The same tools can serve any MCP client: the Inspector, Claude, or the AgentCore gateway.
