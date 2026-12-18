# Python refresher (30 min, review of the HackerRank test)

**Claude Code: 🚫 Off.** You did the 10-problem HackerRank Python test before today. This session goes over the
ideas the labs depend on - it is not time to write new exercises.

## How it runs

| Mins | What |
|---|---|
| 5 | Trainer shows the test results by problem (no names) - which ideas were hardest |
| 10 | Trainer walks through problem 05 (decorator) and 07 (async `gather`) - the two that matter most for the labs |
| 10 | On your own: explain your answer to one problem you got right and one you didn't finish - the trainer picks people at random |
| 5 | Where each idea shows up in today's labs (table below) |

## The test problems and where they show up

| # | Problem | Idea | Where it matters this week |
|---|---|---|---|
| 01 | Read the prompt from a request | `json.loads`, `dict.get` | Every runtime request and tool result is JSON |
| 02 | Get a nested value | Walking nested dicts | Picking fields from LOS API responses |
| 03 | Mask a secret before logging | Strings, slicing | Never logging the tenant token |
| 04 | Find missing settings | Lists, `.get` | Reading `.env` / config at start-up |
| 05 | Count calls with a decorator | Decorators, `functools.wraps` | `@tool`, `@mcp.tool()`, `@app.entrypoint` |
| 06 | Describe a tool for the model | Building a JSON schema | What the model sees for each tool (Lab 2) |
| 07 | Fetch records at the same time | `async`, `asyncio.gather` | Entrypoints are async (Lab 7) |
| 08 | Join a streamed answer | Lists of dicts | Streaming events (Lab 1b) |
| 09 | A tiny agent loop | Loop + dict lookup | What Strands does for you (Lab 2) |
| 10 | Count records by status | Counting with a dict | Summarising tool results |

Want more practice? The [practice/](../../practice/README.md) exercises cover the same ideas in more depth
(`pytest practice/tests -q`).
