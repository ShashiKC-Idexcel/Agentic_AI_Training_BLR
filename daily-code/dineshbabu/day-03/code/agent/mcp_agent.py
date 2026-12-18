"""Lab 5 step A3 - the same agent, but its tools come from my MCP server instead of in-process @tool functions.

    # terminal 1
    cd participants/dineshbabu/mcp && python server.py
    # terminal 2
    python participants/dineshbabu/agent/mcp_agent.py "Call describe_token"
    python participants/dineshbabu/agent/mcp_agent.py "Show me commitment <number>"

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

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day-1"))
from lab1_model import model_account_session  # noqa: E402

sys.path.insert(0, str(HERE.parents[3] / "shared" / "python" / "los_agents_common"))
from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402

MCP_URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")


def build_model() -> BedrockModel:
    return BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )


def main(question: str) -> None:
    system_prompt = (HERE / "prompts" / "system_prompt.txt").read_text(encoding="utf-8")
    client = MCPClient(lambda: streamablehttp_client(MCP_URL))
    with client:  # the agent must be used inside this block - the MCP session closes on exit
        tools = client.list_tools_sync()
        print(f"MCP tools from {MCP_URL}: {', '.join(t.tool_name for t in tools)}\n")
        agent = Agent(
            model=build_model(),
            tools=tools,
            system_prompt=system_prompt,
            # The MCP tools declare auth_token (snake_case). Without inject_snake_case the hook writes only
            # authToken, FastMCP drops it as undeclared, and the tool sees no token.
            hooks=[AuthTokenHook(inject_snake_case=True)],
        )
        agent(question, invocation_state={"authToken": os.environ.get("TENANT_TOKEN", "")})


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or "Call describe_token and tell me whether a token arrived.")
