"""Smallest useful MCP server - run it, inspect it, then grow it with Claude Code.

    cd participants/<YOUR_NAME>/mcp && python server.py        # streamable HTTP on :8000/mcp
"""

import os
import re
from datetime import datetime, timezone
from urllib.parse import quote

import requests
from mcp.server.fastmcp import FastMCP

LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]

LOS_API_BASE_URL = os.environ.get("LOS_API_BASE_URL", "https://losdevapi.cyncsoftware.com")
GENERIC_ERROR = "An error occurred"

mcp = FastMCP(
    name="bootcamp-starter",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions="Starter server for the bootcamp. Read-only demo tools.",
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
def list_loans(status: str, auth_token: str = "") -> list[dict]:
    """List sample loans (loan_id like "L-001", borrower, amount, status) filtered by status.

    Args:
        status: Exactly "open" or "closed". Any other value returns an error listing the allowed values.
        auth_token: Tenant token, forwarded by the client or gateway. The model must NOT supply this.

    Use for "which loans are open / closed" questions.
    Do NOT use to fetch the details of one loan. The "L-###" IDs returned here are not LOS loan request
    IDs, so do not pass them to get_loan.
    """
    normalized = status.strip().lower()
    if normalized not in {"open", "closed"}:
        return [{"error": "invalid status", "allowed": ["open", "closed"]}]
    return [loan for loan in LOANS if loan["status"] == normalized]


@mcp.tool()
def get_loan(loan_id: str = "", auth_token: str = "") -> dict:
    """Fetch one loan request from the LOS by its ID.

    Returns {"ok": True, "data": <LOS response>} on success, or
    {"ok": False, "error": ..., "error_kind": "auth" | "not_found" | "http" | "network"} on failure.

    Args:
        loan_id: The loan request ID exactly as the user gave it, e.g. "XYZ0000044800" or "44800".
            Do not change, shorten or guess it. If the user gave no ID, ask for it.
        auth_token: Tenant token, forwarded by the client or gateway. The model must NOT supply this.

    Use for "find / show loan <id>" questions.
    Do NOT use to list or count loans.
    Do NOT use for other identifiers (entity, borrower or customer IDs, borrower names, or "L-###" IDs from
    list_loans). If the user gives one of those, say it is not a loan request ID and ask for the loan ID.
    """
    if not auth_token:
        return {"ok": False, "error": "Missing auth token", "error_kind": "auth"}

    requested = str(loan_id).strip()
    if not requested:
        return {"ok": False, "error": "No loan ID given", "error_kind": "http"}

    candidates = [requested]
    # "XYZ0000044800" is realm prefix + zero-padded number; retry once with the plain number (44800).
    match = re.fullmatch(r"[A-Za-z]{3}0+(\d+)", requested)
    if match and match.group(1) != requested:
        candidates.append(match.group(1))

    for candidate in candidates:
        try:
            resp = requests.get(
                f"{LOS_API_BASE_URL}/loan/v2/loanrequests/{quote(candidate, safe='')}",
                headers={"Authorization": auth_token},
                timeout=30,
            )
        except requests.RequestException:
            return {"ok": False, "error": GENERIC_ERROR, "error_kind": "network"}

        if resp.status_code in (401, 403):
            return {"ok": False, "error": "Auth token rejected or expired", "error_kind": "auth"}
        if resp.status_code in (400, 404):
            continue
        if not resp.ok:
            return {"ok": False, "error": GENERIC_ERROR, "error_kind": "http", "status": resp.status_code}
        return {"ok": True, "data": resp.json()}

    return {"ok": False, "error": f"Not found: no loan request {requested}", "error_kind": "not_found"}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
