# Day 01 – Connecting to the model

## What I covered
- **Lab 1** (`code/day-1/lab1_model.py`): assume the cross-account role with STS, call Sonnet 4.6 through the Bedrock
  guardrail with raw `converse` and with a Strands `BedrockModel`. Break-it tests: wrong role ARN, wrong region, model id without `us.`.
- **Lab 1b** (`code/day-1/lab1b_stream.py`): `converse_stream` - answer and reasoning streamed live, adaptive thinking
  with `--think`, time to first token, stop reason, token counts.
- **Lab 2**: first Strands agent with `@tool` functions over sample loans; it grew into the Day 2 agent
  (`day-02/code/agent/main.py`).
- Checkpoint answers: `code/notes/day-1.md`.

## How to run (from the bootcamp folder, venv active)
```bash
aws sso login --profile poc-agents
cd participants/dineshbabu/day-1
python lab1_model.py
python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"
```

## Key learnings / questions
- The model lives in another account: the code needs the cross-account role, and every call must carry the guardrail.
- Strands builds a tool's name, description and schema from the function name, docstring and type hints.
