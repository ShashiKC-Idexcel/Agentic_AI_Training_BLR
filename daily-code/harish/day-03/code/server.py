"""Smallest useful MCP server - run it, inspect it, then grow it with Claude Code.

    cd participants/<YOUR_NAME>/mcp && python server.py        # streamable HTTP on :8000/mcp
"""

import os
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
from dotenv import find_dotenv, load_dotenv
load_dotenv(find_dotenv("bootcamp.env"))
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    name="bootcamp-starter",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions="Starter server for the bootcamp. Read-only demo tools.",
)

def _strip_bearer(token: str) -> str:
    token = (token or "").strip()
    return token.removeprefix("Bearer ").strip()


def current_auth_token(explicit_token: str = "") -> str:
    """Resolve the bare tenant JWT in order:
    1. Explicit auth_token tool argument (local runs / Strands AuthTokenHook(inject_snake_case=True))
    2. params._meta.auth_token (external clients through AgentCore Gateway interceptor)
    3. Authorization HTTP header (fallback if headers are forwarded)
    """
    explicit = _strip_bearer(explicit_token)
    if explicit:
        return explicit

    try:
        request_context = mcp.get_context().request_context
    except Exception:
        return ""

    meta = request_context.meta
    meta_token = _strip_bearer(getattr(meta, "auth_token", None) or "") if meta is not None else ""
    if meta_token:
        return meta_token

    request = request_context.request
    header_token = _strip_bearer(request.headers.get("authorization", "")) if request is not None else ""
    return header_token


def _los_request(method: str, url: str, auth_token: str = "", record_id: str = "", json_body: dict | None = None):
    token = current_auth_token(auth_token)
    headers = {"Authorization": token}
    if json_body is not None:
        headers["Content-Type"] = "application/json"
    try:
        response = requests.request(method, url, headers=headers, json=json_body, timeout=10)
    except requests.Timeout:
        return {"error": "Request to LOS timed out - try again shortly."}
    except requests.RequestException as exc:
        return {"error": f"Could not reach LOS: {type(exc).__name__}"}

    if response.status_code == 401:
        return {"error": "Token expired or invalid - ask the user to sign in again."}
    if response.status_code == 403:
        return {"error": "No permission to read this record."}
    if response.status_code == 404:
        return {"error": f"Not found: {record_id}"}
    if response.status_code != 200:
        return {"error": f"Unexpected LOS error (HTTP {response.status_code})."}

    try:
        data = response.json()
    except ValueError:
        return {"error": "LOS returned a non-JSON response."}
    if not data:
        return {"error": f"Not found: {record_id or 'no records'}"}
    return data


def _los_host() -> str:
    parsed = urlparse(os.environ["LOS_API_BASE_URL"])
    return f"{parsed.scheme}://{parsed.netloc}"


@mcp.tool()
def get_inprocess_loan(application_number: str, auth_token: str = "") -> dict:
    """Look up a single loan request in LOS by its loan application number (e.g. XYZ0000043615).

    Returns the loan record JSON from LOS, or an error dict if not found or if the request fails.
    Do NOT call this tool if the user gave an entity/borrower ID (such as XYZ0096239C) instead of a loan application number, or if no ID was given.
    Do not supply auth_token; it is injected automatically.
    """
    url = os.environ["LOS_API_BASE_URL"].rstrip("/") + f"/{application_number}"
    return _los_request("GET", url, auth_token, record_id=application_number)


@mcp.tool()
def get_loan_snapshot(application_number: str, auth_token: str = "") -> dict:
    """Look up workflow stages and tasks snapshot for a loan in LOS by its loan application number (e.g. XYZ0000043615).

    Use this when the user asks about stages, tasks, or workflow progress for a specific loan application number.
    Do NOT call this tool if the user gave an entity/borrower ID (such as XYZ0096239C) instead of a loan application number, or if no ID was given.
    Do not supply auth_token; it is injected automatically.
    """
    url = os.environ["LOS_API_BASE_URL"].rstrip("/") + f"/snapshot/{application_number}"
    return _los_request("GET", url, auth_token, record_id=application_number)


@mcp.tool()
def list_loans(loan_type: str = "inprocess", limit: int = 10, auth_token: str = "") -> list[dict] | dict:
    """List loan requests from LOS.

    Allowed loan_type values: "inprocess" (default) or "existing".
    Returns up to `limit` loan summaries from LOS (applicationNumber, loanName, loanRequestId).
    Do not supply auth_token; it is injected automatically.
    """
    if loan_type not in ("inprocess", "existing"):
        return {"error": "Invalid loan_type. Use 'inprocess' or 'existing'."}
    url = f"{_los_host()}/loan/v3/loanrequests?type={loan_type}"
    data = _los_request("POST", url, auth_token, json_body={"startRow": 0, "endRow": limit})
    if isinstance(data, dict):
        return data
    return [
        {
            "applicationNumber": item.get("applicationNumber"),
            "loanName": item.get("loanName"),
            "loanRequestId": item.get("loanRequestId"),
        }
        for item in data[:limit]
    ]


@mcp.tool()
def get_loan(application_number: str, auth_token: str = "") -> dict:
    """Look up a loan in LOS by its application number (e.g. XYZ0000043615).

    Returns the loan record JSON from LOS, or an error dict if not found.
    Do NOT call this tool if no application number was given.
    Do not supply auth_token; it is injected automatically.
    """
    url = os.environ["LOS_API_BASE_URL"].rstrip("/") + f"/{application_number}"
    return _los_request("GET", url, auth_token, record_id=application_number)


@mcp.tool()
def ping() -> str:
    """Health check. Returns 'pong' and the server time in UTC."""
    return f"pong {datetime.now(timezone.utc).isoformat(timespec='seconds')}"


@mcp.tool()
def describe_token(auth_token: str = "") -> dict:
    """Shows whether a tenant token reached this tool (never returns the token itself).

    Use it to check that your client or the gateway forwards the token.
    """
    token = current_auth_token(auth_token)
    return {"token_received": bool(token), "token_length": len(token)}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")