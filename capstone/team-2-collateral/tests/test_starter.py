"""Offline checks for the capstone starter - run before every deploy:

    pytest capstone/starter/tests -q

Add a test for each tool you write (mock httpx like practice/tests/test_ex10.py does).
"""

import asyncio
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

STARTER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STARTER / "mcp"))
sys.path.insert(0, str(STARTER))  # services/

import server  # noqa: E402,F401  (registers every tool)
from mcp_instance import mcp  # noqa: E402
from services import collateral_service  # noqa: E402
from tools import crud_tools, read_tools  # noqa: E402


def tool_names() -> set[str]:
    return {t.name for t in asyncio.run(mcp.list_tools())}


def test_tools_registered():
    assert "token_check" in tool_names()


def test_every_tool_takes_auth_token():
    for t in asyncio.run(mcp.list_tools()):
        assert "auth_token" in t.inputSchema.get("properties", {}), f"{t.name} cannot receive the user token"


def test_every_tool_has_a_description():
    for t in asyncio.run(mcp.list_tools()):
        assert t.description and len(t.description) > 30, f"{t.name} needs a real description"


def test_read_without_token_is_a_clear_error():
    assert "sign in" in read_tools._get("/x", "X-1", "")["error"]


def test_read_maps_401():
    with patch.object(read_tools.httpx, "get", return_value=Mock(status_code=401)):
        assert "sign in again" in read_tools._get("/x", "X-1", "Bearer abc")["error"]


def test_gate_blocks_first_call_and_allows_matching_token():
    args = {"name": "Acme"}
    first = crud_tools.confirmation_gate("create_thing", args, "", preview=args, action_text="create Acme")
    assert first["requiresConfirmation"] is True
    assert crud_tools.confirmation_gate("create_thing", args, first["confirmationToken"], args, "x") is None


def test_gate_rejects_token_for_changed_args():
    token = crud_tools.confirmation_token("create_thing", {"name": "Acme"})
    again = crud_tools.confirmation_gate("create_thing", {"name": "Acme Ltd"}, token, {}, "x")
    assert again["requiresConfirmation"] is True


def test_system_prompt_filled_in():
    prompt = (STARTER / "agent" / "prompts" / "system_prompt.txt").read_text()
    if "<DOMAIN>" in prompt:
        pytest.skip("replace <DOMAIN> in agent/prompts/system_prompt.txt before deploying")


# --- update_collateral / delete_collateral -------------------------------------------------------

RECORD = {"collateralId": "XYZ0027727COL", "collateralName": "Main Office", "collateralValue": 100,
          "subTypeId": 5, "mainTypeCode": "RE", "owner": [], "address": {}, "valuationDate": "2025-01-01"}


def _response(status=200, payload=None, text=""):
    return Mock(status_code=status, json=Mock(return_value=payload if payload is not None else {}),
                text=text, content=b"x" if payload is not None else b"")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("LOS_API_BASE_URL", "https://los.example")


def test_update_first_call_is_preview_and_does_not_write():
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)), \
         patch("services.collateral_service.httpx.request") as write:
        result = crud_tools.update_collateral("XYZ0027727COL", collateral_value=250, auth_token="tok")
    assert result["requiresConfirmation"] is True
    assert result["preview"]["changes"]["collateral_value"] == {"from": 100, "to": 250}
    write.assert_not_called()


def test_update_with_token_puts_merged_record():
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)):
        token = crud_tools.update_collateral("XYZ0027727COL", collateral_value=250,
                                             auth_token="tok")["confirmationToken"]
        with patch("services.collateral_service.httpx.request", return_value=_response(200, {"ok": True})) as write:
            crud_tools.update_collateral("XYZ0027727COL", collateral_value=250, confirmationToken=token,
                                         auth_token="tok")
    body = write.call_args.kwargs["json"]
    assert write.call_args.args[0] == "PUT"
    assert body["collateralValue"] == 250 and body["collateralName"] == "Main Office"


def test_update_changed_arguments_need_a_new_confirmation():
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)):
        token = crud_tools.update_collateral("XYZ0027727COL", collateral_value=250,
                                             auth_token="tok")["confirmationToken"]
        with patch("services.collateral_service.httpx.request") as write:
            result = crud_tools.update_collateral("XYZ0027727COL", collateral_value=999,
                                                  confirmationToken=token, auth_token="tok")
    assert result["requiresConfirmation"] is True
    write.assert_not_called()


def test_update_unknown_id_is_a_clear_error():
    with patch("tools.read_tools.httpx.get", return_value=_response(404)):
        result = crud_tools.update_collateral("NOPE", description="x", auth_token="tok")
    assert result == {"error": "Not found: NOPE"}


def test_update_without_changes_asks_what_to_change():
    assert "error" in crud_tools.update_collateral("XYZ0027727COL", auth_token="tok")


def test_delete_first_call_is_preview_and_does_not_delete():
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)), \
         patch("services.collateral_service.httpx.request") as write:
        result = crud_tools.delete_collateral("XYZ0027727COL", auth_token="tok")
    assert result["requiresConfirmation"] is True
    write.assert_not_called()


