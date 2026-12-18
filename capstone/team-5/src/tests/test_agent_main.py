"""Offline tests for agent/main.py's tool reload (no AgentCore, gateway or model).

Why it exists: the gateway ends the MCP session that initialize_tools() opened after SessionTimeoutInSeconds (900 s),
and later tool calls fail with "McpError: Session terminated". main.py reloads tools before that.
"""

import asyncio
import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

MAIN = Path(__file__).resolve().parents[1] / "agent" / "main.py"


class FakeClient:
    def __init__(self):
        self.stopped = False

    def stop(self, *args):
        self.stopped = True


@pytest.fixture
def main(monkeypatch):
    loads = []

    def fake_initialize_tools():
        client = FakeClient()
        loads.append(client)
        # The real one ends with asyncio.run(), which fails inside a running event loop.
        return asyncio.run(asyncio.sleep(0, result=[types.SimpleNamespace(tool_name="get_commitment", mcp_client=client)]))

    app = MagicMock()
    app.entrypoint = lambda fn: fn
    stubs = {
        "bedrock_agentcore": types.ModuleType("bedrock_agentcore"),
        "bedrock_agentcore.runtime": types.SimpleNamespace(BedrockAgentCoreApp=lambda: app),
        "los_agents_common.agentcore.hooks": types.SimpleNamespace(AuthTokenHook=MagicMock()),
        "los_agents_common.agentcore.mcp_tools": types.SimpleNamespace(initialize_tools=fake_initialize_tools),
        "los_agents_common.agentcore.prompt_loader": types.SimpleNamespace(load_prompt_file=lambda p: "prompt"),
        "los_agents_common.agentcore.session": types.SimpleNamespace(
            create_agent=MagicMock(return_value="agent"), parse_runtime_invocation=MagicMock(),
            system_cache_point=MagicMock()),
        "los_agents_common.agentcore.streaming": types.SimpleNamespace(
            make_event=lambda kind, **kw: {"type": kind, **kw}, stream_model_events=MagicMock()),
        "los_agents_common.util.logger_util": types.SimpleNamespace(configure_logger=lambda n: MagicMock()),
    }
    for name, module in stubs.items():
        monkeypatch.setitem(sys.modules, name, module)
    spec = importlib.util.spec_from_file_location("capstone_agent_main", MAIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.loads = loads
    return module


def test_no_mcp_session_is_opened_at_import(main):
    # A pre-warmed container imports main.py long before the request; a session opened then is dead by the request.
    assert main.loads == [] and main.tools == []


def test_first_request_opens_the_session_and_reuses_it_while_fresh(main):
    first = asyncio.run(main.current_tools())                         # runs inside a loop: needs asyncio.to_thread
    assert len(main.loads) == 1 and first[0].mcp_client is main.loads[0]
    assert asyncio.run(main.current_tools()) is first
    assert len(main.loads) == 1 and not main.loads[0].stopped


def test_old_tools_are_reloaded_and_the_old_client_stopped(main):
    asyncio.run(main.current_tools())
    main.tools_loaded_at -= main.TOOLS_MAX_AGE_SECONDS + 1            # pretend the set is 10+ minutes old
    tools = asyncio.run(main.current_tools())
    assert len(main.loads) == 2
    assert tools[0].mcp_client is main.loads[1]
    assert main.loads[0].stopped is True and main.loads[1].stopped is False


def test_max_age_is_below_the_gateway_session_timeout(main):
    template = (MAIN.parents[1] / "template.yml").read_text()
    assert "SessionTimeoutInSeconds: 900" in template
    assert main.TOOLS_MAX_AGE_SECONDS < 900


def test_calling_initialize_tools_inside_the_entrypoint_would_fail(main):
    async def inside_entrypoint():
        main.initialize_tools()

    with pytest.raises(RuntimeError, match="running event loop"):
        asyncio.run(inside_entrypoint())


class FakeAgent:
    """Stands in for the Strands agent: records the history it was given and appends one turn to it."""

    built = []

    def __init__(self, messages=None, **kwargs):
        self.messages = list(messages or [])
        FakeAgent.built.append(list(self.messages))


def run_turn(main, text, session_id):
    async def fake_stream(agent, user_message, state):
        agent.messages += [{"role": "user", "content": [{"text": user_message}]},
                           {"role": "assistant", "content": [{"text": f"reply to {user_message}"}]}]
        yield {"type": "done"}

    main.create_agent = lambda **kw: FakeAgent(**kw)
    main.stream_model_events = fake_stream
    main.parse_runtime_invocation = lambda payload, context: {
        "user_message": payload["prompt"], "auth_token": "t", "session_id": payload.get("sessionId", "")}

    async def go():
        return [e async for e in main.agent_invocation({"prompt": text, "sessionId": session_id}, None)]

    return asyncio.run(go())


def test_follow_up_turn_gets_the_sessions_history(main):
    FakeAgent.built.clear()
    run_turn(main, "Rename X to Demo", "s" * 40)
    run_turn(main, "Yes, go ahead", "s" * 40)
    assert FakeAgent.built[0] == []                                      # new session: no history
    assert [m["content"][0]["text"] for m in FakeAgent.built[1]] == ["Rename X to Demo", "reply to Rename X to Demo"]


def test_sessions_do_not_share_history_and_are_capped(main):
    FakeAgent.built.clear()
    run_turn(main, "first", "a" * 40)
    run_turn(main, "other user", "b" * 40)
    assert FakeAgent.built[1] == []                                      # another session starts empty
    for i in range(main.MAX_SESSIONS + 5):
        main._remember(f"session-{i:040d}", [{"role": "assistant", "content": []}])
    assert len(main._histories) == main.MAX_SESSIONS


def test_a_trailing_user_turn_is_not_kept(main):
    main._remember("x" * 40, [{"role": "user", "content": []}, {"role": "assistant", "content": []},
                              {"role": "user", "content": []}])
    assert [m["role"] for m in main._histories["x" * 40]] == ["user", "assistant"]
