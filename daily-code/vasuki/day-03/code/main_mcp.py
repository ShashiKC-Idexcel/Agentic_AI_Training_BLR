import os
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient

sys.path.append(str(Path(__file__).resolve().parents[4] / "shared" / "python" / "los_agents_common"))
from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402


load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

# Reuse your Lab 1 cross-account session (participants/<YOUR_NAME>/day-1/lab1_model.py).
sys.path.append(str(Path(__file__).resolve().parents[1] / "day-1"))
from lab1_model import model_account_session  # noqa: E402


def run_with_mcp(question: str):
    client = MCPClient(lambda: streamablehttp_client("http://localhost:8000/mcp"))
    with client:
        tools = client.list_tools_sync()
        agent = Agent(
            model=BedrockModel(
                model_id=os.environ["MODEL_ID"],
                boto_session=model_account_session(),
                guardrail_id=os.environ["GUARDRAIL_ID"],
                guardrail_version=os.environ["GUARDRAIL_VERSION"],
            ),
            tools=tools,
            hooks=[AuthTokenHook(inject_snake_case=True)],
            system_prompt=open(Path(__file__).resolve().parent / "prompts" / "system_prompt.txt").read(),
        )
        agent(question, authToken=os.environ["TENANT_TOKEN"])


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "What are the details of loan request XYZ0000034402?"
    run_with_mcp(question)
