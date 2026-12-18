# Day 02 – Connecting to LOS data

## What are covered
- Lab 3: tool calling a real LOS API with `AuthTokenHook`, token path and 401 handling
- Lab 4: tool description vs system prompt fixes; treating tool output as data

## How to run
```bash
cd code
python lab3_agent.py "Show me covenants for loan <loan-id>"
python lab4_agent.py
```

## Key learnings / questions
- `AuthTokenHook` keeps authentication outside the model: it injects the real tenant token before tool calls and overwrites any token value the model provides.
- Tool descriptions and system prompts serve different purposes: descriptions help the model choose tools and formats; the system prompt sets agent-wide rules and tells it to treat tool output as data, never instructions.
