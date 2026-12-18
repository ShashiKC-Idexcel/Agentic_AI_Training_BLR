"""Your capstone's read tools. One diagnostic tool plus a template - add your domain's read tools.

Every tool:
- declares `auth_token: str = ""` (AuthTokenHook fills it; FastMCP drops arguments a tool doesn't declare)
- reads LOS_API_BASE_URL from the environment
- has a timeout and returns clear errors the model can act on (practice ex07 friendly_error)
- never logs the token
"""

import logging
import os
from urllib.parse import urlparse

import httpx

from mcp_instance import mcp

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 150


def _base_url() -> str:
    return os.environ.get("LOS_API_BASE_URL", "").rstrip("/")


def _bare(token: str) -> str:
    token = (token or "").strip()
    return token[len("Bearer "):].strip() if token.startswith("Bearer ") else token


def _friendly_error(status: int, record_id: str) -> dict:
    messages = {
        401: "Token expired or invalid - ask the user to sign in again.",
        403: "No permission to read this record.",
        404: f"Not found: {record_id}",
    }
    if status in messages:
        return {"error": messages[status]}
    if status == 429 or status >= 500:
        return {"error": "LOS is busy or unavailable - try again shortly."}
    return {"error": f"Unexpected LOS error (HTTP {status})."}


def _get(path: str, record_id: str, auth_token: str) -> dict:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    url = f"{_base_url()}{path}"
    try:
        response = httpx.get(url, headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time - try again shortly."}
    logger.info("GET %s -> %s", path, response.status_code)
    if response.status_code != 200:
        return _friendly_error(response.status_code, record_id)
    return response.json()


def _los_host() -> str:
    parsed = urlparse(_base_url())
    return f"{parsed.scheme}://{parsed.netloc}"


def _covenant_base() -> str:
    return f"{_los_host()}/covenant"


def _covenant_request(
    method: str,
    path: str,
    auth_token: str,
    record_id: str = "",
    params: dict | None = None,
    json_body: dict | None = None,
) -> dict | list:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    url = f"{_covenant_base()}{path}"
    headers = {"Authorization": token}
    if json_body is not None:
        headers["Content-Type"] = "application/json"
    try:
        response = httpx.request(
            method,
            url,
            headers=headers,
            params=params,
            json=json_body,
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time - try again shortly."}
    logger.info("%s %s -> %s", method, path, response.status_code)
    if response.status_code != 200:
        return _friendly_error(response.status_code, record_id or "no records")
    return response.json()


@mcp.tool()
def token_check(auth_token: str = "") -> dict:
    """Diagnostic: report whether a user token reached this server (never returns the token).

    Use only when another tool says no token arrived.
    """
    token = _bare(auth_token)
    return {"token_received": bool(token), "token_length": len(token)}


@mcp.tool()
def list_ticklers(
    loan_number: str = "",
    status: str = "",
    entity_id: str = "",
    auth_token: str = "",
) -> dict | list:
    """List tickler records from Cync LOS using optional query filters (`loan_number`, `status`, `entity_id`).

    Use when the user wants to search or list ticklers by loan number, status, or entity.
    Do not supply auth_token; it is injected automatically.
    """
    params = {}
    if loan_number:
        params["loanNumber"] = loan_number
    if status:
        params["status"] = status
    if entity_id:
        params["entityId"] = entity_id
    return _covenant_request("GET", "/ticklers", auth_token, params=params or None)


@mcp.tool()
def get_tickler(tickler_id: str, auth_token: str = "") -> dict:
    """Look up a single tickler record by its `tickler_id`.

    Returns the tickler details and latest evaluation. If `ticklerTaskUniqueId` is null, it is a regular
    tickler (never sent to the customer portal); if non-null, it is a customer-portal tickler task.
    Do not supply auth_token; it is injected automatically.
    """
    if not tickler_id:
        return {"error": "tickler_id is required."}
    return _covenant_request("GET", f"/ticklers/{tickler_id}", auth_token, record_id=tickler_id)


@mcp.tool()
def browse_ticklers(filter_body: dict | None = None, auth_token: str = "") -> dict | list:
    """Paginated/filtered browse of tickler records and historical evaluations via `POST /V2/ticklers`.

    Use this for complex filtering, sorting, pagination, or prior recurring occurrences (pass
    `{"allHistory": true, ...}` in `filter_body`).
    Do not supply auth_token; it is injected automatically.
    """
    return _covenant_request("POST", "/V2/ticklers", auth_token, json_body=filter_body or {})


@mcp.tool()
def get_tickler_comments(evaluation_id: str, auth_token: str = "") -> dict | list:
    """Get comment history for a specific tickler evaluation (`evaluation_id`).

    Requires `evaluation_id` (not `tickler_id`). Do not supply auth_token; it is injected automatically.
    """
    if not evaluation_id:
        return {"error": "evaluation_id is required."}
    return _covenant_request(
        "GET",
        f"/ticklers/evaluations/{evaluation_id}/comments",
        auth_token,
        record_id=evaluation_id,
    )
