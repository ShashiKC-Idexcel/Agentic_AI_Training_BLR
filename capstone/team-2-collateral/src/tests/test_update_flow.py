"""Exercise the actual confirmed MCP update path, including HTTP payloads."""
import asyncio
import json
from unittest.mock import patch

import httpx
import pytest
from mcp_instance import mcp


def call(**args):
    result = asyncio.run(mcp.call_tool("update_collateral", args))
    return json.loads(result[0].text)


def test_confirmed_update_preserves_record():
    args = {"collateral_id": "XYZ0045836COL", "collateral_value": 175000.0, "auth_token": "test-token"}
    current = {"collateralId": args["collateral_id"], "collateralName": "Equipment", "collateralValue": "150000",
               "subTypeId": 12, "owner": [{"entityId": "owner"}], "address": {"city": "Bengaluru"}}
    with patch("httpx.get", return_value=httpx.Response(200, json=current)) as get, \
         patch("httpx.put", return_value=httpx.Response(204)) as put:
        preview = call(**args)
        get.assert_not_called()
        put.assert_not_called()
        result = call(**args, confirmationToken=preview["confirmationToken"])
        assert result["success"] is True
        get.assert_called_once()
        put.assert_called_once()
        assert put.call_args.kwargs["json"] == {**current, "collateralValue": 175000.0}
        assert put.call_args.kwargs["headers"]["Authorization"] == "test-token"


def test_failed_read_never_sends_put():
    args = {"collateral_id": "XYZ0045836COL", "collateral_value": 175000.0, "auth_token": "test-token"}
    preview = call(**args)
    with patch("httpx.get", return_value=httpx.Response(401)), patch("httpx.put") as put:
        result = call(**args, confirmationToken=preview["confirmationToken"])
        assert "error" in result
        put.assert_not_called()


@pytest.mark.parametrize("field,value", [("ownership_type_id", 1000967), ("valuation_date", "2026-12-17"), ("description", "Changed")])
def test_create_token_covers_optional_fields(field, value):
    args = {"collateral_name": "Test equipment", "sub_type_id": 12, "owner_entity_id": "TESTOWNER"}
    def preview(fields):
        result = asyncio.run(mcp.call_tool("create_collateral", fields))
        return json.loads(result[0].text)
    first = preview(args)
    changed = preview({**args, field: value, "confirmationToken": first["confirmationToken"]})
    assert changed["requiresConfirmation"] is True
    assert first["confirmationToken"] != changed["confirmationToken"]


def test_subtype_token_covers_description():
    args = {"main_type_id": 12, "sub_type_name": "Equipment", "ltv": 75.0, "recovery_rate": 60.0}
    def preview(fields):
        result = asyncio.run(mcp.call_tool("create_collateral_subtype", fields))
        return json.loads(result[0].text)
    first = preview(args)
    changed = preview({**args, "sub_type_description": "Changed", "confirmationToken": first["confirmationToken"]})
    assert changed["requiresConfirmation"] is True
    assert first["confirmationToken"] != changed["confirmationToken"]
