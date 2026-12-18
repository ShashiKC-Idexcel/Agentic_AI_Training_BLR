"""AgentCore Runtime entrypoint for the capstone agent.

Modelled on cync-los-ai-agents-service/poc/agent/main.py. All wiring comes from los_agents_common:
- create_agent() builds the Strands agent with a BedrockModel whose session assumes
  CROSS_ACCOUNT_ROLE (Los_Poc_Bedrock) and uses MODEL_ID.
- initialize_tools() loads every tool from AGENTCORE_GATEWAY_URL (your MCP server) on every request.
- AuthTokenHook injects the caller's token into every tool call; the model never supplies it.
- stream_model_events() streams thinking / chunk / done events back to the caller.
- agentcore_memory_session() keeps the conversation in AgentCore Memory (AGENTCORE_MEMORY_ID), so a follow-up
  like "yes, create it" is understood. Each session id has its own conversation.

You normally change only prompts/system_prompt.txt. Change this file only if you can explain why.
"""

import asyncio
import os

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from los_agents_common.agentcore.hooks import AuthTokenHook
from los_agents_common.agentcore.mcp_tools import initialize_tools
from los_agents_common.agentcore.prompt_loader import load_prompt_file
from los_agents_common.agentcore.session import (
    agentcore_memory_session, create_agent, parse_runtime_invocation, system_cache_point,
)
from los_agents_common.agentcore.streaming import make_event, stream_model_events
from los_agents_common.util.logger_util import configure_logger

logger = configure_logger(__name__)

GENERIC_CLIENT_ERROR = "Something went wrong while answering. Please try again."
SYSTEM_PROMPT = load_prompt_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "system_prompt.txt"))

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ..., "realm": ...}
    parsed = parse_runtime_invocation(payload, context)
    yield make_event("thinking", content="Working on it...\n")
    try:
        # Per request, not at startup: AgentCore reuses the started agent for later sessions, and the gateway
        # ends a connection after 15 minutes ("Session terminated"). A thread, as it calls asyncio.run().
        tools = await asyncio.to_thread(initialize_tools)
        logger.info("Loaded %d tools from the gateway", len(tools))
        with agentcore_memory_session(session_id=parsed["session_id"], actor_id=parsed["actor_id"]) as session_manager:
            agent = create_agent(
                session_manager=session_manager,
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


app.run()
