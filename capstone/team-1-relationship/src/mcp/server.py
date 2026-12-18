"""MCP server entrypoint for the capstone (AgentCore Runtime runs this file).

Imports every tool module (read_tools + crud_tools) so their @mcp.tool() decorators register, then serves streamable HTTP on
0.0.0.0:8000/mcp - the port and path AgentCore Runtime expects.

Run locally:  python capstone/starter/mcp/server.py   (then MCP Inspector -> http://localhost:8000/mcp)
"""

import logging
import os

from mcp_instance import mcp
from tools import crud_tools, read_tools, relationship_note_crud  # noqa: F401  (imported for @mcp.tool() registration)

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
