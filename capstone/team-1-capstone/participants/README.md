# Your own folder - every lab, Day 1 to Day 5

All labs are **individual**. Each person works in `participants/<YOUR_NAME>/`, using the `PARTICIPANT` name from your
`.env` (lowercase first name, e.g. `priya`). Only the capstone is team work - see [teams/README.md](../teams/README.md).

```
participants/priya/
  day-1/        Lab 1 lab1_model.py, Lab 1b lab1b_stream.py
  agent/        Lab 2 onwards - your agent (main.py, prompts/system_prompt.txt), Lab 7 hello_runtime.py
  mcp/          Lab 5 - your MCP server (server.py)
  docs/         Lab 3b - documents for retrieval (no customer data)
  notes/        day-1.md ... day-5.md - checkpoint answers, in your own words, no Claude Code
```

Set this once in every terminal so the lab commands work as written:

```bash
export ME=$(grep '^PARTICIPANT=' .env | cut -d= -f2)      # e.g. priya
```

Never commit `.env`, tokens or test data with customer information.
