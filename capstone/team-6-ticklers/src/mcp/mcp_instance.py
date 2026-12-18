"""The shared FastMCP instance. Tool modules import `mcp` from here.

The instructions are sent to every client - describe your domain, what the tools return and how
the IDs differ. Copy the style of collateral_agent_src/mcp/read/core/mcp_instance.py.
"""

import os

from mcp.server.fastmcp import FastMCP

INSTRUCTIONS = """Tickler MCP server for Cync LOS (bootcamp capstone).

<role>
Read and write (create / update / delete) access to tickler records.
</role>

<working_method>
- Use `tickler_id` for a single tickler record, `evaluation_id` for tickler evaluation comments/status, and `loanNumber` (or filter params) when listing/browsing ticklers.
- Never guess an identifier; ask when a request is ambiguous.
- Write tools return a preview with requiresConfirmation first. Show it to the user and wait for their
  confirmation before calling again with the confirmationToken.
</working_method>
"""

# stateless_http=True is what AgentCore Runtime expects from a streamable-HTTP MCP server.
mcp = FastMCP(
    name="bootcamp-capstone",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions=INSTRUCTIONS,
)
