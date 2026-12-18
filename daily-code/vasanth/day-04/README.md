# Day 04 – AgentCore Runtime

**Date:** 2026-12-17

## What I covered
- Lab 7 Part A: the smallest AgentCore Runtime entrypoint, run locally and streamed.

## How to run
```bash
cd code
python hello_runtime.py
# second terminal:
curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi"}'
```

## Key learnings / questions
- `payload` is what the caller sends; `context` is what the runtime adds, such as the session.
