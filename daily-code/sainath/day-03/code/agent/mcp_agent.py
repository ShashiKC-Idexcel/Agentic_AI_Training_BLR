"""Lab 5 - the same agent, but its tools come from my MCP server instead of in-process @tool functions.

    # terminal 1
    cd mcp && python server.py
    # terminal 2
    python agent/mcp_agent.py "Call describe_token"
    python agent/mcp_agent.py "Which loans are open?"

MCP_URL overrides the server URL (default http://localhost:8000/mcp).
"""

import os
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient
from los_agents_common.agentcore.hooks import AuthTokenHook

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "day-01" / "code" / "day-1"))  # repo layout
sys.path.insert(0, str(HERE.parent / "day-1"))   # when copied into the bootcamp folder
from lab1_model import model_account_session  # noqa: E402

MCP_URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")


def main(question: str) -> None:
    token = os.environ.get("TENANT_TOKEN", "")
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )
    client = MCPClient(lambda: streamablehttp_client(MCP_URL))
    with client:  # the agent must be used inside this block - the MCP session closes on exit
        tools = client.list_tools_sync()
        print(f"MCP tools from {MCP_URL}: {', '.join(t.tool_name for t in tools)}\n")
        agent = Agent(
            model=model,
            tools=tools,
            # The MCP tools declare auth_token (snake_case). Without inject_snake_case the hook writes only
            # authToken, FastMCP drops it as undeclared, and the tool sees no token.
            hooks=[AuthTokenHook(inject_snake_case=True)],
        )
        agent(question, invocation_state={"authToken": token})


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or "Call describe_token and tell me whether a token arrived.")
