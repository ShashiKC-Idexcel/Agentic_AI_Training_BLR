"""AgentCore Runtime entrypoint for the capstone agent.

Modelled on cync-los-ai-agents-service/poc/agent/main.py. All wiring comes from los_agents_common:
- create_agent() builds the Strands agent with a BedrockModel whose session assumes
  CROSS_ACCOUNT_ROLE (Los_Poc_Bedrock) and uses MODEL_ID.
- initialize_tools() loads every tool from AGENTCORE_GATEWAY_URL (your MCP server) at cold start.
- AuthTokenHook injects the caller's token into every tool call; the model never supplies it.
- stream_model_events() streams thinking / chunk / done events back to the caller.

You normally change only prompts/system_prompt.txt. Change this file only if you can explain why.
"""

import asyncio
import os

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from los_agents_common.agentcore.hooks import AuthTokenHook
from los_agents_common.agentcore.mcp_tools import initialize_tools
from los_agents_common.agentcore.prompt_loader import load_prompt_file
from los_agents_common.agentcore.session import create_agent, parse_runtime_invocation, system_cache_point
from los_agents_common.agentcore.streaming import make_event, stream_model_events
from los_agents_common.util.logger_util import configure_logger

logger = configure_logger(__name__)

GENERIC_CLIENT_ERROR = "Something went wrong while answering. Please try again."
SYSTEM_PROMPT = load_prompt_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "system_prompt.txt"))

# Tools are loaded per request, not once at cold start: a warm runtime that sat idle keeps a gateway MCP
# session the gateway has already closed, and every tool call then fails with "Session terminated".
# initialize_tools() uses asyncio.run, so it runs in a worker thread (the entrypoint is already async).


async def _load_tools():
    tools = await asyncio.to_thread(initialize_tools)
    logger.info("Loaded %d tools from the gateway", len(tools))
    return tools


def _close(tools) -> None:
    for client in {id(t.mcp_client): t.mcp_client for t in tools}.values():
        try:
            client.stop(None, None, None)
        except Exception:  # noqa: BLE001 - closing a finished session must never fail the answer
            logger.warning("Could not close an MCP client", exc_info=True)

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ..., "realm": ...}
    parsed = parse_runtime_invocation(payload, context)
    yield make_event("thinking", content="Working on it...\n")
    tools = []
    try:
        tools = await _load_tools()
        agent = create_agent(
            system_prompt=[{"text": SYSTEM_PROMPT}, system_cache_point()],
            tools=tools,
            # inject_snake_case: the MCP tools declare `auth_token`; FastMCP drops undeclared arguments.
            hooks=[AuthTokenHook(inject_snake_case=True)],
        )
        async for event in stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]}):
            yield event
    except Exception as exc:  # noqa: BLE001 - never show a stack trace to the caller
        logger.error("Agent error: %s", exc, exc_info=True)
        yield make_event("error", content=GENERIC_CLIENT_ERROR)
    finally:
        _close(tools)


app.run()
