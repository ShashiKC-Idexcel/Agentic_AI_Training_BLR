"""Offline tests for Team 2 Collateral capstone — run before every deploy.

    cd teams/team-2/capstone
    pytest tests -q

Tests:
  - Tools registered correctly
  - Every tool takes auth_token
  - Every tool has a real description
  - Confirmation gate blocks first call, allows matching token
  - Gate rejects token for changed args
  - read tool maps 401 to clear error
  - read tool handles missing token
  - Pre-flight validation: name length, ltv+discount, collateral_code length
  - system_prompt has no unfilled placeholders
"""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

CAPSTONE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CAPSTONE / "mcp"))
sys.path.insert(0, str(CAPSTONE))  # services/

import server  # noqa: F401 — registers all tools
from mcp_instance import mcp
from services import collateral_search_service
from tools import crud_tools, read_tools, search_tools


def tool_names() -> set[str]:
    return {t.name for t in asyncio.run(mcp.list_tools())}


def get_tool(name):
    return next(t for t in asyncio.run(mcp.list_tools()) if t.name == name)


# =============================================================================
# Basic structure tests
# =============================================================================

def test_all_tools_registered():
    names = tool_names()
    expected = {
        "list_collateral_types",
        "get_collateral_subtypes",
        "get_lien_position_catalog",
        "get_collateral_catalogs",
        "list_collaterals",
        "create_collateral_type",
        "create_collateral_subtype",
        "create_collateral",
    }
    assert expected.issubset(names), f"Missing tools: {expected - names}"


def test_every_tool_takes_auth_token():
    for t in asyncio.run(mcp.list_tools()):
        props = t.inputSchema.get("properties", {})
        assert "auth_token" in props, f"'{t.name}' cannot receive the user token — add auth_token: str = ''"


def test_every_tool_has_real_description():
    for t in asyncio.run(mcp.list_tools()):
        assert t.description and len(t.description) > 40, \
            f"'{t.name}' needs a real description (got: {t.description!r})"


def test_system_prompt_has_no_placeholders():
    prompt = (CAPSTONE / "agent" / "prompts" / "system_prompt.txt").read_text()
    assert "<DOMAIN>" not in prompt, "Replace <DOMAIN> in system_prompt.txt before deploying"
    assert "<" not in prompt.replace("<role>", "").replace("</role>", "").replace("<id_formats>", "") \
        .replace("</id_formats>", "").replace("<working_method>", "").replace("</working_method>", "") \
        .replace("<writes>", "").replace("</writes>", "").replace("<limits>", "").replace("</limits>", "") \
        .replace("<responses>", "").replace("</responses>", ""), \
        "Unfilled placeholder in system_prompt.txt"


# =============================================================================
# Read tool tests
# =============================================================================

def test_read_without_token_returns_clear_error():
    result = read_tools._get("/collateral/mainType", "", "types")
    assert "error" in result
    assert "sign in" in result["error"]


def test_read_maps_401_to_friendly_message():
    with patch.object(read_tools.httpx, "get", return_value=Mock(status_code=401)):
        result = read_tools._get("/collateral/mainType", "Bearer abc", "types")
        assert "error" in result
        assert "sign in again" in result["error"]


def test_read_maps_404():
    with patch.object(read_tools.httpx, "get", return_value=Mock(status_code=404)):
        result = read_tools._get("/collateral/mainType/999", "Bearer abc", "type 999")
        assert "error" in result
        assert "Not found" in result["error"]


def test_list_collateral_types_formats_response():
    mock_resp = Mock(status_code=200)
    mock_resp.json.return_value = [
        {"mainTypeId": 1, "mainTypeName": "Real Estate", "typeCode": "real_estate", "isBase": True},
        {"mainTypeId": 2, "mainTypeName": "Custom Type", "typeCode": "custom_type", "isBase": False},
    ]
    with patch.object(read_tools.httpx, "get", return_value=mock_resp):
        result = asyncio.run(mcp.call_tool("list_collateral_types", {"auth_token": "tok"}))
        data = json.loads(result[0].text)
        assert data["count"] == 2
        assert data["system_types_count"] == 1
        assert data["custom_types_count"] == 1
        # System types listed first
        assert data["types"][0]["isBase"] is True


