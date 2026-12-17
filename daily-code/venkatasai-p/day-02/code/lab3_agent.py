"""Lab 3 - Collateral agent with real LOS API tools and AuthTokenHook.

Run from this folder:
    cd participants/venkatasai/day-2
    python lab3_agent.py "Show me collateral XYZ0027727COL"

Before running:
    1. TENANT_TOKEN in your .env  (get from trainer — expires within hours)
    2. LOS_API_BASE_URL in bootcamp.env = https://losdevapi.cyncsoftware.com  ✅

How the token flows (key Day 2 concept):
    TENANT_TOKEN passed as invocation_state["authToken"]
        -> AuthTokenHook fires before EVERY tool call
        -> Hook overwrites authToken in the tool's input from server-side state
        -> Tool receives the real token (model can never invent or change it)
        -> Tool sends it as the bare Authorization header to the LOS API
"""

import os
import sys
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

load_dotenv()                             # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))  # shared: role, model, guardrail, region, LOS_API_BASE_URL

# --- Path setup ---
_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT / "shared" / "python" / "los_agents_common"))

_BOOTCAMP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_BOOTCAMP / "participants" / "venkatasai" / "day-1"))

from lab1_model import model_account_session                  # noqa: E402
from los_agents_common.agentcore.hooks import AuthTokenHook   # noqa: E402

# --- Config ---
# api_host() in the reference agent builds: https://{ResourceNamePrefix}{EnvironmentType}api.cyncsoftware.com
# LOS_API_BASE_URL=https://losdevapi.cyncsoftware.com covers this directly.
BASE_URL = os.environ.get("LOS_API_BASE_URL", "").rstrip("/")
TENANT_TOKEN = os.environ.get("TENANT_TOKEN", "")

_TIMEOUT = 10
_HEADERS_ACCEPT = "application/json"


def _friendly_error(status_code: int, context: str = "") -> dict:
    """Convert HTTP status codes to messages the model can act on.

    The model can't do anything useful with a stack trace.
    It CAN tell the user 'your session expired, please sign in again'.
    """
    messages = {
        401: "Token expired — ask the user to sign in again",
        403: "Access denied — you do not have permission to view this record",
        404: f"Not found{': ' + context if context else ''}",
        408: "Request timed out — the LOS API did not respond",
        500: "LOS API returned an internal server error — try again shortly",
    }
    return {"error": messages.get(status_code, f"Unexpected error (HTTP {status_code})")}


# =============================================================================
# TOOL 1 — get_collateral_snapshot
# Real endpoint: GET /collateral/{collateralId}/snapshot
# Source: collateral_agent_src/src/service/crud/los_client.py -> get_snapshot()
# =============================================================================
@tool
def get_collateral_snapshot(collateral_id: str, authToken: str = "") -> dict:
    """Get the full snapshot of one collateral record by its collateral ID.

    Returns overview (value, type/subtype, address), owners, valuation, component
    details, and existing pledges (LTV, available equity, amount pledged).

    Use this tool when the user asks about a specific collateral record by ID.
    Collateral IDs follow the format XYZ0027727COL (alphanumeric, ends in COL).
    Do NOT use this tool to search or list collateral — use search_collateral instead.

    Args:
        collateral_id: The collateral unique ID (e.g. XYZ0027727COL).
        authToken: Injected automatically by AuthTokenHook — do not supply this.
    """
    if not BASE_URL:
        return {"error": "LOS_API_BASE_URL is not set — check bootcamp.env"}
    if not authToken:
        return {"error": "No auth token — TENANT_TOKEN may be missing from .env"}

    # Matches: get_snapshot() in collateral_agent_src/src/service/crud/los_client.py
    url = f"{BASE_URL}/collateral/{quote(str(collateral_id), safe='')}/snapshot"

    try:
        resp = requests.get(
            url,
            headers={"Authorization": authToken, "Accept": _HEADERS_ACCEPT},
            timeout=_TIMEOUT,
        )
        if resp.status_code == 200:
            data = resp.json()
            # Response is wrapped: data["collateralInformation"]["overview"]
            info = data.get("collateralInformation") or data
            overview = info.get("overview") or info
            return {
                "collateral_id": overview.get("collateralId") or collateral_id,
                "name": overview.get("collateralName"),
                "type": overview.get("mainTypeName") or overview.get("collateralType"),
                "sub_type": overview.get("subTypeName") or overview.get("collateralSubType"),
                "value": overview.get("collateralValue"),
                "status": overview.get("collateralStatus"),
                "address": overview.get("address"),
                "owners": overview.get("collateralOwner") or overview.get("owners"),
                "pledges": info.get("pledges"),
                "available_equity": overview.get("availableEquity"),
                "amount_pledged": overview.get("amountPledged"),
            }
        return _friendly_error(resp.status_code, context=collateral_id)

    except requests.Timeout:
        return {"error": "Request timed out — the LOS API did not respond in 10 seconds"}
    except requests.ConnectionError:
        return {"error": "Cannot reach the LOS API — check VPN or network connection"}


# =============================================================================
# TOOL 2 — get_loan_pledges
# Real endpoint: GET /collateral/pledges?applicationNumber={n}&loanType=new
# Source: collateral_agent_src/src/service/crud/los_client.py -> get_loan_pledges()
# =============================================================================
@tool
def get_loan_pledges(application_number: str, authToken: str = "") -> dict:
    """Get all collateral pledged to a loan application.

    Returns each pledged collateral with full detail: collateral ID/name/type,
    value, lien position, pledge status, LTV, available equity, and amount pledged.

    Use this tool when the user asks what collateral is on a loan or application.
    Application numbers follow the format XYZ0000036910 (alphanumeric).
    Do NOT use this tool to look up a collateral record by itself — use get_collateral_snapshot.

    Args:
        application_number: The loan application number (e.g. XYZ0000036910).
        authToken: Injected automatically by AuthTokenHook — do not supply this.
    """
    if not BASE_URL:
        return {"error": "LOS_API_BASE_URL is not set — check bootcamp.env"}
    if not authToken:
        return {"error": "No auth token — TENANT_TOKEN may be missing from .env"}

    # Matches: get_loan_pledges() in collateral_agent_src/src/service/crud/los_client.py
    url = (
        f"{BASE_URL}/collateral/pledges"
        f"?applicationNumber={quote(str(application_number), safe='')}"
        f"&loanType=new"
    )

    try:
        resp = requests.get(
            url,
            headers={"Authorization": authToken, "Accept": _HEADERS_ACCEPT},
            timeout=_TIMEOUT,
        )
        if resp.status_code == 200:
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
                        "ltv": p.get("proposedLtv"),
                    }
                    for p in pledges
                ],
            }
        return _friendly_error(resp.status_code, context=application_number)

    except requests.Timeout:
        return {"error": "Request timed out — the LOS API did not respond in 10 seconds"}
    except requests.ConnectionError:
        return {"error": "Cannot reach the LOS API — check VPN or network connection"}


# =============================================================================
# AGENT
# =============================================================================
def build_agent() -> Agent:
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )

    system_prompt = (Path(__file__).parent / "prompts" / "system_prompt.txt").read_text()

    return Agent(
        model=model,
        tools=[get_collateral_snapshot, get_loan_pledges],
        system_prompt=system_prompt,
        hooks=[AuthTokenHook()],
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "What collateral tools do you have?"
    build_agent()(
        question,
        invocation_state={"authToken": TENANT_TOKEN},
    )
