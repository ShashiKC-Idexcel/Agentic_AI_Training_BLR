"""Lab 2 - first Strands agent with two tools over an in-memory loan list.

    cd daily-code/abhishek/day-01/code/agent
    python main.py "Which loans are open?"
    python main.py "Show me loan L-003"
    python main.py "What is the amount for loan L-002?"
"""

import os
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab1_model import model_account_session  # noqa: E402

LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]


@tool
def list_loans(status: str) -> list:
    """Return all loans matching the given status from the in-memory loan list.

    Use this tool when the user asks to list or filter loans by status.
    Allowed values for status: 'open' or 'closed'.
    Do NOT use this tool to look up a specific loan by ID - use get_loan for that.
    """
    return [l for l in LOANS if l["status"] == status]


@tool
def get_loan(loan_id: str) -> dict:
    """Return a single loan record by its loan ID.

    Use this tool when the user asks about a specific loan by ID.
    Loan IDs follow the format L-000 (e.g. L-001, L-003).
    Returns {"error": "not found", "loan_id": loan_id} for unknown IDs - never invent data.
    Do NOT use this tool to list multiple loans - use list_loans for that.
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
    system_prompt = (Path(__file__).parent / "prompts" / "system_prompt.txt").read_text()
    return Agent(
        model=model,
        tools=[list_loans, get_loan],
        system_prompt=system_prompt,
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    build_agent()(question)