def test_get_collateral_catalogs_all():
    result = asyncio.run(mcp.call_tool("get_collateral_catalogs", {"catalog_type": "all", "auth_token": "tok"}))
    data = json.loads(result[0].text)
    assert "catalogs" in data
    assert "valuation_source" in data["catalogs"]
    assert "lien_type" in data["catalogs"]
    assert "ownership_type" in data["catalogs"]
    assert "lien_position" in data["catalogs"]
    assert len(data["catalogs"]["lien_position"]["values"]) == 4


def test_get_collateral_catalogs_specific_type():
    result = asyncio.run(mcp.call_tool("get_collateral_catalogs", {"catalog_type": "valuation_source", "auth_token": "tok"}))
    data = json.loads(result[0].text)
    assert "valuation_source" in data
    values = data["valuation_source"]["values"]
    assert any(v["value"] == "Appraisal" for v in values)
    assert any(v["value"] == "Internal Evaluation" for v in values)


def test_get_collateral_catalogs_invalid_type():
    result = asyncio.run(mcp.call_tool("get_collateral_catalogs", {"catalog_type": "invalid_type", "auth_token": "tok"}))
    data = json.loads(result[0].text)
    assert "error" in data
    assert "supported" in data


def test_lien_position_catalog_has_quick_reference():
    mock_resp = Mock(status_code=200)
    mock_resp.json.return_value = [
        {"catalogId": 1000008, "catalogValue": "1st"},
        {"catalogId": 1000009, "catalogValue": "2nd"},
        {"catalogId": 1000010, "catalogValue": "3rd"},
        {"catalogId": 1000011, "catalogValue": "4th"},
    ]
    with patch.object(read_tools.httpx, "get", return_value=mock_resp):
        result = asyncio.run(mcp.call_tool("get_lien_position_catalog", {"auth_token": "tok"}))
        data = json.loads(result[0].text)
        assert len(data["lien_positions"]) == 4
        # Quick reference map must be present
        assert "quick_reference" in data
        assert data["quick_reference"]["1st"] == 1000008
        assert data["quick_reference"]["4th"] == 1000011


def test_get_collateral_subtypes_resolves_lien_position():
    mock_resp = Mock(status_code=200)
    mock_resp.json.return_value = [
        {
            "subTypeId": 1001035, "subTypeName": "Office Buildings",
            "ltv": 80, "policyCollateralDiscount": 20,
            "maxLienLimit": 1000008,  # catalog ID for "1st"
            "recoveryRate": 80, "isBase": True,
        }
    ]
    with patch.object(read_tools.httpx, "get", return_value=mock_resp):
        result = asyncio.run(mcp.call_tool("get_collateral_subtypes", {"main_type_id": 1000000, "auth_token": "tok"}))
        data = json.loads(result[0].text)
        subtype = data["subtypes"][0]
        # maxLienLimit should be resolved to "1st", not the catalog ID
        assert subtype["maxLienLimit"] == "1st"
        assert subtype["maxLienLimitId"] == 1000008


# =============================================================================
# Confirmation gate tests
# =============================================================================

def test_gate_blocks_first_call():
    args = {"main_type_name": "Medical Equipment"}
    gate = crud_tools.confirmation_gate("create_type", args, "", preview=args, action_text="create Medical Equipment")
    assert gate is not None
    assert gate["requiresConfirmation"] is True
    assert "confirmationToken" in gate
    assert "preview" in gate


def test_gate_allows_matching_token():
    args = {"main_type_name": "Medical Equipment"}
    token = crud_tools.confirmation_token("create_type", args)
    result = crud_tools.confirmation_gate("create_type", args, token, preview=args, action_text="x")
    assert result is None  # proceeds with write


def test_gate_rejects_changed_args():
    args_original = {"main_type_name": "Medical Equipment"}
    token = crud_tools.confirmation_token("create_type", args_original)
    # User changed the name
    args_changed = {"main_type_name": "Medical Equipment LLC"}
    result = crud_tools.confirmation_gate("create_type", args_changed, token, preview=args_changed, action_text="x")
    assert result is not None
    assert result["requiresConfirmation"] is True


def test_create_collateral_type_gate_on_first_call():
    result = asyncio.run(mcp.call_tool("create_collateral_type",
                                        {"main_type_name": "Machinery", "auth_token": "tok"}))
    data = json.loads(result[0].text)
    assert data["requiresConfirmation"] is True
    assert "confirmationToken" in data
    assert data["preview"]["mainTypeName"] == "Machinery"
    # typeCode auto-derived and shown in preview
    assert "typeCode" in data["preview"]


