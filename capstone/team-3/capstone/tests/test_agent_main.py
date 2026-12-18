"""Offline checks of the agent entrypoint (gateway, model and AWS are faked)."""

import asyncio
import json
import runpy
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

pytest.importorskip("bedrock_agentcore")
pytest.importorskip("los_agents_common")

MAIN = Path(__file__).resolve().parents[1] / "agent" / "main.py"


@contextmanager
def _entrypoint(load):
    """main.py's entrypoint with the gateway and the web server faked."""
    # mcp_tools needs mcp-proxy-for-aws, which only the deployed package installs - so fake the whole module.
    with patch.dict("sys.modules", {"los_agents_common.agentcore.mcp_tools": Mock(initialize_tools=load)}), \
            patch("bedrock_agentcore.runtime.BedrockAgentCoreApp.run"):
        yield runpy.run_path(str(MAIN))["agent_invocation"]


def _call(entrypoint, **payload):
    async def run():
        return [event async for event in entrypoint({"authToken": "SECRET", **payload}, None)]
    return asyncio.run(run())


def test_each_request_loads_tools_again_and_passes_the_token():
    loads, agents, states = [], [], []

    def fake_load():
        asyncio.run(asyncio.sleep(0))  # like the real one: fails if called directly inside the async entrypoint
        loads.append(1)
        return [f"tool-{len(loads)}"]

    async def fake_stream(agent, message, state):
        states.append(state)
        yield {"type": "done"}

    with patch("los_agents_common.agentcore.session.create_agent", lambda **kw: agents.append(kw["tools"])), \
            patch("los_agents_common.agentcore.session.agentcore_memory_session", lambda **kw: nullcontext()), \
            patch("los_agents_common.agentcore.streaming.stream_model_events", fake_stream), \
            _entrypoint(fake_load) as entrypoint:
        assert loads == []  # nothing is loaded at startup
        for _ in range(2):
            assert _call(entrypoint, prompt="hi")[-1] == {"type": "done"}

    assert agents == [["tool-1"], ["tool-2"]]
    assert states == [{"authToken": "SECRET"}] * 2


class FakeMemory:
    """The two AgentCore Memory calls the session manager uses, kept in a list."""

    meta = SimpleNamespace(region_name="us-east-1")

    def __init__(self):
        self.events = []

    def create_event(self, **event):
        self.events.append({"eventId": str(len(self.events)), **event})
        return {"event": self.events[-1]}

    def list_events(self, sessionId, actorId, filter=None, **_):
        wanted = {f["left"]["metadataKey"]: f["right"]["metadataValue"]["stringValue"]
                  for f in (filter or {}).get("eventMetadata", [])}
        return {"events": [
            e for e in reversed(self.events) if (e["sessionId"], e["actorId"]) == (sessionId, actorId)
            and all((e.get("metadata") or {}).get(k, {}).get("stringValue") == v for k, v in wanted.items())]}


def test_session_is_remembered_not_shared_and_never_stores_the_token(monkeypatch):
    """The real agent, hook and memory code run here; only the model and the AWS calls are faked."""
    from strands import tool
    from strands.models import Model

    memory, seen, tokens = FakeMemory(), [], []

    @tool
    def lookup(name: str, auth_token: str = "") -> str:
        """Look up a borrower."""
        tokens.append(auth_token)
        return f"found {name}"

    class FakeModel(Model):
        config = {}
        stateful = False

        def update_config(self, **_): ...
        def get_config(self): return {}
        async def structured_output(self, *_, **__): yield {}

        async def stream(self, messages, *_, **__):
            """Calls the tool for every new user message, then answers."""
            seen.append(json.dumps(messages))
            yield {"messageStart": {"role": "assistant"}}
            if "toolResult" in messages[-1]["content"][0]:
                yield {"contentBlockStart": {"start": {}}}
                yield {"contentBlockDelta": {"delta": {"text": "ok"}}}
            else:
                yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": f"t{len(seen)}", "name": "lookup"}}}}
                yield {"contentBlockDelta": {"delta": {"toolUse": {"input": '{"name": "Vasuki"}'}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn" if "toolResult" in messages[-1]["content"][0] else "tool_use"}}

    monkeypatch.setenv("AGENTCORE_MEMORY_ID", "mem-1")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    with patch("boto3.Session.client", lambda *_, **__: memory), \
            patch("los_agents_common.agentcore.session.create_bedrock_model", lambda **_: FakeModel()), \
            _entrypoint(lambda: [lookup]) as entrypoint:
        for prompt, session in (("loan Team3-003", "A"), ("first borrower", "A"), ("hi", "B")):
            assert _call(entrypoint, prompt=prompt, sessionId=session)[-1]["type"] == "done"

    assert tokens == ["SECRET"] * 3  # the tools did get the token
    second_turn, other_session = seen[2], seen[4]
    assert "loan Team3-003" in second_turn and "found Vasuki" in second_turn and "first borrower" in second_turn
    assert "Team3-003" not in other_session
    assert "Team3-003" in str(memory.events) and "SECRET" not in str(memory.events)
