"""The shared FastMCP instance. Tool modules import `mcp` from here.

The instructions are sent to every client - describe your domain, what the tools return and how
the IDs differ. Copy the style of collateral_agent_src/mcp/read/core/mcp_instance.py.
"""

import os

from mcp.server.fastmcp import FastMCP

INSTRUCTIONS = """Relationship read MCP server for Cync LOS (bootcamp capstone).

<role>
Read and write (create / update / delete) access to Relationship records.
</role>

<working_method>
- update_relationship takes the relationship (entity) ID, e.g. 'XYZ0119607C'. create_relationship takes names,
  not IDs: business_name for a commercial relationship (the default), first_name + last_name for an individual.
- On create, never ask for status, core unique ID or profile: new relationships are Active, have no core
  unique ID, and get the Customer profile unless the user names another one.
- Note tools take the relationship ID plus, for update/delete, the note ID. list_relationship_notes shows
  a relationship's notes with their IDs. Note type defaults to General.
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
