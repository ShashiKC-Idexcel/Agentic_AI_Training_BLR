"""Lifecycle safety tests for custom taxonomy and grounded list metadata."""
import asyncio
import json
from unittest.mock import patch

import httpx
import pytest
from mcp_instance import mcp
from tools import taxonomy_tools as tools
from tools import read_tools


def call(name, **arguments):
    return json.loads(asyncio.run(mcp.call_tool(name, arguments))[0].text)


@pytest.mark.parametrize("name,args,current", [
    ("update_collateral_type", {"main_type_id": 42, "main_type_name": "New"}, {"mainTypeId": 42, "mainTypeName": "Old", "typeCode": "old", "isBase": False}),
    ("delete_collateral_type", {"main_type_id": 42}, {"mainTypeId": 42, "mainTypeName": "Old", "isBase": False}),
    ("update_collateral_subtype", {"sub_type_id": 52, "ltv": 75.0}, {"subTypeId": 52, "mainTypeId": 42, "ltv": 80, "policyCollateralDiscount": 20, "recoveryRate": 60, "isBase": False}),
    ("delete_collateral_subtype", {"sub_type_id": 52}, {"subTypeId": 52, "isBase": False}),
])
def test_taxonomy_preview_confirm_and_preservation(name, args, current):
    with patch.object(tools, "_type", return_value=current), patch.object(tools, "_subtype", return_value=current), \
         patch.object(tools, "_get", return_value=[]), patch("httpx.request", return_value=httpx.Response(204)) as send:
        preview = call(name, **args, auth_token="test")
        assert preview["requiresConfirmation"]
        send.assert_not_called()
        changed = call(name, **args, confirmationToken="invalid", auth_token="test")
        assert changed["requiresConfirmation"]
        send.assert_not_called()
        result = call(name, **args, confirmationToken=preview["confirmationToken"], auth_token="test")
        assert result["success"]
        send.assert_called_once()
        if name == "update_collateral_type":
            assert send.call_args.kwargs["json"]["typeCode"] == "old"
        if name == "update_collateral_subtype":
            body = send.call_args.kwargs["json"]
            assert body["ltv"] == 75
            assert body["policyCollateralDiscount"] == 25
            assert body["mainTypeId"] == 42
            assert body["recoveryRate"] == 60


@pytest.mark.parametrize("kind", ["type", "subtype"])
def test_system_taxonomy_is_protected(kind):
    with patch.object(tools, "_type", return_value={"isBase": True}), patch.object(tools, "_subtype", return_value={"isBase": True}), patch.object(tools, "_get", return_value=[]), patch("httpx.request") as send:
        args = {"main_type_id": 42} if kind == "type" else {"sub_type_id": 52}
        result = call("delete_collateral_" + kind, **args, auth_token="test")
        assert "protected" in result["error"]
        send.assert_not_called()


def test_dependent_type_cannot_be_deleted():
    with patch.object(tools, "_type", return_value={"mainTypeId": 42}), patch.object(tools, "_get", return_value=[{"subTypeId": 52}]):
        assert "subtypes" in call("delete_collateral_type", main_type_id=42, auth_token="test")["error"]


def test_changed_live_taxonomy_invalidates_preview():
    with patch.object(tools, "_subtype", side_effect=[{"subTypeId": 52, "subTypeName": "Old"}, {"subTypeId": 52, "subTypeName": "Other editor"}]):
        preview = call("delete_collateral_subtype", sub_type_id=52, auth_token="test")
        changed = call("delete_collateral_subtype", sub_type_id=52, auth_token="test", confirmationToken=preview["confirmationToken"])
        assert changed["requiresConfirmation"]
        assert changed["confirmationToken"] != preview["confirmationToken"]


def test_type_paging_does_not_claim_complete_list():
    rows = [{"mainTypeId": i + 1, "mainTypeName": f"Type {i}"} for i in range(60)]
    with patch.object(read_tools, "_get", return_value=rows):
        result = call("list_collateral_types", auth_token="test")
        assert result["count"] == 60
        assert result["returned_count"] == 50
        assert result["metadata"]["has_more"]
        assert result["metadata"]["next_offset"] == 50
        filtered = call("list_collateral_types", auth_token="test", name_filter="Type 59")
        assert filtered["count"] == 1
        assert not filtered["metadata"]["has_more"]


def test_zero_policy_values_are_not_lost():
    rows = [{"subTypeId": 52, "ltv": 0, "recoveryRate": 0, "policyCollateralDiscount": 100}]
    with patch.object(read_tools, "_get", return_value=rows):
        subtype = call("get_collateral_subtypes", main_type_id=42, auth_token="test")["subtypes"][0]
        assert subtype["ltv"] == 0 and subtype["recoveryRate"] == 0
        assert subtype["sections"] == []


def test_static_catalog_is_labeled():
    assert call("get_collateral_catalogs")["metadata"]["live"] is False


def test_all_taxonomy_tool_schemas_are_explicit():
    registered = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in registered}
    assert {"update_collateral_type", "delete_collateral_type", "update_collateral_subtype", "delete_collateral_subtype"} <= names
    for tool in registered:
        assert "auth_token" in tool.inputSchema["properties"]
        assert len(tool.description) > 40
