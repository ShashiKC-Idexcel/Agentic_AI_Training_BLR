"""Read this file: it is the lesson. `Mock` stands in for the HTTP client, so the test controls the
response and then checks exactly what your code sent - no network, no token, no LOS."""

from unittest.mock import Mock

import pytest
from load_helper import load

m = load("ex10_mocking")


def fake_http(status, body=None):
    http = Mock()
    http.get.return_value = Mock(status_code=status, json=Mock(return_value=body or {}))
    return http


def test_returns_name_and_sends_token_and_timeout():
    http = fake_http(200, {"name": "Acme Farms"})
    assert m.get_entity_name(http, "https://los.example", "E-1", "jwt") == "Acme Farms"
    http.get.assert_called_once_with("https://los.example/entities/E-1", headers={"Authorization": "jwt"}, timeout=10)


def test_not_found_returns_none():
    assert m.get_entity_name(fake_http(404), "https://los.example", "E-9", "jwt") is None


def test_other_status_raises():
    with pytest.raises(RuntimeError, match="LOS error 500"):
        m.get_entity_name(fake_http(500), "https://los.example", "E-1", "jwt")
