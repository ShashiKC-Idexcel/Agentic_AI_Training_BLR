# Day 02 – Strands Agents & Tool Calling
Date: 2026-12-15

## What I covered
- Building an agent with the **Strands SDK** (`strands-agents`)
- Defining tools with `@tool` decorator and proper docstrings (the model reads them)
- **AuthTokenHook**: injecting the tenant JWT into every tool call server-side
  so the model can never read, invent, or change the token
- Calling real Cync LOS REST endpoints from tools
- Understanding `invocation_state` vs tool arguments

## How to run
```bash
cd daily-code/venkatasai-p/day-02/code
pip install strands-agents boto3 requests python-dotenv

# Required env vars:
# TENANT_TOKEN=<your JWT from trainer>
# LOS_API_BASE_URL=https://losdevapi.cyncsoftware.com
# MODEL_ID=us.anthropic.claude-sonnet-4-6
# CROSS_ACCOUNT_ROLE=arn:aws:iam::<model-account>:role/<role-name>
# GUARDRAIL_ID=<guardrail-id>
# GUARDRAIL_VERSION=<version>

# Lab 3: Strands agent with LOS tools
python lab3_agent.py "Show me collateral XYZ0027727COL"

# Full agent (with AuthTokenHook)
python main.py "What collateral tools do you have?"
```

## Key learnings
- **AuthTokenHook** runs before every tool call and overwrites `authToken` from `invocation_state`.
  The model never touches the token — it cannot exfiltrate or forge it.
- Tool docstrings are critical — the model reads them to decide which tool to call and when.
- `inject_snake_case=True` on `AuthTokenHook` is required when tools declare `auth_token`
  (snake_case) instead of `authToken` (camelCase).
- The LOS API expects a bare JWT (no "Bearer " prefix) in the Authorization header.
