"""Confirmation uses captured tool inputs; 5xx never means safe to replay."""
import asyncio
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
from write_flow import WritePreviewHook, confirm_write, outcome_text
from mcp_instance import mcp
from tools import crud_tools


def call(**arguments):
    return json.loads(asyncio.run(mcp.call_tool("create_collateral", arguments))[0].text)


def test_capture_exact_arguments_without_auth_and_block_self_confirmation():
    hook = WritePreviewHook()
    event = SimpleNamespace(tool_use={"name": "create_collateral", "input": {"collateral_name": "Review", "owner_percent": 100, "auth_token": "private", "confirmationToken": "model-token"}})
    hook.before(event)
    assert "confirmationToken" not in event.tool_use["input"]
    event.result = {"content": [{"text": json.dumps({"requiresConfirmation": True, "confirmationToken": "0000000011111111", "preview": {"collateralName": "Review"}})}]}
    hook.after(event)
    assert hook.pending["arguments"] == {"collateral_name": "Review", "owner_percent": 100}
    assert "private" not in json.dumps(hook.pending)
    hook.before(event)
    assert event.cancel_tool


def test_confirm_passes_exact_arguments_and_server_auth_once():
    client = SimpleNamespace(call_tool_async=AsyncMock(return_value={"content": [{"text": '{"success":true,"collateralId":"NEWCOL"}'}]}))
    tool = SimpleNamespace(tool_name="create_collateral", mcp_client=client, mcp_tool=SimpleNamespace(name="target___create_collateral"), timeout=None)
    pending = {"tool_name": "create_collateral", "arguments": {"collateral_name": "Review", "owner_percent": 100, "auth_token": "untrusted"}, "confirmationToken": "0000000011111111"}
    result = asyncio.run(confirm_write([tool], pending, "server-token"))
    assert result["success"]
    client.call_tool_async.assert_awaited_once()
    sent = client.call_tool_async.call_args.kwargs["arguments"]
    assert sent == {"collateral_name": "Review", "owner_percent": 100, "auth_token": "server-token", "confirmationToken": "0000000011111111"}


def test_create_default_percent_is_canonical():
    args = {"collateral_name": "Test", "sub_type_id": 52, "owner_entity_id": "OWNER"}
    implicit = call(**args)
    explicit = call(**args, owner_percent=100.0)
    # Numeric int/float canonicalization is tested through FastMCP coercion.
    assert implicit["preview"]["ownerPercent"] == explicit["preview"]["ownerPercent"] == 100
    assert implicit["confirmationToken"] == explicit["confirmationToken"]


def test_create_payload_matches_reference_contract():
    args = {"collateral_name": "Test", "sub_type_id": 52, "owner_entity_id": "OWNER", "collateral_value": 100.0}
    preview = call(**args)
    with patch.object(crud_tools, "_get", return_value={"subTypeId": 52, "mainTypeCode": "equipment"}), \
         patch.object(crud_tools, "_post", return_value={"collateralId": "NEWCOL"}) as post:
        result = call(**args, confirmationToken=preview["confirmationToken"], auth_token="test")
        assert result["success"]
        body = post.call_args.args[1]
        assert body["mainTypeCode"] == "equipment"
        assert isinstance(body["address"], dict)
        assert all(key in body for key in ("valuationSource", "valuationDate", "description", "collateralCode"))
        assert body["owner"][0]["ownerPercent"] == 100


def test_server_500_is_unknown_not_safe_to_retry():
    with patch("httpx.post", return_value=httpx.Response(500, json={"message": "server failure"})) as post:
        result = crud_tools._post("/collateral/records", {}, "test")
    post.assert_called_once()
    assert post.call_args.kwargs["timeout"] == 30
    assert result["outcome_unknown"] and not result["retry_allowed"]
    text = outcome_text(result)
    assert "unknown" in text and "Do not confirm again" in text
    assert "nothing was written" not in text


def test_success_without_id_is_not_claimed_saved():
    args = {"collateral_name": "Test", "sub_type_id": 52, "owner_entity_id": "OWNER"}
    preview = call(**args)
    with patch.object(crud_tools, "_get", return_value={"mainTypeCode": "equipment"}), patch.object(crud_tools, "_post", return_value={}):
        result = call(**args, confirmationToken=preview["confirmationToken"], auth_token="test")
    assert result["outcome_unknown"] and not result.get("success")


def test_recovery_turn_blocks_writes_and_requires_actual_read():
    attempted = {"tool_name": "create_collateral", "arguments": {"collateral_name": "Sai test"}}
    hook = WritePreviewHook(recovery=attempted)
    write = SimpleNamespace(tool_use={"name": "create_collateral", "input": {}}, cancel_tool=False)
    hook.before(write)
    assert write.cancel_tool
    hook.after(SimpleNamespace(tool_use={"name": "list_collaterals", "input": {"collateral_name": "Other"}}, result={"content": [{"text": '{"count":0}'}]}))
    assert not hook.recovery_checked
    hook.after(SimpleNamespace(tool_use={"name": "list_collaterals", "input": {"collateral_name": "Sai test"}}, result={"content": [{"text": '{"count":0}'}]}))
    assert hook.recovery_checked


def test_ui_persists_structured_preview_and_confirms_exact_payload():
    import ast
    from time import perf_counter
    source = Path(__file__).resolve().parents[1] / "ui.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "collect_agent_response")
    pending = {"tool_name": "create_collateral", "arguments": {"collateral_name": "Sai test", "sub_type_id": 52}, "confirmationToken": "0000000011111111", "preview": {}}
    client = Mock()
    def events(items):
        return {"response": SimpleNamespace(iter_lines=lambda: iter([json.dumps(item).encode() for item in items]))}
    client.invoke_agent_runtime.return_value = events([{"type": "chunk", "content": "<function_calls>partial"}, {"type": "write_preview", "pending": pending}, {"type": "chunk", "content": "Review"}, {"type": "done"}])
    state = {}
    namespace = {"st": SimpleNamespace(session_state=state), "get_agent_arn": lambda: "arn", "TENANT_TOKEN": "auth", "STACK_NAME": "test", "_build_history_context": lambda _: "", "_boto_session": lambda: SimpleNamespace(client=lambda *a, **kw: client), "Config": lambda **kw: kw, "perf_counter": perf_counter, "json": json, "_clean": lambda s: s}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), "exec"), namespace)
    collect = namespace["collect_agent_response"]
    assert collect("Create", "session") == ("Review", None)
    assert state["pending_write"] == pending
    client.invoke_agent_runtime.return_value = events([{"type": "write_result", "result": {"error": "server error", "outcome_unknown": True}, "attempted": {"tool_name": "create_collateral", "arguments": pending["arguments"]}}, {"type": "chunk", "content": "Unknown"}, {"type": "done"}])
    collect("Yes", "session", confirmed_write=pending)
    sent = json.loads(client.invoke_agent_runtime.call_args.kwargs["payload"])
    assert sent["confirmedWrite"] == pending
    assert "pending_write" not in state
    assert state["uncertain_write"]["arguments"] == pending["arguments"]
    collect("Yes", "session")
    recovery = json.loads(client.invoke_agent_runtime.call_args.kwargs["payload"])
    assert "confirmedWrite" not in recovery
    assert recovery["recoveryWrite"]["arguments"] == pending["arguments"]
