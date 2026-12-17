"""Lab 5 - MCP server wrapping the Lab 3 collateral tools.

Run it:
    cd participants/venkatasai/mcp
    python server.py                      # serves http://localhost:8000/mcp

Inspect it (new terminal):
    npx @modelcontextprotocol/inspector   # pick Streamable HTTP, URL http://localhost:8000/mcp

Call from agent:
    python agent_mcp.py "Show me collateral XYZ0027727COL"

What this teaches:
    - MCP host/client/server roles
    - How the token travels (declare auth_token: str = "" on every tool or it's dropped)
    - What the real collateral_agent_src/mcp/read/ does extra (auth fallback chain, dispatch_base)
"""

import os
from datetime import datetime, timezone

import httpx
from dotenv import find_dotenv, load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

# ── FastMCP instance ──────────────────────────────────────────────────────────
mcp = FastMCP(
    name="bootcamp-collateral",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions=(
        "Read-only collateral tools for the Cync LOS bootcamp. "
        "Provides collateral snapshot lookup and loan pledge queries. "
        "Every tool requires a valid tenant JWT via auth_token."
    ),
)

BASE_URL = os.environ.get("LOS_API_BASE_URL", "").rstrip("/")
TIMEOUT = 10


def _bare(token: str) -> str:
    """Strip Bearer prefix — LOS API expects the bare JWT."""
    token = (token or "").strip()
    return token[len("Bearer "):].strip() if token.startswith("Bearer ") else token


def _friendly_error(status: int, context: str = "") -> dict:
    """Convert HTTP status codes into messages the model can act on."""
    messages = {
        401: "Token expired — ask the user to sign in again.",
        403: "Access denied — you do not have permission to view this record.",
        404: f"Not found{': ' + context if context else ''}.",
        500: "LOS API returned an internal error — try again shortly.",
    }
    return {"error": messages.get(status, f"Unexpected error (HTTP {status}).")}


# ── Diagnostic tools (Part A step 1) ─────────────────────────────────────────

@mcp.tool()
def ping() -> str:
    """Health check. Returns 'pong' and the server time in UTC."""
    return f"pong {datetime.now(timezone.utc).isoformat(timespec='seconds')}"


@mcp.tool()
def describe_token(auth_token: str = "") -> dict:
    """Shows whether a tenant token reached this tool (never returns the token itself).

    Use to verify that your agent or gateway is forwarding the token correctly.
    If token_received is false, check that AuthTokenHook(inject_snake_case=True) is set.
    """
    token = _bare(auth_token)
    return {
        "token_received": bool(token),
        "token_length": len(token),
        # Useful for debugging — shows first/last 4 chars without exposing the full token
        "token_preview": f"{token[:4]}...{token[-4:]}" if len(token) > 8 else "(too short)",
    }


# ── Collateral read tools (Part A step 2 — Lab 3 tools moved to MCP) ─────────
# Key difference from Lab 3: these are @mcp.tool() functions served over HTTP,
# not @tool() functions called in-process by the agent.
# The token travels: invocation_state -> AuthTokenHook -> tool arg -> LOS API

@mcp.tool()
def get_collateral_snapshot(collateral_id: str, auth_token: str = "") -> dict:
    """Return the full snapshot of one collateral record by its collateral ID.

    Returns: name, type/subtype, value, valuation date, status, address,
    owners (with ownership %), and existing pledges (LTV, equity, amount pledged).

    Use when: the user asks about a specific collateral record by ID.
    Collateral ID format: alphanumeric ending in COL (e.g. XYZ0027727COL).

    Do NOT use:
    - To search by name — use search_collateral instead.
    - After get_loan_pledges — it already contains full per-record detail.
    """
    token = _bare(auth_token)
    if not token:
        return {"error": "No auth token — TENANT_TOKEN may be missing from .env"}
    if not BASE_URL:
        return {"error": "LOS_API_BASE_URL is not set — check bootcamp.env"}

    url = f"{BASE_URL}/collateral/{collateral_id}/snapshot"
    try:
        resp = httpx.get(
            url,
            headers={"Authorization": token, "Accept": "application/json"},
            timeout=TIMEOUT,
        )
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time — try again shortly."}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API — check VPN or network."}

    if resp.status_code != 200:
        return _friendly_error(resp.status_code, context=collateral_id)

    data = resp.json()
    info = data.get("collateralInformation") or data
    overview = info.get("overview") or info
    owners = overview.get("collateralOwner") or []
    pledges = info.get("pledges") or []

    return {
        "collateral_id": overview.get("collateralId") or collateral_id,
        "name": overview.get("collateralName"),
        "type": overview.get("mainTypeName"),
        "sub_type": overview.get("subTypeName"),
        "value": overview.get("collateralValue"),
        "status": overview.get("collateralStatus"),
        "valuation_date": overview.get("valuationDate"),
        "address": overview.get("address"),
        "owners": [
            {"name": o.get("ownerName"), "percent": o.get("ownerPercent")}
            for o in (owners if isinstance(owners, list) else [owners])
        ],
        "pledge_count": len(pledges),
        "pledges": [
            {
                "loan": p.get("loanName"),
                "amount_pledged": p.get("amountPledged"),
                "ltv": p.get("proposedLtv"),
                "available_equity": p.get("availableEquity"),
            }
            for p in pledges
        ],
    }


@mcp.tool()
def get_loan_pledges(application_number: str, auth_token: str = "") -> dict:
    """Return all collateral pledged to a loan application.

    Returns each pledged collateral with: ID, name, type, value, lien position,
    pledge status, proposed LTV, available equity, and amount pledged.

    Use when: the user asks what collateral is on a specific loan.
    Application number format: alphanumeric, 13 characters (e.g. XYZ0000036910).

    Do NOT use:
    - To look up a collateral record by itself — use get_collateral_snapshot.
    - For entity/owner collateral — use a separate entity tool.
    """
    token = _bare(auth_token)
    if not token:
        return {"error": "No auth token — TENANT_TOKEN may be missing from .env"}
    if not BASE_URL:
        return {"error": "LOS_API_BASE_URL is not set — check bootcamp.env"}

    url = f"{BASE_URL}/collateral/pledges?applicationNumber={application_number}&loanType=new"
    try:
        resp = httpx.get(
            url,
            headers={"Authorization": token, "Accept": "application/json"},
            timeout=TIMEOUT,
        )
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time — try again shortly."}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API — check VPN or network."}

    if resp.status_code != 200:
        return _friendly_error(resp.status_code, context=application_number)

    data = resp.json()
    pledges = data if isinstance(data, list) else data.get("pledges") or data.get("data") or []

    return {
        "application_number": application_number,
        "pledge_count": len(pledges),
        "pledges": [
            {
                "collateral_id": p.get("collateralUniqueId"),
                "name": p.get("collateralName"),
                "type": p.get("mainTypeName"),
                "value": p.get("collateralValue"),
                "amount_pledged": p.get("amountPledged"),
                "lien_position": p.get("lienPosition"),
                "status": p.get("pledgeStatus"),
                "proposed_ltv": p.get("proposedLtv"),
                "available_equity": p.get("availableEquity"),
            }
            for p in pledges
        ],
    }


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
