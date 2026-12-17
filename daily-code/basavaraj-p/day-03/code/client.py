"""Strands agent that uses the tools of server.py.

    Terminal 1: python server.py
    Terminal 2: python client.py "List the latest in-process loans"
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

# Reuse your Lab 1 cross-account session.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab1_model import model_account_session  # noqa: E402

from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402

MCP_URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")

model = BedrockModel(
    model_id=os.environ["MODEL_ID"],
    boto_session=model_account_session(),
    guardrail_id=os.environ["GUARDRAIL_ID"],
    guardrail_version=os.environ["GUARDRAIL_VERSION"],
)

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Ping the server"
    mcp_client = MCPClient(lambda: streamablehttp_client(MCP_URL))
    with mcp_client:  # the agent must be called inside this block
        agent = Agent(model=model, tools=mcp_client.list_tools_sync(), hooks=[AuthTokenHook()])
        agent(question, invocation_state={"authToken": os.environ["TENANT_TOKEN"]})
