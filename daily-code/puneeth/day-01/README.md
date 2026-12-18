# Day 01 – Model connection and first agent

## What are covered
- Lab 1: cross-account STS AssumeRole and Bedrock `converse()` call
- Lab 1b: streaming events and adaptive thinking
- Lab 2: first Strands agent with tools (`list_loans`, `get_loan`)

## How to run
```bash
cd code
python lab1_model.py
python lab1b_stream.py
python agent/main.py
```

## Key learnings / questions
- Cross-account Bedrock calls require temporary credentials from STS `AssumeRole`, keeping model access separate from laptop SSO credentials.
- Strands agents need clear tool docstrings and type hints because they determine when the model chooses each tool and what inputs it sends.
