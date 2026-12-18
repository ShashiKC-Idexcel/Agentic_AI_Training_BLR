# Glossary

| Term | Meaning |
|---|---|
| Agent | Code that lets a model decide which tools to call, in a loop, until the task is done |
| Agent loop | Reason -> call tool -> read result -> repeat |
| AgentCore Runtime | AWS service that hosts an agent or MCP server (Linux ARM64) |
| AgentCore Gateway | Exposes tools over MCP to agents and external clients |
| AgentCore Memory | Stores session history / long-term facts |
| AuthTokenHook | Strands hook in `los_agents_common` that injects the tenant token into every tool call |
| BedrockAgentCoreApp | Wrapper that turns your function into a Runtime entrypoint (`@app.entrypoint`) |
| Context window | Everything the model sees in one call, measured in tokens |
| CROSS_ACCOUNT_ROLE | Role in the model account that POC code assumes to call Bedrock |
| Eval preset | A test question with the expected behaviour (right tool, refusal, no guessing) |
| FastMCP | Python library for writing MCP servers (`mcp.server.fastmcp`) |
| Inference profile | Bedrock ID that routes a model across regions; sometimes required instead of the model ID |
| Interceptor | Gateway Lambda that moves the caller's `Authorization` token into `params._meta` |
| MCP | Model Context Protocol - standard for exposing tools/data to AI clients |
| POC account | The AWS account used for this training; separate from dev |
| Prompt injection | Text in user input or data that tries to give the model instructions |
| SigV4 | AWS request signing; used by agents calling the gateway |
| Strands Agents | Python agent framework used in the service repo |
| Streamable HTTP | MCP transport for remote servers (`/mcp` path) |
| Tenant JWT | Token identifying tenant and user; decides whose LOS data is returned |
| Tool | A function the model can ask your code to run |
