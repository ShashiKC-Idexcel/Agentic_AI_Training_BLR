# Team-6 — Cync LOS Tickler Agent (Capstone)

AI assistant for **Cync LOS Tickler** records (`cync-los-covenant-service` `/covenant/ticklers*`), deployed on **Amazon Bedrock AgentCore Runtime + Gateway + Memory** with a **FastMCP** tool server and a **Streamlit** demo UI.

## Architecture

![Architecture Diagram](./docs/architecture-diagram.png)

- **Client:** `src/invoke.py` (CLI) and `src/app.py` (Streamlit UI) send `prompt`, `sessionId`, and `authToken` (`TENANT_TOKEN`).
- **AgentRuntime (`team_6_capstone_agent`):** `BedrockAgentCoreApp` (`src/agent/main.py`) using `los_agents_common`, `AuthTokenHook(inject_snake_case=True)`, and `AgentMemory` (`team_6_capstone_memory`) for multi-turn confirmation flows.
- **Model:** Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`) in `Los_Poc_Bedrock` (`382773571874`) via `CROSS_ACCOUNT_ROLE` and Bedrock Guardrail `wikiohcy36my` (v16).
- **McpGateway (`team-6-capstone-gw`) -> McpRuntime (`team_6_capstone_mcp`):** FastMCP server exposing:
  - **Read tools (`src/mcp/tools/read_tools.py`):** `list_ticklers`, `get_tickler`, `browse_ticklers`, `get_tickler_comments`, `token_check`
  - **Write tools (`src/mcp/tools/crud_tools.py`):** `create_tickler`, `update_tickler`, `update_tickler_evaluation_comment`, `delete_tickler` (every write behind `confirmation_gate`)

## How to run

1. Configure `src/config.env` from `src/config.env.example` (set `TEAM_PREFIX=team-6`, `ARTIFACT_BUCKET`, `RUNTIME_ROLE_ARN`) and set `TENANT_TOKEN` in `.env` (see `.env.example`).
2. Run offline unit tests:
   ```bash
   cd src
   pytest tests -q
   ```
3. Build and deploy to `Idexcel_Customers` (`614414489128`):
   ```bash
   aws sso login --profile poc-agents
   ./build_and_deploy.sh
   ```
4. Invoke via CLI or Streamlit:
   ```bash
   python invoke.py "Get tickler 1012501"
   streamlit run app.py
   ```
5. Run live POC smoke tests (optional):
   ```bash
   RUN_SMOKE_TESTS=1 pytest tests/test_smoke.py -q
   ```
