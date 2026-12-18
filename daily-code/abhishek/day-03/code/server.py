"""Lab 5 - Covenant MCP server.

    cd daily-code/abhishek/day-03/code
    python server.py                  # runs on http://localhost:8000/mcp
    MCP_PORT=8001 python server.py    # use a different port if 8000 is busy
"""

import os
from datetime import datetime, timezone

import requests
from dotenv import find_dotenv, load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

mcp = FastMCP(
    name="bootcamp-covenant",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions="Read-only covenant and tickler tools for the LOS.",
)


def _strip_bearer(token: str) -> str:
    token = (token or "").strip()
    return token[len("Bearer "):].strip() if token.startswith("Bearer ") else token


def _friendly_error(status: int, record_id: str = "") -> str:
    if status == 401:
        return "Token expired or invalid - ask the user to sign in again."
    if status == 403:
        return "No permission to read this record."
    if status == 404:
        return f"Not found: {record_id}"
    if status == 429 or status >= 500:
        return "LOS is busy or unavailable - try again shortly."
    return f"Unexpected LOS error (HTTP {status})."


@mcp.tool()
def ping() -> str:
    """Health check. Returns 'pong' and the server time in UTC."""
    return f"pong {datetime.now(timezone.utc).isoformat(timespec='seconds')}"


@mcp.tool()
def describe_token(auth_token: str = "") -> dict:
    """Shows whether a tenant token reached this tool (never returns the token itself).

    Use it to check that your client or the gateway forwards the token.
    """
    token = _strip_bearer(auth_token)
    return {"token_received": bool(token), "token_length": len(token)}


@mcp.tool()
def get_covenants_by_loan(loan_id: str, auth_token: str = "") -> dict:
    """Return all covenants for a given loan ID from the LOS.

    Use this tool when the user asks about covenants on a specific loan.
    Loan IDs follow the format XYZ0000000000 (e.g. XYZ0000003385).
    Entity IDs end in 'C' or 'I' - if given one, use get_covenants_by_entity instead.
    auth_token is injected automatically - never ask the user for it.
    """
    token = _strip_bearer(auth_token)
    url = f"{os.environ['LOS_API_BASE_URL']}/covenant/covenants?loanId={loan_id}"
    try:
        resp = requests.get(
            url,
            headers={"Authorization": token, "Content-Type": "application/json"},
            timeout=10,
        )
        if not resp.ok:
            return {"error": _friendly_error(resp.status_code, loan_id)}
        return resp.json()
    except requests.Timeout:
        return {"error": "LOS is busy or unavailable - try again shortly."}


@mcp.tool()
def get_covenants_by_entity(entity_id: str, auth_token: str = "") -> dict:
    """Return all covenants for a given entity ID from the LOS.

    Use this tool when the user asks about covenants on a specific entity or relationship.
    Entity IDs end in 'C' or 'I' (e.g. XYZ0000965C, XYZ0013786I).
    Do NOT use when a loanId is provided - use get_covenants_by_loan instead.
    auth_token is injected automatically - never ask the user for it.
    """
    token = _strip_bearer(auth_token)
    url = f"{os.environ['LOS_API_BASE_URL']}/covenant/covenants?entityId={entity_id}"
    try:
        resp = requests.get(
            url,
            headers={"Authorization": token, "Content-Type": "application/json"},
            timeout=10,
        )
        if not resp.ok:
            return {"error": _friendly_error(resp.status_code, entity_id)}
        return resp.json()
    except requests.Timeout:
        return {"error": "LOS is busy or unavailable - try again shortly."}


@mcp.tool()
def get_ticklers_by_loan(loan_id: str, auth_token: str = "") -> dict:
    """Return all ticklers (compliance tracking items) for a given loan ID from the LOS.

    Use when the user asks about ticklers, compliance tasks, or document tracking on a loan.
    Do NOT use for covenant data - use get_covenants_by_loan for that.
    auth_token is injected automatically - never ask the user for it.
    """
    token = _strip_bearer(auth_token)
    url = f"{os.environ['LOS_API_BASE_URL']}/covenant/ticklers?loanId={loan_id}"
    try:
        resp = requests.get(
            url,
            headers={"Authorization": token, "Content-Type": "application/json"},
            timeout=10,
        )
        if not resp.ok:
            return {"error": _friendly_error(resp.status_code, loan_id)}
        return resp.json()
    except requests.Timeout:
        return {"error": "LOS is busy or unavailable - try again shortly."}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
