# Day 02 – A Strands agent with LOS tools

**Date:** 2026-12-15 to 2026-12-17

## What I covered
- Started as Lab 2 (first Strands agent) and grew through Labs 3 and 4: real LOS API calls as tools.
- `AuthTokenHook` adds the user's LOS token to every tool call, so the model never sees or invents it.
- The system prompt is in `code/agent/prompts/system_prompt.txt`.

## How to run
```bash
cd code/agent
python main.py "Which loans are open?"
```
It reuses the Lab 1 session from `../../../day-01/code/lab1_model.py`.

## Key learnings / questions
- The agent loop: the model asks for a tool, the code runs it, the result goes back to the model.
