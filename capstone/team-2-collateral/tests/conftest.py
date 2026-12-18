"""Shared pytest fixtures for capstone tests.

Sets LOS_API_BASE_URL so tests that call read_tools._get() / _post() do not hit the
"not configured" guard before the httpx mock takes over.
"""

import os
import pytest


@pytest.fixture(autouse=True)
def set_test_env(monkeypatch):
    """Set the minimum env vars every test needs to get past env-guard checks."""
    monkeypatch.setenv("LOS_API_BASE_URL", "https://test.losapi.example.com")
    monkeypatch.setenv("SERVICE_NAME", "test-capstone")
