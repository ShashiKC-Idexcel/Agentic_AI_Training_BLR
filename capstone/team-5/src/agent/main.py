"""AgentCore Runtime entrypoint for the capstone agent.

Modelled on cync-los-ai-agents-service/poc/agent/main.py. All wiring comes from los_agents_common:
- create_agent() builds the Strands agent with a BedrockModel whose session assumes
  CROSS_ACCOUNT_ROLE (Los_Poc_Bedrock) and uses MODEL_ID.
- initialize_tools() loads every tool from AGENTCORE_GATEWAY_URL (your MCP server) - on the first request.
- AuthTokenHook injects the caller's token into every tool call; the model never supplies it.
- stream_model_events() streams thinking / chunk / done events back to the caller.

You normally change only prompts/system_prompt.txt. Change this file only if you can explain why.

Team-5 change - when the MCP session to the gateway is opened:
initialize_tools() opens ONE MCP session to the gateway. A session opened at import time broke: AgentCore prepares
containers ahead of the request (~88 s, container_init_to_request_received_ms in the log), and by the time the request
arrived the first tool call failed with "McpError: Session terminated" - the model then told the user their session
expired. So current_tools() opens the session on the first request in the container, and reloads it once it is
TOOLS_MAX_AGE_SECONDS old (well under the gateway's 900 s SessionTimeoutInSeconds), stopping the old client. It runs in
a worker thread: initialize_tools() uses asyncio.run(), which cannot be called inside this async entrypoint.
"""

import asyncio
import copy
import os
import time
from collections import OrderedDict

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

# Must stay below the gateway's SessionTimeoutInSeconds (900 in template.yml).
TOOLS_MAX_AGE_SECONDS = int(os.environ.get("TOOLS_MAX_AGE_SECONDS", "600"))

# Tools are NOT loaded at import. AgentCore prepares containers ahead of the request (the log shows
# container_init_to_request_received_ms ~ 88 s); an MCP session opened at import in such a container is already gone
# when the request arrives ("McpError: Session terminated" on the first tool call). So the first request opens it.
tools: list = []
tools_loaded_at = 0.0
_reload_lock = asyncio.Lock()


def _stop_clients(old_tools) -> None:
    """Close the MCP client(s) behind an old tool set; all tools from one load share one client."""
    clients = {id(c): c for c in (getattr(t, "mcp_client", None) for t in old_tools) if c is not None}
    for client in clients.values():
        try:
            client.stop(None, None, None)
        except Exception as exc:  # noqa: BLE001 - the old session may already be gone
            logger.warning("Old MCP client did not stop cleanly: %s", exc)


async def current_tools():
    """The tool set: opened on the first request of this container, reloaded once older than TOOLS_MAX_AGE_SECONDS."""
    global tools, tools_loaded_at
    async with _reload_lock:
        age = time.monotonic() - tools_loaded_at
        if tools and age < TOOLS_MAX_AGE_SECONDS:
            return tools
        old = tools
        tools = await asyncio.to_thread(initialize_tools)
        tools_loaded_at = time.monotonic()
        if old:
            logger.info("Reloaded %d tools from the gateway (previous set was %.0f s old)", len(tools), age)
            _stop_clients(old)
        else:
            logger.info("Loaded %d tools from the gateway (first request in this container)", len(tools))
        return tools


app = BedrockAgentCoreApp()

# Conversation per session, kept in this container. A new agent is built on every request, so without this a
# follow-up turn ("yes, go ahead" after a write preview) had no history and the confirmation never reached the tool.
# AgentCore sends every request of one runtimeSessionId to the same container, so in-memory history is enough here
# (the production option is AgentCore Memory, which needs a Memory resource in template.yml).
MAX_SESSIONS = 50
_histories: "OrderedDict[str, list]" = OrderedDict()


def _history(session_id: str) -> list:
    """A copy of the session's earlier messages ([] for a new session)."""
    return copy.deepcopy(_histories.get(session_id, [])) if session_id else []


def _remember(session_id: str, messages: list) -> None:
    if not session_id:
        return
    kept = copy.deepcopy(messages)
    # A blocked/empty reply can leave the user's turn last; two user turns in a row would break the next model call.
    while kept and kept[-1].get("role") == "user":
        kept.pop()
    _histories[session_id] = kept
    _histories.move_to_end(session_id)
    while len(_histories) > MAX_SESSIONS:
        _histories.popitem(last=False)


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ..., "realm": ...}
    parsed = parse_runtime_invocation(payload, context)
    session_id = parsed.get("session_id") or ""
    yield make_event("thinking", content="Working on it...\n")
    try:
        agent = create_agent(
            system_prompt=[{"text": SYSTEM_PROMPT}, system_cache_point()],
            tools=await current_tools(),
            messages=_history(session_id),       # the conversation so far in this session
            # inject_snake_case: the MCP tools declare `auth_token`; FastMCP drops undeclared arguments.
            hooks=[AuthTokenHook(inject_snake_case=True)],
        )
        async for event in stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]}):
            yield event
        _remember(session_id, agent.messages)    # only a finished turn is kept (no half-done tool calls)
    except Exception as exc:  # noqa: BLE001 - never show a stack trace to the caller
        logger.error("Agent error: %s", exc, exc_info=True)
        yield make_event("error", content=GENERIC_CLIENT_ERROR)


app.run()
