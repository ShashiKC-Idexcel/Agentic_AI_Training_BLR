"""AgentCore Runtime entrypoint for the capstone agent.

Modelled on cync-los-ai-agents-service/poc/agent/main.py. All wiring comes from los_agents_common:
- create_agent() builds the Strands agent with a BedrockModel whose session assumes
  CROSS_ACCOUNT_ROLE (Los_Poc_Bedrock) and uses MODEL_ID.
- initialize_tools() loads every tool from AGENTCORE_GATEWAY_URL (your MCP server) at cold start.
- AuthTokenHook injects the caller's token into every tool call; the model never supplies it.
- stream_model_events() streams thinking / chunk / done events back to the caller.

Session memory:
  The UI prepends a plain-text [Conversation history] block to each prompt, containing the last
  few exchanges. The agent is instructed (system prompt) to include the confirmationToken in its
  preview response so the token is visible in the history and can be used to confirm writes.
"""

import os
import time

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


def _load_tools_with_retry(max_attempts: int = 3, delay: float = 5.0):
    """Load MCP tools with retry — gateway may not be fully ready immediately after CloudFormation creates it."""
    for attempt in range(1, max_attempts + 1):
        try:
            loaded = initialize_tools()
            logger.info("Loaded %d tools from the gateway (attempt %d)", len(loaded), attempt)
            return loaded
        except Exception as exc:  # noqa: BLE001
            logger.warning("initialize_tools attempt %d/%d failed: %s", attempt, max_attempts, exc)
            if attempt < max_attempts:
                logger.info("Retrying in %.0fs...", delay)
                time.sleep(delay)
    logger.error("initialize_tools failed after %d attempts — starting with no tools", max_attempts)
    return []


tools = _load_tools_with_retry()

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ...}
    # The prompt may include a [Conversation history] prefix built by the UI.
    parsed = parse_runtime_invocation(payload, context)
    yield make_event("thinking", content="Working on it...\n")
    try:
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


app.run()
