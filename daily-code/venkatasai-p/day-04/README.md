# Day 04 – Packaging & Deploying to AgentCore Runtime
Date: 2026-12-17

## What I covered
- Deploying a Strands agent to **AWS Bedrock AgentCore Runtime**
- ARM64 cross-compilation (`aarch64-manylinux_2_28`) — why it matters
- SAM/CloudFormation template for Agent Runtime + MCP Gateway + MCP Runtime
- Versioned S3 keys — why a timestamp in the key forces CloudFormation to redeploy
- The two-step write confirmation gate (`confirmationToken` pattern)

## How to run
```bash
cd daily-code/venkatasai-p/day-04/code
pip install bedrock-agentcore python-dotenv

# Required env vars (see bootcamp.env):
# RUNTIME_ROLE_ARN, CROSS_ACCOUNT_ROLE, MODEL_ID, GUARDRAIL_ID, GUARDRAIL_VERSION
# AGENTCORE_GATEWAY_URL (from stack output)
# TENANT_TOKEN

python hello_runtime.py   # Lab 7 Part A — streams thinking -> chunk -> done
```

## Checkpoint answers

### Q: payload vs context
- **payload** — caller-controlled: `prompt`, `authToken`, `sessionId`
- **context** — runtime metadata: request ID, function name, timeout info. Not controllable by caller.

### Q: Why ARM64?
AgentCore Runtime runs on Linux ARM64. Building with the wrong arch (Windows x86-64) produces
`.so` extensions for the wrong CPU. Failure: CloudFormation `NotStabilized` — container starts
but Python crashes on import. Fix: `uv pip install --python-platform aarch64-manylinux_2_28`.

### Q: Why timestamp in S3 key?
If you reuse the same key, CloudFormation sees no parameter change and skips the Runtime update.
The timestamp (`agent_package-20261217-110608.zip`) forces a new key every deploy, ensuring
CloudFormation detects the change and updates the Runtime with new code.

### Q: Permission chain for Sonnet 4.6
1. POC account: `team-2-capstone-runtime-role` has `sts:AssumeRole` on the model role
2. Model account: `Los-Poc-Bedrock-CrssAcc-Role` has `bedrock:InvokeModel*`, trusts the POC role
3. Model account SCP requires the guardrail ID on every Bedrock call

### Q: Why can't the model self-confirm a write?
1. `confirmationToken` = SHA-256(salt + kind + args) — model can't compute it
2. `@app.entrypoint` ends its turn after streaming the preview — cannot call a tool again in the same turn
3. System prompt says "END YOUR TURN" after showing a preview

### Q: hello_runtime.py vs main.py
| Aspect | hello_runtime.py | main.py (capstone) |
|--------|------------------|---------------------|
| Events | hardcoded thinking/chunk/done | real model streaming |
| Token | ignored (echo) | parse_runtime_invocation → AuthTokenHook → tools |
| Tools | none | 10 MCP tools via initialize_tools() |
| Memory | none | session memory via agentcore_memory_session |