def test_create_collateral_type_validates_name_length():
    long_name = "X" * 101
    result = asyncio.run(mcp.call_tool("create_collateral_type",
                                        {"main_type_name": long_name, "auth_token": "tok"}))
    data = json.loads(result[0].text)
    assert "error" in data
    assert "100" in data["error"]


def test_create_collateral_subtype_validates_code_length():
    result = asyncio.run(mcp.call_tool("create_collateral_subtype", {
        "main_type_id": 1000012,
        "sub_type_name": "Test",
        "ltv": 80,
        "recovery_rate": 70.0,
        "collateral_code": "TOOLONGCODE",  # 11 chars, max is 10
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert "error" in data
    assert "10" in data["error"]


def test_create_collateral_subtype_validates_ltv_sum():
    result = asyncio.run(mcp.call_tool("create_collateral_subtype", {
        "main_type_id": 1000012,
        "sub_type_name": "Test Subtype",
        "ltv": 60,
        "policy_discount": 60,  # 60+60=120, not 100
        "recovery_rate": 68.0,
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert "error" in data
    assert "100" in data["error"]


def test_create_collateral_subtype_derives_discount():
    result = asyncio.run(mcp.call_tool("create_collateral_subtype", {
        "main_type_id": 1000012,
        "sub_type_name": "Test Subtype",
        "ltv": 75,  # no policy_discount — should auto-derive 25
        "recovery_rate": 68.0,
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert data.get("requiresConfirmation") is True
    assert data["preview"]["ltv"] == 75
    assert data["preview"]["policyDiscount"] == 25.0


def test_create_collateral_subtype_requires_recovery_rate():
    # recovery_rate has NO default — FastMCP enforces it via Pydantic before calling the function
    # This raises a ToolError (stronger than a dict error — model MUST provide it)
    from mcp.server.fastmcp.exceptions import ToolError
    with pytest.raises(ToolError) as exc_info:
        asyncio.run(mcp.call_tool("create_collateral_subtype", {
            "main_type_id": 1000012,
            "sub_type_name": "Test",
            "ltv": 75,
            # recovery_rate intentionally omitted
            "auth_token": "tok",
        }))
    assert "recovery_rate" in str(exc_info.value)
    assert "Field required" in str(exc_info.value)


def test_create_collateral_subtype_validates_recovery_rate_range():
    result = asyncio.run(mcp.call_tool("create_collateral_subtype", {
        "main_type_id": 1000012,
        "sub_type_name": "Test",
        "ltv": 75,
        "recovery_rate": 150,  # out of range
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert "error" in data


def test_create_collateral_subtype_defaults_lien_limit_to_first():
    result = asyncio.run(mcp.call_tool("create_collateral_subtype", {
        "main_type_id": 1000012,
        "sub_type_name": "Test Subtype",
        "ltv": 75,
        "recovery_rate": 68.0,
        # max_lien_limit not provided — should default to 1st
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert data.get("requiresConfirmation") is True
    assert data["preview"]["maxLienLimit"] == "1st"
    assert data["preview"]["maxLienLimitId"] == 1000008


def test_create_collateral_requires_subtype_id():
    # sub_type_id=0 passes Pydantic but our validation catches it
    result = asyncio.run(mcp.call_tool("create_collateral", {
        "collateral_name": "Test Collateral",
        "sub_type_id": 0,
        "owner_entity_id": "XYZ0064000C",
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert "error" in data
    assert "sub_type_id" in data["error"].lower() or "required" in data["error"].lower()


def test_create_collateral_validates_negative_value():
    result = asyncio.run(mcp.call_tool("create_collateral", {
        "collateral_name": "Test",
        "sub_type_id": 1001035,
        "owner_entity_id": "XYZ0064000C",
        "collateral_value": -500,
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert "error" in data


def test_derive_type_code():
    assert crud_tools._derive_type_code("Commercial Real Estate") == "commercial_real_estate"
    assert crud_tools._derive_type_code("Equipment & Machinery") == "equipment__machinery"
    assert crud_tools._derive_type_code("123 Test Type") == "test_type"  # leading digits stripped → no leading _


def test_validate_ltv_discount():
    ltv, disc, err = crud_tools._validate_ltv_discount(75, 25)
    assert err is None and ltv == 75.0 and disc == 25.0

    _, _, err = crud_tools._validate_ltv_discount(60, 60)
    assert err is not None and "100" in err

    _, _, err = crud_tools._validate_ltv_discount(-5, 105)
    assert err is not None


# =============================================================================
# Tests for tools added for teammate (view/update/delete)
# =============================================================================

def test_get_collateral_snapshot_returns_structured_data():
    """get_collateral_snapshot returns trimmed fields, not raw payload."""
    mock_resp = Mock(status_code=200)
    mock_resp.json.return_value = {
        "collateralInformation": {
            "overview": {
                "collateralId": "XYZ0045836COL",
                "collateralName": "Bootcamp Test Equipment",
                "mainTypeName": "Equipment",
                "subTypeName": "Agriculture",
                "collateralValue": 150000,
                "collateralStatus": "Active",
                "valuationDate": "2026-12-16",
                "collateralOwner": [{"ownerName": "Test Owner", "entityId": "XYZ0064000C", "ownerPercent": 100}],
            },
            "pledges": [],
        }
    }
    with patch.object(read_tools.httpx, "get", return_value=mock_resp):
        result = asyncio.run(mcp.call_tool("get_collateral_snapshot",
                                            {"collateral_id": "XYZ0045836COL", "auth_token": "tok"}))
        data = json.loads(result[0].text)
        assert data["collateral_id"] == "XYZ0045836COL"
        assert data["name"] == "Bootcamp Test Equipment"
        assert data["type"] == "Equipment"
        assert data["value"] == 150000
        assert len(data["owners"]) == 1
        assert data["pledge_count"] == 0


def test_get_collateral_snapshot_handles_missing_token():
    result = asyncio.run(mcp.call_tool("get_collateral_snapshot",
                                        {"collateral_id": "XYZ0045836COL", "auth_token": ""}))
    data = json.loads(result[0].text)
    assert "error" in data
    assert "token" in data["error"].lower() or "sign in" in data["error"].lower()


def test_update_collateral_gate_on_first_call():
    """update_collateral shows preview on first call, nothing written."""
    result = asyncio.run(mcp.call_tool("update_collateral", {
        "collateral_id": "XYZ0045836COL",
        "collateral_value": 175000,
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert data["requiresConfirmation"] is True
    assert data["preview"]["collateralId"] == "XYZ0045836COL"
    assert "collateralValue" in data["preview"]["fieldsToUpdate"]
    assert data["preview"]["fieldsToUpdate"]["collateralValue"] == 175000
    assert "note" in data["preview"]


def test_update_collateral_rejects_empty_update():
    """update_collateral with no fields returns clear error."""
    result = asyncio.run(mcp.call_tool("update_collateral", {
        "collateral_id": "XYZ0045836COL",
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert "error" in data
    assert "field" in data["error"].lower() or "No fields" in data["error"]


def test_update_collateral_gate_rejects_wrong_token():
    """update_collateral with wrong token returns new preview, not write."""
    result = asyncio.run(mcp.call_tool("update_collateral", {
        "collateral_id": "XYZ0045836COL",
        "collateral_value": 175000,
        "confirmationToken": "wrongtoken123",
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert data["requiresConfirmation"] is True
    assert "does not match" in data["instructions"]


def test_delete_collateral_gate_on_first_call():
    """delete_collateral shows PERMANENT warning on first call."""
    result = asyncio.run(mcp.call_tool("delete_collateral", {
        "collateral_id": "XYZ0045836COL",
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert data["requiresConfirmation"] is True
    assert data["preview"]["action"] == "PERMANENT DELETE"
    assert "cannot be undone" in data["preview"]["warning"].lower()
    assert len(data["preview"]["prerequisites"]) == 3
    assert "confirmationToken" in data


def test_delete_collateral_gate_rejects_wrong_token():
    """delete_collateral with wrong token returns new preview, not delete."""
    result = asyncio.run(mcp.call_tool("delete_collateral", {
        "collateral_id": "XYZ0045836COL",
        "confirmationToken": "badtoken",
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert data["requiresConfirmation"] is True


def test_delete_collateral_missing_id():
    result = asyncio.run(mcp.call_tool("delete_collateral", {
        "collateral_id": "",
        "auth_token": "tok",
    }))
    data = json.loads(result[0].text)
    assert "error" in data


def _resp(status=200, body=None):
    return Mock(status_code=status, json=Mock(return_value=body))


def test_list_collaterals_summarises_caps_limit_and_handles_empty():
    rows = {"rows": [{"collateralId": "A1COL", "collateralName": "N", "secret": 1}, {"noid": 1}]}
    with patch.object(read_tools.httpx, "post", return_value=_resp(200, rows)) as m:
        out = search_tools.list_collaterals(collateral_name="acme", limit=9999, auth_token="t")
        assert out["count"] == 1 and "secret" not in out["collaterals"][0]
        body = m.call_args.kwargs["json"]
        assert body["take"] == collateral_search_service.MAX_LIMIT
        assert body["filterModel"]["collateralName"]["filter"] == "acme"
    with patch.object(read_tools.httpx, "post", return_value=_resp(200, {"rows": []})):
        assert search_tools.list_collaterals(auth_token="t")["collaterals"] == []


def test_list_collaterals_errors():
    assert "whole number" in search_tools.list_collaterals(limit="abc", auth_token="t")["error"]
    assert "too long" in search_tools.list_collaterals("x" * 101, auth_token="t")["error"]
    assert "sign in" in search_tools.list_collaterals(auth_token="")["error"]
    with patch.object(read_tools.httpx, "post", return_value=_resp(403)):
        assert "permission" in search_tools.list_collaterals(auth_token="t")["error"]
    with patch.object(read_tools.httpx, "post", side_effect=read_tools.httpx.ConnectError("x")):
        assert "Cannot reach" in search_tools.list_collaterals(auth_token="t")["error"]


def test_list_collaterals_logs_status_not_token(caplog):
    with patch.object(read_tools.httpx, "post", return_value=_resp(200, {"rows": []})), caplog.at_level("INFO"):
        search_tools.list_collaterals(auth_token="SECRET")
    assert "POST /collateral/v2/records -> 200" in caplog.text and "SECRET" not in caplog.text


def test_list_collaterals_timeout_is_friendly_and_logged(caplog):
    with patch.object(read_tools.httpx, "post", side_effect=read_tools.httpx.ReadTimeout("slow")), caplog.at_level("WARNING"):
        assert "did not respond" in search_tools.list_collaterals(auth_token="t")["error"]
    assert "timed out" in caplog.text


def test_list_collaterals_maps_401_and_logs_connect_error(caplog):
    with patch.object(read_tools.httpx, "post", return_value=_resp(401)):
        assert "sign in again" in search_tools.list_collaterals(auth_token="t")["error"]
    with patch.object(read_tools.httpx, "post", side_effect=read_tools.httpx.ConnectError("boom")), caplog.at_level("ERROR"):
        search_tools.list_collaterals(auth_token="SECRET")
    assert "could not connect" in caplog.text and "SECRET" not in caplog.text


def test_list_collaterals_non_json_body_is_friendly_and_logged(caplog):
    bad = Mock(status_code=200, json=Mock(side_effect=ValueError))
    with patch.object(read_tools.httpx, "post", return_value=bad), caplog.at_level("ERROR"):
        assert "unreadable" in search_tools.list_collaterals(auth_token="t")["error"]
    assert "non-JSON" in caplog.text


def test_list_collaterals_logs_filter_and_limit(caplog):
    with patch.object(read_tools.httpx, "post", return_value=_resp(200, {"rows": []})), caplog.at_level("INFO"):
        search_tools.list_collaterals(collateral_name="acme", limit=5, auth_token="SECRET")
    assert "name='acme' limit=5" in caplog.text and "SECRET" not in caplog.text


def test_all_11_tools_registered():
    """Verify all 11 tools are present — 6 read + 5 write."""
    names = tool_names()
    read_tools_expected = {
        "list_collateral_types", "get_collateral_subtypes",
        "get_lien_position_catalog", "get_collateral_catalogs",
        "get_collateral_snapshot", "list_collaterals",
    }
    write_tools_expected = {
        "create_collateral_type", "create_collateral_subtype",
        "create_collateral", "update_collateral", "delete_collateral",
    }
    all_expected = read_tools_expected | write_tools_expected
    missing = all_expected - names
    assert not missing, f"Missing tools: {missing}"
    assert len(names) >= 11, f"Expected 11+ tools, got {len(names)}"
