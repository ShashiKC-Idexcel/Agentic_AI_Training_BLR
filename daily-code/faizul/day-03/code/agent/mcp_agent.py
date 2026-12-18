"""Lab 5 A3 - the agent uses the covenant tools through the MCP server, not in-process.

Start the server first:  cd participants/faizul/mcp && python server.py
Then:                    cd participants/faizul/agent && python mcp_agent.py "Show me covenant 1027501"
                         python mcp_agent.py --camel "Call describe_token"   # AuthTokenHook() without snake_case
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

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "day-1"))
sys.path.insert(0, str(HERE.parents[4] / "shared" / "python" / "los_agents_common"))
from lab1_model import model_account_session  # noqa: E402
from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402

MCP_URL = os.environ.get("MY_MCP_URL", f"http://localhost:{os.environ.get('MCP_PORT', '8000')}/mcp")
PROMPT = (HERE.parent / "prompts" / "system_prompt.txt").read_text()


def main(question: str, snake_case: bool) -> None:
    model = BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
                         guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    client = MCPClient(lambda: streamablehttp_client(MCP_URL))
    with client:                                    # the agent must be used inside this block
        tools = client.list_tools_sync()
        print("MCP tools:", [t.tool_name for t in tools])
        agent = Agent(model=model, tools=tools, system_prompt=PROMPT,
                      hooks=[AuthTokenHook(inject_snake_case=snake_case)])
        agent(question, invocation_state={"authToken": os.environ.get("TENANT_TOKEN", "")})
        print()


if __name__ == "__main__":
    args = sys.argv[1:]
    camel = "--camel" in args
    question = " ".join(a for a in args if a != "--camel") or "Show me covenant 1027501"
    main(question, snake_case=not camel)
