# Day 3 - MCP servers & the gateway

**Read first:** [04-mcp-and-gateway](../docs/04-mcp-and-gateway.md)

| Time | Mins | Session | Type | Claude Code |
|---|---|---|---|---|
| 10:00 | 30 | Recap Day 2 + 5-question test | Recap & Test | - |
| 10:30 | 30 | MCP and the gateway (host/client/server, interceptor, target types) | Theory | - |
| 11:00 | 60 | [Lab 5 - Tools as an MCP server](lab5/README.md) | Hands-on | 💡 Part A, 🛠 Part B |
| 12:00 | 45 | [Lab 6 - Through the gateway](lab6/README.md) | Hands-on | As MCP client only |
| 12:45 | 15 | Capstone design pitch | Wrap-up | - |

## Tasks

- [ ] Draw client -> gateway -> interceptor -> MCP server, with the token at each step
- [ ] Lab 5: your hand-written MCP tool in Inspector and called by your agent; rest added with Claude Code
- [ ] Lab 6: a tool call through the POC gateway from Claude Code
- [ ] Checkpoints in `participants/<YOUR_NAME>/notes/day-3.md`
- [ ] Capstone design approved (3-5 tools, every hop drawn)
- [ ] **End of day:** `python setup/check_day.py 3` - fix any FAIL, then post the summary line in the bootcamp channel

## Achieved today

Your tools run as an MCP server, are called from your agent and from Claude Code, and you've sent a call through
the gateway with the token forwarded.

## Homework

Finish the capstone connection diagram yourself: client -> gateway -> MCP / runtime -> LOS, plus the model account.
