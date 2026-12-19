"""Lab 2 + Lab 3 - a Strands agent with sample-loan tools and a real LOS relationship lookup.

    python main.py "Which loans are open?"
    python main.py "Show me relationship <ID>"

The tenant token comes from invocation_state through AuthTokenHook, never from the model.
"""

import os
import sys
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel
from los_agents_common.agentcore.hooks import AuthTokenHook

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

# Reuse your Lab 1 cross-account session (day-1/lab1_model.py).
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day-1"))                                # bootcamp folder layout
sys.path.insert(0, str(HERE.parents[2] / "day-01" / "code" / "day-1"))        # this repo layout
from lab1_model import GUARDRAIL, model_account_session  # noqa: E402

PROMPT_PATH = HERE / "prompts" / "system_prompt.txt"
TIMEOUT_SECONDS = 10

LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]


def friendly_error(status: int, record_id: str = "") -> str:
    """Turn an HTTP status into a message the model can act on."""
    if status == 401:
        return "Token expired or invalid - ask the user to sign in again."
    if status == 403:
        return "No permission to read this record."
    if status == 404:
        return f"Not found: {record_id}"
    if status == 429 or status >= 500:
        return "LOS is busy or unavailable - try again shortly."
    return f"Unexpected LOS error (HTTP {status})."


@tool
def list_loan(status: str) -> list[dict]:
    """List the sample (demo) loans that have a given status.

    Returns loan_id (L-001 style), borrower, amount and status for every sample loan
    with that status. status must be "open" or "closed".

    Use this tool when the user wants sample loans by status. Do NOT use it for details
    about one specific loan ID, or to look up a real LOS record.
    """
    if status not in ("open", "closed"):
        return [{"error": "Invalid status. Use open or closed."}]
    return [loan for loan in LOANS if loan["status"] == status]


@tool
def get_loan(loan_id: str) -> dict:
    """Return the details of one sample loan.

    The ID format is L-001, L-002, and so on. Returns {"error": "not found", "loan_id": ...}
    for an unknown ID. Never invent loan data.
    """
    for loan in LOANS:
        if loan["loan_id"] == loan_id:
            return loan
    return {"error": "not found", "loan_id": loan_id}


@tool
def get_relationship(relationship_id: str, authToken: str = "") -> dict:
    """Fetch relationship details from the LOS API for one relationship ID.

    Returns the LOS record as JSON. On failure the result has an "error" key; report
    that message to the user. If LOS has no data for the ID, say it was not found.

    authToken is filled in by the system. Always leave it empty.
    """
    token = (authToken or "").strip().removeprefix("Bearer ").strip()
    if not token:
        return {"error": "Token expired or invalid - ask the user to sign in again."}

    rid = (relationship_id or "").strip()
    if not rid:
        return {"error": "Relationship ID is required - ask the user for it."}

    url = f"{os.environ['LOS_API_BASE_URL'].rstrip('/')}/{quote(rid, safe='')}"
    try:
        response = requests.get(url, headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except requests.Timeout:
        return {"error": "LOS did not answer in time - try again shortly."}
    except requests.RequestException:
        return {"error": "Could not reach LOS - try again shortly."}

    if response.status_code != 200:
        return {"error": friendly_error(response.status_code, rid)}
    try:
        data = response.json()
    except ValueError:
        return {"error": "LOS returned an unreadable response."}
    # LOS answers 200 with an empty body for an unknown record, not 404.
    return data or {"error": friendly_error(404, rid)}


def build_agent() -> Agent:
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=GUARDRAIL["guardrailIdentifier"],
        guardrail_version=GUARDRAIL["guardrailVersion"],
    )
    return Agent(
        model=model,
        tools=[get_relationship, get_loan, list_loan],
        system_prompt=PROMPT_PATH.read_text(encoding="utf-8"),
        hooks=[AuthTokenHook()],
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    build_agent()(question, invocation_state={"authToken": os.environ.get("TENANT_TOKEN", "")})
