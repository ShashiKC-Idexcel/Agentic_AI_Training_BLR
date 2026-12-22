# Day 01 – Connecting to the model

**Date:** 2026-12-15

## What I covered
- **Lab 1** (`code/day-1/lab1_model.py`): assume the cross-account role with STS, then call the model through the
  Bedrock guardrail with raw `converse` and with a Strands `BedrockModel` + `Agent`.
- **Lab 1b** (`code/day-1/lab1b_stream.py`): `converse_stream` with adaptive thinking (`--think`), time to first
  token, stop reason and token counts.

## How to run (bootcamp folder, venv active)
```bash
aws sso login --profile poc-agents
python lab1_model.py
python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"
```

## Key learnings / questions
- The model lives in another account: the code needs the cross-account role, and every call must carry the guardrail.
- Strands builds a tool's name, description and schema from the function name, docstring and type hints.
