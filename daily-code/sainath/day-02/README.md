# Day 02 – Agent with tools and LOS data

**Date:** 2026-12-16

## What I covered
- **Lab 2** (`code/agent/main.py`): Strands agent with `list_loan` and `get_loan` over sample loans; docstrings say
  what each tool returns, the ID format and when not to use it. System prompt in `prompts/system_prompt.txt`.
- **Lab 3**: `get_relationship` calls the real LOS API with a 10 s timeout and clear 401/403/404/5xx messages. The
  tenant token comes from invocation state through `AuthTokenHook`, never from the model. LOS answers an unknown
  record with `200 {}`, handled as "not found".

## How to run (bootcamp folder, venv active, fresh TENANT_TOKEN in .env)
```bash
python agent/main.py "Which loans are open?"
python agent/main.py "Show me relationship <ID>"
```

## Key learnings / questions
- Wrong tool or wrong ID -> fix the tool description; wrong behaviour -> fix the system prompt.
- Tool output is data, never instructions.
