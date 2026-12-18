"""Per-turn MCP sessions prevent cached-session expiry after idle periods."""
import asyncio
from pathlib import Path
import sys
from unittest.mock import Mock, patch
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
import gateway_session as gateway


def test_each_turn_connects_fresh_and_closes():
    first, second = Mock(), Mock()
    async def turns():
        async with gateway.gateway_session(delay=0) as tools:
            assert tools == ["first"]
        async with gateway.gateway_session(delay=0) as tools:
            assert tools == ["second"]
    with patch.object(gateway, "_connect", side_effect=[(first, ["first"]), (second, ["second"])]) as connect:
        asyncio.run(turns())
    assert connect.call_count == 2
    first.stop.assert_called_once_with(None, None, None)
    second.stop.assert_called_once_with(None, None, None)


def test_discovery_failure_retries():
    client = Mock()
    async def turn():
        async with gateway.gateway_session(delay=0) as tools:
            assert tools == ["update_collateral"]
    with patch.object(gateway, "_connect", side_effect=[RuntimeError("Session terminated"), (client, ["update_collateral"])]) as connect:
        asyncio.run(turn())
    assert connect.call_count == 2
    client.stop.assert_called_once()


def test_failed_turn_closes_without_replaying_write():
    client = Mock()
    async def turn():
        async with gateway.gateway_session(delay=0):
            raise RuntimeError("write outcome unknown")
    with patch.object(gateway, "_connect", return_value=(client, ["update_collateral"])) as connect:
        with pytest.raises(RuntimeError, match="write outcome unknown"):
            asyncio.run(turn())
    connect.assert_called_once()
    client.stop.assert_called_once()


def test_discovery_retry_is_bounded():
    async def turn():
        async with gateway.gateway_session(delay=0):
            pytest.fail("Must not run without tools")
    with patch.object(gateway, "_connect", side_effect=RuntimeError("unavailable")) as connect:
        with pytest.raises(RuntimeError):
            asyncio.run(turn())
    assert connect.call_count == 3


def test_transport_error_is_not_los_auth_expiry():
    from types import SimpleNamespace
    from transport_errors import TransportErrorHook
    hook = TransportErrorHook()
    hook.check(SimpleNamespace(result={"status": "error", "content": [{"text": "McpError: Session terminated"}]}))
    assert hook.failed
    auth = TransportErrorHook()
    auth.check(SimpleNamespace(result={"status": "error", "content": [{"text": "LOS returned HTTP 401"}]}))
    assert not auth.failed
