"""Offline checks for the capstone starter - run before every deploy (from the team folder):

    pytest src/tests -q

Add a test for each tool you write (mock httpx like practice/tests/test_ex10.py does).
"""

import asyncio
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

STARTER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STARTER / "mcp"))

import server  # noqa: E402,F401  (registers every tool)
from mcp_instance import mcp  # noqa: E402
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
