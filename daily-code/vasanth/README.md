# vasanth

My day-by-day work from the Cync Agent Bootcamp (team 3, Loans). Copied from the bootcamp repo's
`participants/vasanth` folder; the team capstone lives in that repo under `teams/team-3/capstone`.

| Day | Topic | Code |
|---|---|---|
| [day-01](day-01/README.md) | Calling Sonnet 4.6 across accounts, streaming | `lab1_model.py`, `lab1b_stream.py` |
| [day-02](day-02/README.md) | A Strands agent with LOS tools | `agent/main.py` |
| [day-03](day-03/README.md) | An MCP server for the loan tools | `mcp/server.py` |
| [day-04](day-04/README.md) | A bare AgentCore Runtime entrypoint | `hello_runtime.py` |

**Setup:** copy `.env.example` to `.env` and fill it in. Every script reads its settings from the environment;
no keys or tokens are in the code. The scripts expect the bootcamp's Python environment (boto3, strands,
bedrock-agentcore, mcp, and `los_agents_common` from the service repo).
