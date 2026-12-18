"""Run the capstone agent on your laptop against the LOCAL MCP server (no gateway, no deploy).

Same entrypoint logic as agent/main.py (create_agent, AuthTokenHook(inject_snake_case=True),
stream_model_events), with two local-only differences:
- tools come from http://localhost:8000/mcp over plain streamable HTTP, not from the gateway with SigV4
- one agent is kept per sessionId, so `local_invoke.py --session <id> "Yes, go ahead"` can confirm a write

Not packaged: build_and_deploy.sh copies only agent/ and mcp/.

    ./local/run_local.sh            # starts the MCP server (8000) and this agent (8080)
    python local/local_invoke.py "List the covenants for entity XYZ0119427C"
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
CAPSTONE = HERE.parent
BOOTCAMP = next(p for p in CAPSTONE.parents if (p / "setup" / "check_setup.py").exists())
load_dotenv(CAPSTONE / "config.env")
load_dotenv(BOOTCAMP / ".env")
load_dotenv(BOOTCAMP / "bootcamp.env")          # CROSS_ACCOUNT_ROLE, MODEL_ID, GUARDRAIL_*, AWS_PROFILE, AWS_REGION
sys.path.insert(0, str(BOOTCAMP.parent / "shared" / "python" / "los_agents_common"))   # not pip-installed locally

from bedrock_agentcore.runtime import BedrockAgentCoreApp  # noqa: E402
from mcp.client.streamable_http import streamablehttp_client  # noqa: E402
from strands.tools.mcp import MCPClient  # noqa: E402

from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402
from los_agents_common.agentcore.prompt_loader import load_prompt_file  # noqa: E402
from los_agents_common.agentcore.session import create_agent, parse_runtime_invocation, system_cache_point  # noqa: E402
from los_agents_common.agentcore.streaming import make_event, stream_model_events  # noqa: E402
from los_agents_common.util.logger_util import configure_logger  # noqa: E402

logger = configure_logger(__name__)

GENERIC_CLIENT_ERROR = "Something went wrong while answering. Please try again."
SYSTEM_PROMPT = load_prompt_file(str(CAPSTONE / "agent" / "prompts" / "system_prompt.txt"))
MCP_URL = os.environ.get("LOCAL_MCP_URL", f"http://localhost:{os.environ.get('MCP_PORT', '8000')}/mcp")

mcp_client = MCPClient(lambda: streamablehttp_client(MCP_URL))
mcp_client.start()                                   # kept open for the life of the process
tools = mcp_client.list_tools_sync()
logger.info("Loaded %d tools from %s: %s", len(tools), MCP_URL, [t.tool_name for t in tools])

_agents: dict = {}                                   # sessionId -> Agent (local stand-in for runtime sessions)

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ...}
    parsed = parse_runtime_invocation(payload, context)
    yield make_event("thinking", content="Working on it...\n")
    try:
        session_id = payload.get("sessionId") or "local"
        agent = _agents.get(session_id)
        if agent is None:
            agent = create_agent(
                system_prompt=[{"text": SYSTEM_PROMPT}, system_cache_point()],
                tools=tools,
                hooks=[AuthTokenHook(inject_snake_case=True)],
            )
            _agents[session_id] = agent
        async for event in stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]}):
            yield event
    except Exception as exc:  # noqa: BLE001 - never show a stack trace to the caller
        logger.error("Agent error: %s", exc, exc_info=True)
        yield make_event("error", content=GENERIC_CLIENT_ERROR)


if __name__ == "__main__":
    try:
        app.run(port=int(os.environ.get("AGENT_PORT", "8080")))   # POST http://localhost:8080/invocations
    finally:
        mcp_client.stop(None, None, None)
