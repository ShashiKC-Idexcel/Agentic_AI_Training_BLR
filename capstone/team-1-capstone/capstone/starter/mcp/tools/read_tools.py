"""Your capstone's read tools. One diagnostic tool plus a template - add your domain's read tools.

Every tool:
- declares `auth_token: str = ""` (AuthTokenHook fills it; FastMCP drops arguments a tool doesn't declare)
- reads LOS_API_BASE_URL from the environment
- has a timeout and returns clear errors the model can act on (practice ex07 friendly_error)
- never logs the token
"""

import logging
import os

import httpx

from mcp_instance import mcp

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 10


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


@mcp.tool()
def token_check(auth_token: str = "") -> dict:
    """Diagnostic: report whether a user token reached this server (never returns the token).

    Use only when another tool says no token arrived.
    """
    token = _bare(auth_token)
    return {"token_received": bool(token), "token_length": len(token)}


# TODO: replace with your first real read tool. Keep the shape:
#
# @mcp.tool()
# def get_<thing>(<thing>_id: str, auth_token: str = "") -> dict:
#     """Return one <thing> by its <thing> ID (format: <example>). Use when the user gives a <thing> ID.
#
#     Do not use for <other ID types>.
#     """
#     data = _get(f"/<path>/{<thing>_id}", <thing>_id, auth_token)
#     if "error" in data:
#         return data
#     return {<only the fields the model needs>}
