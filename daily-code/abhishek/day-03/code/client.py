"""Lab 5 - Agent that uses tools from the local MCP server.

Keep server.py running in another terminal, then:
    cd daily-code/abhishek/day-03/code
    python client.py "Show me covenants for loan XYZ0000003385"
"""

import os
import sys
import asyncio
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

sys.path.insert(0, str(Path(__file__).resolve().parents[0]))
from lab1_model import model_account_session  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "shared" / "python" / "los_agents_common"))
from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402


def main(question: str):
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )
    tenant_token = os.environ["TENANT_TOKEN"]
    client = MCPClient(lambda: streamablehttp_client("http://localhost:8000/mcp"))

    with client:
        tools = client.list_tools_sync()
        print(f"Tools from MCP server: {[t.tool_name for t in tools]}")

        agent = Agent(
            model=model,
            tools=tools,
            hooks=[AuthTokenHook(inject_snake_case=True)],
        )

        async def run():
            async for event in agent.stream_async(
                question,
                invocation_state={"authToken": tenant_token},
            ):
                if "text" in event:
                    print(event["text"], end="", flush=True)
            print()

        asyncio.run(run())


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Show me covenants for loan XYZ0000003385"
    main(question)
