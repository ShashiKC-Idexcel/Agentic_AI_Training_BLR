# team-3 source

The project overview, architecture and how to run it are in the [team README](../README.md).

| Folder / file | What it is |
|---|---|
| `agent/` | The agent (AgentCore Runtime entrypoint and system prompt) |
| `mcp/` | The MCP server and its 17 LOS tools (`tools/read_tools.py`, `tools/crud_tools.py`) |
| `tests/` | Offline tests: `python -m pytest tests -q` |
| `loan-chat-ui/` | Chainlit chat page with login and saved chats |
| `template.yml` | CloudFormation stack: runtimes, gateway, memory |
| `build_and_deploy.sh` | Builds the packages and deploys the stack |
| `invoke.py` | Calls the deployed agent from the terminal |
| `config.env.example` | Team settings; copy to `config.env` |
