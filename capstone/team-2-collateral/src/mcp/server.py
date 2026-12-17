"""MCP server entrypoint — Team 2 Collateral Type & Creation agent.

Imports every tool module for @mcp.tool() registration (import-time side effect),
then serves streamable HTTP on 0.0.0.0:8000/mcp — the port/path AgentCore Runtime expects.

Run locally:
    cd teams/team-2/capstone
    source ../../../.venv/Scripts/activate
    python mcp/server.py

Inspect with MCP Inspector:
    npx @modelcontextprotocol/inspector
    -> Streamable HTTP -> http://localhost:8000/mcp

Reference: collateral_agent_src/mcp/read/server.py
           collateral_agent_src/mcp/crud/server.py
"""

import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # services/ sits next to mcp/ locally (deploy copies it into mcp/)

from mcp_instance import mcp
from tools import crud_tools, read_tools, search_tools  # noqa: F401 — imported for @mcp.tool() registration

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
