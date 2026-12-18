# 05 - Running the agent on AgentCore Runtime (POC account)

## The entrypoint

```python
from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "")
    ...                       # build agent, stream the answer
    yield chunk               # streaming responses are async generators

if __name__ == "__main__":
    app.run()                 # local: POST http://localhost:8080/invocations
```

- **payload** = the request body (prompt and anything the caller sends).
- **context** = runtime information (session, request headers).
- Reference: `collateral_agent_src/src/agentcore/crud/cl_crud_agent_main.py`, `poc/agent/main.py`.

## Resources that matter in the template

You know SAM - only these types are new:

| Type | Purpose |
|---|---|
| `AWS::BedrockAgentCore::Runtime` | Hosts your agent (or your MCP server) |
| `AWS::BedrockAgentCore::Memory` | Session memory |
| `AWS::BedrockAgentCore::GatewayTarget` | Registers your MCP server on the gateway |

Environment variables your runtime needs: `CROSS_ACCOUNT_ROLE`, `AWS_REGION`, `MODEL_ID`, `AGENTCORE_GATEWAY_URL`,
LOS base URL. The execution role must be allowed to assume `CROSS_ACCOUNT_ROLE`.

## POC rules

- Deploy with `sam deploy` (or the POC build script) **into the POC account only**, with your `TEAM_PREFIX` on every name.
- Do not edit `buildspec.yml`, the CYNC-Security macro usage, or anything in the dev pipeline.

## Gotchas already hit in the POC (from `poc/README.md`)

| Gotcha | What happens | Do this |
|---|---|---|
| Runtime is **Linux ARM64** | Zip uploads fine, runtime refuses to start -> `NotStabilized` rollback | Build with `--platform manylinux2014_aarch64` |
| Runtime **does not build from source** | Code change without re-upload "deploys" and changes nothing | Always rebuild + upload the zip |
| **Same S3 key** reused | CloudFormation sees no change, reports success, old code keeps running | Version the key every push (timestamp) |
| `Description` > 1024 chars | Whole template rejected | Put long notes in YAML comments |
| Account at the **IAM role limit** | Stacks that create roles fail | Reuse the shared role named by the trainer |
| `cfn-lint E3006` on AgentCore types | Stale lint spec - not a real error | Trust `aws cloudformation validate-template` |

Confirm new code is live: `aws bedrock-agentcore-control get-agent-runtime ... --query lastUpdatedAt`.
