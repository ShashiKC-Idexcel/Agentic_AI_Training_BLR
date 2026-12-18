"""Offline tests for ui/agent_core.py (token, event and error helpers) - no model, MCP server or AWS."""

import base64
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))
import agent_core as ui  # noqa: E402


def fake_jwt(minutes: float) -> str:
    claims = base64.urlsafe_b64encode(json.dumps({"exp": time.time() + minutes * 60}).encode()).decode().rstrip("=")
    return f"header.{claims}.signature"


def test_token_minutes_left_handles_expired_and_garbage():
    assert ui.token_minutes_left(fake_jwt(-5)) < 0
    assert ui.token_minutes_left("not-a-jwt") is None


def test_tool_events_hide_auth_token_and_summarise_results():
    names = {}
    call = {"role": "assistant", "content": [{"toolUse": {"toolUseId": "t1", "name": "update_commitment",
             "input": {"commitment_number": "XYZ1", "commitment_name": "Demo", "auth_token": "secret-jwt"}}}]}
    result = {"role": "user", "content": [{"toolResult": {"toolUseId": "t1", "content": [
              {"text": json.dumps({"requiresConfirmation": True, "preview": {}})}]}}]}
    events = ui.events_from_message(call, names) + ui.events_from_message(result, names)
    assert "secret-jwt" not in json.dumps(events)
    assert events[0] == {"type": "tool", "name": "update_commitment",
                         "input": {"commitment_number": "XYZ1", "commitment_name": "Demo"}}
    assert events[1] == {"type": "tool_result", "name": "update_commitment", "status": "preview"}


def test_tool_result_status_kinds():
    assert ui.tool_result_status(json.dumps({"error": "Not found: X"})) == {"status": "error", "detail": "Not found: X"}
    assert ui.tool_result_status(json.dumps({"status": "updated"})) == {"status": "updated"}
    assert ui.tool_result_status("plain text") == {"status": "ok"}


def test_parse_runtime_line():
    assert ui.parse_runtime_line(b'data: {"type": "chunk", "content": "Hi"}') == {"type": "chunk", "content": "Hi"}
    assert ui.parse_runtime_line(b'data: {"type": "done"}') == {"type": "done", "content": ""}
    assert ui.parse_runtime_line(b"") is None
    assert ui.parse_runtime_line(b'data: {"type": "metrics"}') is None


def test_start_errors_name_the_fix():
    class TokenRetrievalError(Exception):
        pass

    assert "aws sso login --profile poc-agents" in ui.start_error(TokenRetrievalError("x"))
    assert "trainer" in ui.start_error(RuntimeError("AccessDenied when calling AssumeRole"))
    assert "MCP server running" in ui.start_error(ConnectionError("refused"))


def test_deployed_calls_wait_longer_and_never_retry():
    assert ui.RUNTIME_CONFIG.read_timeout == 300
    assert ui.RUNTIME_CONFIG.retries == {"max_attempts": 1}     # a retry could send a write turn twice


def test_a_stalled_deployed_stream_becomes_a_clear_message(monkeypatch):
    from botocore.exceptions import ReadTimeoutError

    class Body:
        def iter_lines(self):
            yield b'data: {"type": "chunk", "content": "Hi"}'
            raise ReadTimeoutError(endpoint_url="None", error="slow")

    class Client:
        def invoke_agent_runtime(self, **kwargs):
            return {"response": Body()}

    monkeypatch.setattr(ui, "runtime_arn", lambda: "arn:fake")
    monkeypatch.setattr(ui.boto3, "client", lambda *a, **k: Client())
    events = list(ui.deployed_events("hi", "s" * 40))
    assert [e["type"] for e in events] == ["thinking", "chunk", "error"]
    assert "may or may not have been saved" in events[-1]["content"]
