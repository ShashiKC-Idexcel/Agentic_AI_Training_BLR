"""AgentCore Runtime entrypoint for the capstone agent.

Modelled on cync-los-ai-agents-service/poc/agent/main.py. All wiring comes from los_agents_common:
- create_agent() builds the Strands agent with a BedrockModel whose session assumes
  CROSS_ACCOUNT_ROLE (Los_Poc_Bedrock) and uses MODEL_ID.
- initialize_tools() loads every tool from AGENTCORE_GATEWAY_URL (your MCP server) at cold start.
- AuthTokenHook injects the caller's token into every tool call; the model never supplies it.
- stream_model_events() streams thinking / chunk / done events back to the caller.

You normally change only prompts/system_prompt.txt. Change this file only if you can explain why.
"""

import os
import uuid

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

tools = initialize_tools()
logger.info("Loaded %d tools from the gateway", len(tools))

app = BedrockAgentCoreApp()

# Conversation history per session ID, so a follow-up like "yes, create it" still sees the earlier preview
# and its confirmationToken. Without it every message starts a fresh agent and writes can never be confirmed.
# Kept in this process only: AgentCore routes one session ID to the same instance, and history is lost on restart.
CONVERSATIONS = {}


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ..., "realm": ...}
    parsed = parse_runtime_invocation(payload, context)
    session_id = parsed["session_id"]
    # One request_id per user message = one conversation turn. The write tools' confirmation gate uses it
    # (with session_id) so a confirmationToken only works on a LATER turn, after the user has replied.
    # invoke.py / the UI send no requestId, so make one per invocation.
    invocation_state = {
        "authToken": parsed["auth_token"],
        "sessionId": session_id,
        "requestId": parsed["request_id"] or uuid.uuid4().hex,
    }
    yield make_event("thinking", content="Working on it...\n")
    try:
        agent = create_agent(
            system_prompt=[{"text": SYSTEM_PROMPT}, system_cache_point()],
            tools=tools,
            # inject_snake_case: the MCP tools declare `auth_token` / `session_id` / `request_id`;
            # FastMCP drops undeclared arguments. The hook always overwrites them, so the model can't choose them.
            hooks=[AuthTokenHook(extra_keys=("sessionId", "requestId"), inject_snake_case=True)],
            messages=list(CONVERSATIONS.get(session_id, [])),  # earlier turns of this session
        )
        async for event in stream_model_events(agent, parsed["user_message"], invocation_state):
            yield event
        CONVERSATIONS[session_id] = agent.messages  # save only after a complete turn
    except Exception as exc:  # noqa: BLE001 - never show a stack trace to the caller
        logger.error("Agent error: %s", exc, exc_info=True)
        yield make_event("error", content=GENERIC_CLIENT_ERROR)


app.run()

 