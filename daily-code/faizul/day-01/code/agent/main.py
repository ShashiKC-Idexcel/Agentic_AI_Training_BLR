"""Lab 2 - first Strands agent, written by hand.

    cd participants/faizul/agent
    python main.py "Which loans are open?"
"""

import os
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "day-1"))
from lab1_model import model_account_session  # noqa: E402

LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]

PROMPT_FILE = Path(__file__).resolve().parent / "prompts" / "system_prompt.txt"


@tool
def list_loans(status: str) -> list[dict]:
    """List loans filtered by status.

    Returns a list of loan records (loan_id, borrower, amount, status).

    Args:
        status: Either "open" or "closed".

    Do NOT use this to look up one loan by ID; use get_loan for that.
    """
    return [loan for loan in LOANS if loan["status"] == status.lower()]


@tool
def get_loan(loan_id: str) -> dict:
    """Get the details of one loan by its ID.

    Returns the loan record (loan_id, borrower, amount, status). If the ID does not exist,
    returns {"error": "not found", "loan_id": <id>}.

    Args:
        loan_id: Loan ID in the format L-000, for example "L-003".
    """
    for loan in LOANS:
        if loan["loan_id"] == loan_id:
            return loan
    return {"error": "not found", "loan_id": loan_id}


def build_agent() -> Agent:
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )
    return Agent(model=model, tools=[list_loans, get_loan], system_prompt=PROMPT_FILE.read_text())


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    build_agent()(question)
