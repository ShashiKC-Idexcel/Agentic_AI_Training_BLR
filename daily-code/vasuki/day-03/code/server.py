"""Smallest useful MCP server - run it, inspect it, then grow it with Claude Code.

    cd participants/<YOUR_NAME>/mcp && python server.py        # streamable HTTP on :8000/mcp
"""

import os
from datetime import datetime, timezone

import requests
from dotenv import find_dotenv, load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: LOS_API_BASE_URL, ...

mcp = FastMCP(
    name="bootcamp-starter",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions="Read-only loan lookup tools for the bootcamp: ping, describe_token and get_loan.",
)


@mcp.tool()
def ping() -> str:
    """Health check. Returns 'pong' and the server time in UTC."""
    return f"pong {datetime.now(timezone.utc).isoformat(timespec='seconds')}"


@mcp.tool()
def describe_token(auth_token: str = "") -> dict:
    """Shows whether a tenant token reached this tool (never returns the token itself).

    Use it to check that your client or the gateway forwards the token.
    """
    token = auth_token.removeprefix("Bearer ").strip()
    return {"token_received": bool(token), "token_length": len(token)}


@mcp.tool()
def get_loan(loan_id: str, auth_token: str = ""):   # Python
    """Return the details of one loan request from the LOS system.

    Use when the user gives a specific loan request ID, for example XYZ0000034402.
    Do not use it to list or search loans.
    Returns the loan details as a dictionary, or {"error": ..., "loan_id": ...}
    if the loan cannot be returned.
    """
    base = os.environ["LOS_API_BASE_URL"]
    url = f"{base}/{loan_id}"
    try:
        res = requests.get(url, headers={"Authorization": auth_token}, timeout=10)
    except requests.RequestException as e:
        return {"error": f"could not reach the LOS API: {e}", "loan_id": loan_id}

    if res.status_code == 200:
        return res.json()
    if res.status_code == 404:
        return {"error": "not found", "loan_id": loan_id}
    if res.status_code in (401, 403):
        return {"error": "sign-in missing or expired", "loan_id": loan_id}
    return {"error": f"LOS API returned status {res.status_code}", "loan_id": loan_id}

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
