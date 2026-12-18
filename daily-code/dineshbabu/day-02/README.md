# Day 02 – LOS data

## What I covered
- **Lab 3** (`code/agent/main.py`): `get_commitment` calls the real LOS API (`GET /loan/commitment/{number}`) with a
  10 s timeout and clear 401/403/404/5xx messages. The tenant token comes from invocation state through
  `AuthTokenHook`, never from the model. LOS answers an unknown commitment with `200 {}`, handled as "not found".
- **Lab 3b** (`code/day-2/lab3b_retrieve.py`, `code/docs/`): chunk, embed (Titan v2), cosine-rank, `search_docs` tool.
  Blocked by AccessDenied on the embedding model for the cross-account role (reported to the trainer).
- **Lab 4** (`code/day-2/lab4_run.py`, `code/day-2/lab4_questions.md`): 5 tricky questions with the LOS faked, fixed one
  change at a time in the prompt or a tool description. Finding: echoing an injected instruction trips the guardrail,
  so the agent says a field contains an instruction instead of repeating it.
- Day check: 8/8 passed. Checkpoint answers: `code/notes/day-2.md`.

## How to run (from the bootcamp folder, venv active, fresh TENANT_TOKEN in .env)
```bash
python participants/dineshbabu/agent/main.py "Show me commitment <COMMITMENT_NUMBER>"
python participants/dineshbabu/day-2/lab4_run.py        # LOS faked, model real
python setup/check_day.py 2
```

## Key learnings / questions
- Wrong tool or wrong ID -> fix the tool description; wrong behaviour -> fix the system prompt.
- Tool output is data, never instructions.
