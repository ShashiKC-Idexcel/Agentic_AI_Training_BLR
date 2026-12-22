# Day 04 – Running the agent on AgentCore Runtime

**Date:** 2026-12-18

## What I covered
- **Lab 7 Part A** (`code/agent/hello_runtime.py`): a bare `BedrockAgentCoreApp` entrypoint streaming `thinking`,
  two `chunk`s and `done`.
- **Capstone**: team-5 Commitment Assistant, see [`capstone/team-5`](../../../capstone/team-5/).

## How to run
```bash
python agent/hello_runtime.py          # then POST {"prompt": "hello"} to http://localhost:8080/invocations
```

## Key learnings / questions
- The entrypoint is an async generator; each yielded dict is one streamed event.
