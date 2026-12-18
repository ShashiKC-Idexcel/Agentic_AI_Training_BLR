"""Lab 2 + Lab 3 - Strands agent with fake loan tools (Day 1) and real LOS covenant tools (Day 2).

    cd participants/faizul/agent
    python main.py "Show me covenant 1027501"
"""

import os
import sys
from pathlib import Path

import requests
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

HERE = Path(__file__).resolve()
# Reuse the Lab 1 cross-account session (participants/faizul/day-1/lab1_model.py).
sys.path.insert(0, str(HERE.parents[1] / "day-1"))
# AuthTokenHook lives in the service repo's shared library (not pip-installed in the bootcamp venv).
sys.path.insert(0, str(HERE.parents[4] / "shared" / "python" / "los_agents_common"))
from lab1_model import model_account_session  # noqa: E402
from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402

PROMPT_FILE = HERE.parent / "prompts" / "system_prompt.txt"
COVENANT_API = os.environ.get("LOS_API_BASE_URL", "").rstrip("/") + "/covenant"
# Seconds to wait for LOS. Same default as the covenant MCP server (COVENANT_API_TIMEOUT_SECONDS=30).
TIMEOUT_SECONDS = float(os.environ.get("COVENANT_API_TIMEOUT_SECONDS", "30"))

# Fields the model needs to answer covenant questions; the full record has ~100 fields.
COVENANT_FIELDS = (
    "covenantId", "covenantUniqueId", "covenantName", "covenantStandardName", "covenantTypeName",
    "covenantSubTypeName", "covenantDescription", "covenantNotes", "entityId", "relationshipName",
    "relationshipManagerName", "statusDescription", "evaluationStatus", "frequencyValue",
    "initialEvaluationDate", "lastEvaluated", "nextEvaluationDate", "isActive",
)

# ---------------------------------------------------------------- Day 1 (Lab 2) fake loan tools
LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]


@tool
def list_loans(status: str) -> list[dict]:
    """List practice loans (IDs like L-001) filtered by status.

    Returns a list of loan records (loan_id, borrower, amount, status).

    Args:
        status: Either "open" or "closed".

    Do NOT use this to look up one loan by ID (use get_loan) or for covenants (use the covenant tools).
    """
    return [loan for loan in LOANS if loan["status"] == status.lower()]


@tool
def get_loan(loan_id: str) -> dict:
    """Get one practice loan by its ID.

    Returns the loan record (loan_id, borrower, amount, status). If the ID does not exist,
    returns {"error": "not found", "loan_id": <id>}.

    Args:
        loan_id: Practice loan ID in the format L-000, for example "L-003". Not a covenant ID.
    """
    for loan in LOANS:
        if loan["loan_id"] == loan_id:
            return loan
    return {"error": "not found", "loan_id": loan_id}


# ---------------------------------------------------------------- Day 2 (Lab 3) real LOS covenant tools
def friendly_error(status: int, record_id: str = "") -> str:
    """Turn an HTTP status from the LOS API into a message the model can act on."""
    if status == 401:
        return "Token expired or invalid - ask the user to sign in again."
    if status == 403:
        return "No permission to read this record (or the sign-in token is missing or expired)."
    if status == 404:
        return f"Not found: {record_id}"
    if status == 429 or status >= 500:
        return "LOS is busy or unavailable - try again shortly."
    return f"Unexpected LOS error (HTTP {status})."


def _headers(auth_token: str) -> dict:
    # The covenant service takes the bare JWT, so strip a "Bearer " prefix (same rule as the collateral MCP auth).
    raw = auth_token[len("Bearer "):] if auth_token.startswith("Bearer ") else auth_token
    return {"Authorization": raw.strip()}


def _get(path: str, auth_token: str, record_id: str, params: dict | None = None):
    """GET a covenant-service path. Returns (data, None) on success or (None, error_dict)."""
    if not auth_token:
        return None, {"error": "No sign-in token available - ask the user to sign in."}
    try:
        response = requests.get(f"{COVENANT_API}{path}", headers=_headers(auth_token),
                                params=params, timeout=TIMEOUT_SECONDS)
    except requests.Timeout:
        return None, {"error": f"LOS did not answer within {TIMEOUT_SECONDS:g} seconds - try again shortly."}
    except requests.RequestException:
        return None, {"error": "Could not reach LOS - try again shortly."}
    if response.status_code != 200:
        return None, {"error": friendly_error(response.status_code, record_id), "http_status": response.status_code}
    return response.json(), None


def _trim(record: dict) -> dict:
    return {k: record.get(k) for k in COVENANT_FIELDS if record.get(k) not in (None, "")}


@tool
def get_covenant(covenant_id: str, authToken: str = "") -> dict:
    """Get one covenant from LOS by its covenant ID.

    Returns the covenant's name, type, entity, status, evaluation dates and notes.
    If no covenant has that ID, returns {"error": "Not found: <id>"}.

    Args:
        covenant_id: The numeric covenant ID (e.g. "1027501") or the unique covenant ID ending in COV
            (e.g. "XYZ1027501COV"). Not an entity ID (ending in C) and not a loan ID.
        authToken: Supplied by the system. Never set this yourself.

    Do NOT use this to find covenants for an entity or relationship - use list_covenants_for_entity.
    """
    covenant_id = covenant_id.strip()
    data, error = _get(f"/covenants/{covenant_id}", authToken, covenant_id)
    if error:
        return error
    record = data[0] if isinstance(data, list) and data else data
    if not isinstance(record, dict) or not record:
        return {"error": f"Not found: {covenant_id}"}
    return _trim(record)


@tool
def list_covenants_for_entity(entity_id: str, authToken: str = "") -> dict:
    """List the covenants on one entity (borrower / relationship) in LOS.

    Returns {"entity_id": ..., "count": n, "covenants": [...]} with each covenant's ID, name, type,
    status and next evaluation date. If the entity has no covenants, count is 0.

    Args:
        entity_id: The entity ID, e.g. "XYZ0119427C". Not a covenant ID (those end in COV or are numeric).
        authToken: Supplied by the system. Never set this yourself.

    Do NOT use this to get one covenant's details - use get_covenant.
    """
    entity_id = entity_id.strip()
    data, error = _get("/covenants", authToken, entity_id, params={"entityId": entity_id})
    if error:
        return error
    rows = data if isinstance(data, list) else data.get("data", []) if isinstance(data, dict) else []
    keep = ("covenantId", "covenantUniqueId", "covenantName", "covenantStandardName", "covenantTypeName",
            "statusDescription", "nextEvaluationDate")
    covenants = [{k: r.get(k) for k in keep if r.get(k) not in (None, "")} for r in rows if isinstance(r, dict)]
    return {"entity_id": entity_id, "count": len(covenants), "covenants": covenants}


def build_agent() -> Agent:
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )
    return Agent(
        model=model,
        tools=[list_loans, get_loan, get_covenant, list_covenants_for_entity],
        system_prompt=PROMPT_FILE.read_text(),
        hooks=[AuthTokenHook()],   # copies authToken from invocation_state into every tool call, overwriting the model's
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    # Locally the caller's token comes from .env; in the runtime it comes from the request header.
    # It goes only into invocation_state - never into the prompt, a tool description or a log line.
    build_agent()(question, invocation_state={"authToken": os.environ.get("TENANT_TOKEN", "")})
