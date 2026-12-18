"""Lab 2 - first Strands agent, written by hand.

Save as participants/<YOUR_NAME>/agent/main.py, then from that folder:
    cd participants/<YOUR_NAME>/agent
    python main.py "Which loans are open?"
"""

import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel
from los_agents_common.agentcore.hooks import AuthTokenHook
from los_agents_common.util.logger_util import configure_logger

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

# Reuse your Lab 1 cross-account session (participants/<YOUR_NAME>/day-1/lab1_model.py).
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "day-01" / "code"))  # your Lab 1 file
from lab1_model import model_account_session  # noqa: E402

LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]

logger = configure_logger("agent")

LOS_API_BASE_URL = os.environ.get("LOS_API_BASE_URL", "https://losdevapi.cyncsoftware.com")
GENERIC_ERROR = "An error occurred"
_MISSING_AUTH = "Missing auth token"

# TODO 1: a @tool list_loans(status: str) -> list[dict]
#   Docstring: what it returns, allowed status values ("open" / "closed"), when NOT to use it.
@tool
def list_loans(status: str) -> list[dict]:
    """List sample loans (loan_id like "L-001", borrower, amount, status) filtered by status.

    Args:
        status: Exactly "open" or "closed". Any other value returns an error listing the allowed values.

    Use for "which loans are open / closed" questions.
    Do NOT use to fetch the details of one loan. The "L-###" IDs returned here are not LOS loan request
    IDs, so do not pass them to get_loan.
    """
    normalized = status.strip().lower()
    if normalized not in {"open", "closed"}:
        return [{"error": "invalid status", "allowed": ["open", "closed"]}]
    return [loan for loan in LOANS if loan["status"] == normalized]

# # TODO 2: a @tool get_loan(loan_id: str) -> dict
# #   Docstring: what it returns, the ID format (L-000), what it returns when not found.
# #   Return {"error": "not found", "loan_id": loan_id} for unknown IDs - never invent data.
# @tool
# def get_loan(loan_id: str) -> dict:
#     target = loan_id.strip().upper()
#     for loan in LOANS:
#         if loan["loan_id"] == target:
#             return loan
#     return {"error": "not found", "loan_id": loan_id}
#
# # TODO 3: write prompts/system_prompt.txt next to this file. Include at least:
# #   - role and scope (read-only loan lookups)
# #   - "Never guess an identifier; if none was given, ask."
# #   - "Answer only from tool results."

@tool
def get_loan(loan_id: str = "", authToken: str = "") -> dict:  # NOSONAR - authToken must match the AuthTokenHook key
    """Fetch one loan request from the LOS by its ID.

    Returns {"ok": True, "data": <LOS response>} on success, or
    {"ok": False, "error": ..., "error_kind": "auth" | "not_found" | "http" | "network"} on failure.

    Args:
        loan_id: The loan request ID exactly as the user gave it, e.g. "XYZ0000044800" or "44800".
            Do not change, shorten or guess it. If the user gave no ID, ask for it.
        authToken: Auto-injected by AuthTokenHook. The model must NOT supply this.

    Use for "find / show loan <id>" questions.
    Do NOT use to list or count loans.
    Do NOT use for other identifiers (entity, borrower or customer IDs, borrower names, or "L-###" IDs from
    list_loans). If the user gives one of those, say it is not a loan request ID and ask for the loan ID.
    """
    logger.info("[tool] get_loan called auth_token_present=%s", bool(authToken))
    if not authToken:
        logger.warning("get_loan called without authToken - returning empty")
        return {"ok": False, "error": _MISSING_AUTH, "error_kind": "auth"}

    requested = str(loan_id).strip()
    if not requested:
        return {"ok": False, "error": "No loan ID given", "error_kind": "http"}

    candidates = [requested]
    # IDs like "XYZ0000044800" are realm prefix + zero-padded number; if the LOS does not know the full
    # string, retry once with the plain number (44800).
    match = re.fullmatch(r"[A-Za-z]{3}0+(\d+)", requested)
    if match and match.group(1) != requested:
        candidates.append(match.group(1))

    for candidate in candidates:
        try:
            resp = requests.get(
                f"{LOS_API_BASE_URL}/loan/v2/loanrequests/{quote(candidate, safe='')}",
                headers={"Authorization": authToken},
                timeout=30,
            )
        except requests.RequestException as exc:
            logger.error("get_loan network error: %s", exc)
            return {"ok": False, "error": GENERIC_ERROR, "error_kind": "network"}

        if resp.status_code in (401, 403):
            return {"ok": False, "error": "Auth token rejected or expired", "error_kind": "auth"}
        if resp.status_code in (400, 404):
            logger.info("get_loan: LOS returned %s for id=%s", resp.status_code, candidate)
            continue
        if not resp.ok:
            logger.error("get_loan HTTP %s", resp.status_code)
            return {"ok": False, "error": GENERIC_ERROR, "error_kind": "http", "status": resp.status_code}
        return {"ok": True, "data": resp.json()}

    return {"ok": False, "error": f"Not found: no loan request {requested}", "error_kind": "not_found"}


def build_agent() -> Agent:
    # TODO 4: BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
    #                      guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    #         Agent(model=..., tools=[...], system_prompt=<contents of prompts/system_prompt.txt>)
    prompt_path = Path(__file__).resolve().parent / "prompts" / "system_prompt.txt"
    system_prompt = prompt_path.read_text(encoding="utf-8")

    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )

    return Agent(
        model=model,
        tools=[list_loans, get_loan],
        system_prompt=system_prompt,
        hooks=[AuthTokenHook()],
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    build_agent()(question, invocation_state={"authToken": os.environ.get("TENANT_TOKEN", "")})