def test_delete_with_token_deletes():
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)):
        token = crud_tools.delete_collateral("XYZ0027727COL", auth_token="tok")["confirmationToken"]
        with patch("services.collateral_service.httpx.request", return_value=_response(204)) as write:
            result = crud_tools.delete_collateral("XYZ0027727COL", confirmationToken=token, auth_token="tok")
    assert write.call_args.args[0] == "DELETE"
    assert result["deleted"] is True and result["collateralId"] == "XYZ0027727COL"
    assert "deleted successfully" in result["message"]


def test_delete_refused_while_pledged_is_not_reported_as_success():
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)):
        token = crud_tools.delete_collateral("XYZ0027727COL", auth_token="tok")["confirmationToken"]
        with patch("services.collateral_service.httpx.request", return_value=_response(400, text="pledged to a loan")):
            result = crud_tools.delete_collateral("XYZ0027727COL", confirmationToken=token, auth_token="tok")
    assert result["deleted"] is False and "pledged" in result["error"]


def test_delete_timeout_says_may_or_may_not_have_saved():
    import httpx
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)):
        token = crud_tools.delete_collateral("XYZ0027727COL", auth_token="tok")["confirmationToken"]
        with patch("services.collateral_service.httpx.request", side_effect=httpx.TimeoutException("t")):
            result = crud_tools.delete_collateral("XYZ0027727COL", confirmationToken=token, auth_token="tok")
    assert "may or may not" in result["error"]


# --- services ------------------------------------------------------------------------------

def test_merge_update_keeps_unchanged_fields():
    body = collateral_service.merge_update(RECORD, {"collateral_value": 250})
    assert body["collateralValue"] == 250
    assert body["collateralName"] == "Main Office"
    assert body["subTypeId"] == 5 and body["owner"] == [] and body["valuationDate"] == "2025-01-01"


def test_changed_fields_drops_empty_and_unknown():
    assert collateral_service.changed_fields(collateral_name="", collateral_value=0, description=None,
                                             bogus="x") == {"collateral_value": 0}


def test_get_record_treats_empty_body_as_not_found():
    with patch("tools.read_tools.httpx.get", return_value=_response(200, {})):
        assert collateral_service.get_record("NOPE", "tok") == {"error": "Not found: NOPE"}


# --- error paths and outcomes ---------------------------------------------------------------------

def _confirmed_update(write_response=None, write_error=None):
    """Run update_collateral through preview and confirmation; return the second call's result."""
    with patch("tools.read_tools.httpx.get", return_value=_response(200, RECORD)):
        token = crud_tools.update_collateral("XYZ0027727COL", collateral_value=250,
                                             auth_token="tok")["confirmationToken"]
        with patch("services.collateral_service.httpx.request", return_value=write_response,
                   side_effect=write_error):
            return crud_tools.update_collateral("XYZ0027727COL", collateral_value=250, confirmationToken=token,
                                                auth_token="tok")


def test_update_success_is_reported_with_the_changed_fields():
    result = _confirmed_update(_response(200, {"ok": True}))
    assert result["updated"] is True and result["changedFields"] == ["collateral_value"]
    assert "updated successfully" in result["message"]


def test_update_refused_is_not_reported_as_success():
    result = _confirmed_update(_response(400, {"message": "Subtype not allowed"}))
    assert result["updated"] is False
    assert "Subtype not allowed" in result["error"] and "message" not in result


def test_update_401_is_not_reported_as_success():
    result = _confirmed_update(_response(401))
    assert result["updated"] is False and "sign in again" in result["error"]


def test_update_timeout_says_may_or_may_not_have_saved():
    import httpx
    result = _confirmed_update(write_error=httpx.ReadTimeout("t"))
    assert result["updated"] is False and "may or may not" in result["error"]


def test_write_connect_error_says_nothing_was_saved():
    import httpx
    result = _confirmed_update(write_error=httpx.ConnectError("refused"))
    assert result["updated"] is False and "nothing was saved" in result["error"]


def test_refusal_does_not_relay_raw_payloads():
    response = _response(400, {"stack": "at com.cync.Internal..."}, text='{"stack": "at com.cync.Internal..."}')
    result = _confirmed_update(response)
    assert "com.cync" not in result["error"] and "no reason given" in result["error"]


def test_read_connect_error_is_a_clear_error():
    import httpx
    with patch("tools.read_tools.httpx.get", side_effect=httpx.ConnectError("dns")):
        assert read_tools._get("/x", "X-1", "tok") == {"error": "Could not reach LOS - try again shortly."}


def test_read_non_json_body_is_a_clear_error():
    bad = _response(200, {})
    bad.content = b"<html>"
    bad.json = Mock(side_effect=ValueError("no json"))
    with patch("tools.read_tools.httpx.get", return_value=bad):
        assert "could not be read" in read_tools._get("/x", "X-1", "tok")["error"]


def test_missing_base_url_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("LOS_API_BASE_URL", raising=False)
    assert "not configured" in read_tools._get("/x", "X-1", "tok")["error"]
    assert "not configured" in collateral_service.delete_record("X-1", "tok")["error"]


def test_tool_steps_are_logged(caplog):
    import logging
    with caplog.at_level(logging.INFO):
        _confirmed_update(_response(200, {"ok": True}))
    messages = " | ".join(r.getMessage() for r in caplog.records)
    assert "preview returned" in messages and "confirmed, writing" in messages and ": updated" in messages
    assert "tok" not in messages.replace("token_sent", "")
