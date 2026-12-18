
"""Lab 2 + Lab 3 - Strands agent with a fake loan tool and a real LOS commitment tool."""

import os
import sys
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

# Reuse your Lab 1 cross-account session (participants/<YOUR_NAME>/day-1/lab1_model.py).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "day-1"))
from lab1_model import model_account_session  # noqa: E402

# AuthTokenHook lives in the shared package (read only; not pip-installed in the bootcamp venv).
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "shared" / "python" / "los_agents_common"))
from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402

# Lab 3b retrieval over participants/<ME>/docs/
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "day-2"))
import lab3b_retrieve  # noqa: E402


LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]


# TODO 1: List loans by status

@tool
def list_loans(status: str) -> list[dict]:
    """List the sample (demo) loans that have a given status.

    Returns loan_id (L-001 style), borrower, amount and status for every sample
    loan with that status. status must be "open" or "closed".

    Use this tool only when the user asks for sample loans by status. Do NOT use
    it to look up a commitment, a real LOS loan, or one loan by ID.
    """
    if status not in ("open", "closed"):
        return [{"error": "invalid status", "allowed": ["open", "closed"]}]

    return [
        loan for loan in LOANS
        if loan["status"] == status
    ]


# Lab 3: a read tool that calls a real LOS API

def friendly_error(status: int, record_id: str = "") -> str:
    """Turn an HTTP status into a message the model can act on."""
    if status == 401:
        return "Token expired or invalid - ask the user to sign in again."
    if status == 403:
        return "No permission to read this record."
    if status == 404:
        return f"unknown record: no commitment {record_id}"
    if status == 429 or status >= 500:
        return "LOS is busy or unavailable - try again shortly."
    return f"Unexpected LOS error (HTTP {status})."


@tool
def get_commitment(commitment_number: str, authToken: str = "") -> dict:
    """Retrieve the full details of one commitment (credit facility) from the LOS.

    Returns the commitment record: name, proposed amount, currency, dates, current
    stage, relationship manager and borrower information. On failure the result has
    an "error" key; report that message to the user.

    commitment_number is the commitment or record number the user gave, for
    example XYZ0001234 or one ending in COMM. Pass it exactly as given; do not
    reformat or guess it, and do not judge it by its format - the LOS decides
    whether it exists.

    Do NOT use it when the user says the ID is another kind: a loan application
    number, an entity, relationship or borrower ID, a bare internal numeric ID, or
    a sample loan ID (L-001 style). Then say it is not a commitment number and
    ask for the commitment number.

    authToken is filled in by the system. Always leave it empty.
    """
    token = (authToken or "").strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        return {"error": "Token expired or invalid - ask the user to sign in again."}

    number = (commitment_number or "").strip()
    if not number:
        return {"error": "Commitment number is required - ask the user for it."}

    base_url = os.environ["LOS_API_BASE_URL"].rstrip("/")
    url = f"{base_url}/loan/commitment/{quote(number, safe='')}"

    try:
        response = requests.get(
            url,
            headers={"Authorization": token, "Content-Type": "application/json"},
            timeout=10,
        )
    except requests.Timeout:
        return {"error": "LOS did not answer in time - try again shortly."}
    except requests.RequestException:
        return {"error": "Could not reach LOS - try again shortly."}

    if response.status_code != 200:
        return {"error": friendly_error(response.status_code, number)}

    try:
        data = response.json()
    except ValueError:
        return {"error": "LOS returned an unreadable response."}
    # LOS answers 200 with an empty body for an unknown commitment, not 404.
    if not data:
        return {"error": friendly_error(404, number)}
    return data


# Lab 3b Part B: retrieval as a tool

@tool
def search_docs(query: str, top_k: int = 3) -> dict:
    """Search the internal product and policy notes (commitments, term loans vs revolvers,
    grace period and late fees, debt structure and tranches).

    Returns up to top_k chunks, each with text, source file name and similarity score.

    Use this tool for general "how does it work" or policy questions. Do NOT use it to look
    up a specific commitment or loan record, and do NOT use it when the user gives no question.
    """
    try:
        results = lab3b_retrieve.search_docs(query, top_k_results=top_k)
    except Exception:  # noqa: BLE001 - tell the model, never show a stack trace
        return {"error": "Document search is unavailable right now - try again later."}
    if not results:
        return {"results": [], "message": "Nothing relevant found in the documents."}
    return {"results": results}


# TODO 3 and TODO 4: Build the agent

def build_agent() -> Agent:

    prompt_file = ( Path(__file__).parent / "prompts" / "system_prompt.txt")

    system_prompt = prompt_file.read_text(encoding="utf-8")

    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )

    agent = Agent(model=model,tools=[list_loans, get_commitment, search_docs],
        system_prompt=system_prompt,
        hooks=[AuthTokenHook()],
    )

    return agent


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    # The caller's token goes in invocation state; AuthTokenHook copies it into every tool call.
    build_agent()(question, invocation_state={"authToken": os.environ.get("TENANT_TOKEN", "")})
