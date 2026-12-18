"""The shared FastMCP instance. Tool modules import `mcp` from here.

The instructions are sent to every client - describe your domain, what the tools return and how
the IDs differ. Copy the style of collateral_agent_src/mcp/read/core/mcp_instance.py.
"""

import os

from mcp.server.fastmcp import FastMCP

INSTRUCTIONS = """Loan MCP server for Cync LOS (bootcamp capstone).

<role>
Read and write (create / update / withdraw) access to loan records.
</role>

<working_method>
- In-process loans are identified by an application number (e.g. XYZ0000044800, LOSD000024037). Booked
  (existing) loans have a separate loan number (e.g. 147852369). The two are not interchangeable: use the
  application number for in-process loans and the booked loan number for booked ones.
- Loan type, product and structure ids are catalog ids, not loan numbers.
- To create a loan: find the borrower (search_borrowers) and the relationship manager
  (search_relationship_managers) and have the user confirm both, choose the loan type (get_loan_types), then a
  product under that type (get_loan_products), and a loan structure when that product has any. Always tell the
  user the allowed choices.
- To withdraw a loan: show the user the allowed reasons and ways the request was received
  (get_withdrawal_options) and let them choose.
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
