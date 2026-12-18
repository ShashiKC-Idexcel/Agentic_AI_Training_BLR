"""Shared pytest fixtures for capstone tests.

Sets LOS_API_BASE_URL so tests that call read_tools._get() / _post() do not hit the
"not configured" guard before the httpx mock takes over.
"""

import os
import sys
from pathlib import Path

import pytest

# Code under test lives in src/: services/ at its root, plus the agent/ and mcp/ modules.
SRC = Path(__file__).resolve().parents[1]
for sub in (SRC, SRC / "agent", SRC / "mcp"):
    sys.path.insert(0, str(sub))

# Importing the tool modules registers every tool on the shared FastMCP instance.
from tools import crud_tools, read_tools, search_tools, taxonomy_tools  # noqa: E402,F401


@pytest.fixture(autouse=True)
def set_test_env(monkeypatch):
    """Set the minimum env vars every test needs to get past env-guard checks."""
    monkeypatch.setenv("LOS_API_BASE_URL", "https://test.losapi.example.com")
    monkeypatch.setenv("SERVICE_NAME", "test-capstone")
