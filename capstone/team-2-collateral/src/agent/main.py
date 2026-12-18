"""AgentCore Runtime entrypoint for the capstone agent.

Modelled on cync-los-ai-agents-service/poc/agent/main.py. All wiring comes from los_agents_common:
- create_agent() builds the Strands agent with a BedrockModel whose session assumes
  CROSS_ACCOUNT_ROLE (Los_Poc_Bedrock) and uses MODEL_ID.
- gateway_session() opens and closes an MCP connection per invocation.
- AuthTokenHook injects the caller's token into every tool call; the model never supplies it.
- stream_model_events() streams thinking / chunk / done events back to the caller.

Session memory:
  The UI prepends a plain-text [Conversation history] block to each prompt, containing the last
  few exchanges. The agent is instructed (system prompt) to include the confirmationToken in its
  preview response so the token is visible in the history and can be used to confirm writes.
"""

import os

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from los_agents_common.agentcore.hooks import AuthTokenHook
from gateway_session import gateway_session
from transport_errors import TransportErrorHook, TRANSPORT_ERROR
from write_flow import WritePreviewHook, confirm_write, preview_text, outcome_text, recovery_prompt
from los_agents_common.agentcore.prompt_loader import load_prompt_file
from los_agents_common.agentcore.session import create_agent, parse_runtime_invocation, system_cache_point
from los_agents_common.agentcore.streaming import make_event, stream_model_events
from los_agents_common.util.logger_util import configure_logger

logger = configure_logger(__name__)

GENERIC_CLIENT_ERROR = "The agent could not complete this request. A tool connection failure does not mean your LOS login expired. Check the record before retrying a write."
SYSTEM_PROMPT = load_prompt_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "system_prompt.txt"))


app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ...}
    # The prompt may include a [Conversation history] prefix built by the UI.
    parsed = parse_runtime_invocation(payload, context)
    yield make_event("thinking", content="Working on it...\n")
    try:
        async with gateway_session() as tools:
            if payload.get("confirmedWrite"):
                pending = payload["confirmedWrite"]
                result = await confirm_write(tools, pending, parsed["auth_token"])
                if result.get("requiresConfirmation"):
                    pending = {**pending, "confirmationToken": result["confirmationToken"], "preview": result["preview"]}
                    yield make_event("write_preview", pending=pending)
                    yield make_event("chunk", content=preview_text(pending))
                else:
                    yield make_event("write_result", result=result, attempted={"tool_name": pending["tool_name"], "arguments": pending["arguments"], "preview": pending.get("preview", {})})
                    yield make_event("chunk", content=outcome_text(result))
                yield make_event("done", result="")
                return
            transport = TransportErrorHook()
            write_flow = WritePreviewHook(recovery=payload.get("recoveryWrite"))
            recovery_reported = False
            agent = create_agent(
                system_prompt=[{"text": SYSTEM_PROMPT}, system_cache_point()],
                tools=tools,
                # inject_snake_case: the MCP tools declare `auth_token`; FastMCP drops undeclared arguments.
                hooks=[AuthTokenHook(inject_snake_case=True), transport, write_flow],
            )
            message = recovery_prompt(payload["recoveryWrite"]) if payload.get("recoveryWrite") else parsed["user_message"]
            async for event in stream_model_events(agent, message, {"authToken": parsed["auth_token"]}):
                if transport.failed:
                    yield make_event("error", content=TRANSPORT_ERROR)
                    return
                if write_flow.recovery_checked and not recovery_reported:
                    yield make_event("recovery_checked")
                    recovery_reported = True
                if write_flow.pending:
                    yield make_event("write_preview", pending=write_flow.pending)
                    yield make_event("chunk", content=preview_text(write_flow.pending))
                    yield make_event("done", result="")
                    return
                yield event
    except Exception as exc:  # noqa: BLE001 - never show a stack trace to the caller
        logger.error("Agent error: %s", exc, exc_info=True)
        yield make_event("error", content=GENERIC_CLIENT_ERROR)


if __name__ == "__main__":
    app.run()
