"""Smallest useful MCP server - run it, inspect it, then grow it with Claude Code.

    cd day-03/code && python server.py        # streamable HTTP on :8000/mcp
"""

import os
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP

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



import os
import sys
from pathlib import Path

import requests
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

# Reuse your Lab 1 cross-account session (lab1_model.py in the code folder).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab1_model import model_account_session  # noqa: E402

REQUEST_TIMEOUT_SECONDS = 10
MAX_LIST_LIMIT = 50

# Only the fields the model needs from each row of the list endpoint.
LIST_FIELDS = (
    "applicationNumber", "loanName", "borrowerNames", "proposedLoanAmount", "currency",
    "requestType", "stage", "level1", "level2", "bookedLoanNumber", "outstandingBalance",
    "relationshipManagerName", "modifiedAt",
)

# Values the /loan/v3/loanrequests list accepts for ?type=.
LOAN_TYPES = ("inprocess", "existing", "withdrawn", "declined")


def error_handler(status: int, record_id: str = "") -> str:
    """Turn an HTTP status from the LOS API into a message the model can act on."""
    if status == 401:
        return "Token expired or invalid - ask the user to sign in again."
    if status == 403:
        return "No permission to read this record."
    if status == 404:
        return f"Not found: {record_id}"
    if status == 429 or status >= 500:
        return "LOS is busy or unavailable - try again shortly."
    return f"Unexpected LOS error (HTTP {status})."


def _los_request(method: str, path: str, auth_token: str, record_id: str = "", body: dict | None = None):
    """Call the LOS API with the bare tenant token. Returns the JSON body or {"error": ...}."""
    base_url = os.environ.get("LOS_API_BASE_URL", "").rstrip("/")
    if not base_url:
        return {"error": "LOS API base URL is not configured."}
    headers = {
        "Authorization": auth_token,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    try:
        response = requests.request(
            method, f"{base_url}{path}", headers=headers, json=body, timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.Timeout:
        return {"error": "LOS did not respond in time - try again shortly."}
    except requests.RequestException:
        return {"error": "Could not reach LOS - try again shortly."}
    if not response.ok:
        return {"error": error_handler(response.status_code, record_id)}
    return response.json()


@mcp.tool()
def list_loans(loan_type: str = "inprocess", limit: int = 10, authToken: str = "") -> dict:
    """List the most recently modified loans in the LOS for one loan type.

    Use this when the user asks which loans exist, or needs an application number.
    Do not use it to look up one loan; use get_loan for that.


    Returns:
        {"loan_type": ..., "count": n, "loans": [...]} with application number, loan name,
        borrowers, proposed amount, stage and loan category for each loan,
        or {"error": "..."} when the request fails.
    """
    if loan_type not in LOAN_TYPES:
        return {"error": f"Invalid loan_type. Use one of: {', '.join(LOAN_TYPES)}."}
    limit = max(1, min(int(limit), MAX_LIST_LIMIT))
    body = {
        "startRow": 0, "endRow": limit, "rowGroupCols": [], "valueCols": [], "pivotCols": [],
        "pivotMode": False, "groupKeys": [], "filterModel": {},
        "sortModel": [{"sort": "desc", "colId": "modifiedAt"}],
        "skip": 0, "take": limit, "additionalPayload": {},
    }
    result = _los_request("POST", f"/loan/v3/loanrequests?type={loan_type}", authToken, body=body)
    if isinstance(result, dict) and "error" in result:
        return result
    rows = result if isinstance(result, list) else []
    loans = [{key: row.get(key) for key in LIST_FIELDS} for row in rows[:limit]]
    return {"loan_type": loan_type, "count": len(loans), "loans": loans}


@mcp.tool()
def get_loan(application_number: str, authToken: str = "") -> dict:
    """Get one loan request's details from the LOS by its application number.

    The details cover loan name, borrowers, request type, proposed amount, currency,
    loan category, stage, relationship and portfolio managers, and key dates.

    Returns:
        The loan details, or {"error": "Not found: <application_number>"} when no loan
        has that application number. Never invent loan data.
    """
    result = _los_request(
        "GET", f"/loan/v2/loanrequests/{application_number}", authToken, record_id=application_number,
    )
    # The API answers an unknown application number with 200 and an empty list.
    if not result:
        return {"error": error_handler(404, application_number)}
    return result


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
