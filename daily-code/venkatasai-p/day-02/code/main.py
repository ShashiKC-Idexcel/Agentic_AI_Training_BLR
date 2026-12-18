"""Lab 2 - first Strands agent, written by hand.

Save as participants/venkatasai/agent/main.py, then from that folder:
    cd participants/venkatasai/agent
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

# Reuse the Lab 1 cross-account session — same pattern, same credentials
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "day-1"))
from lab1_model import model_account_session  # noqa: E402

# In-memory fake loan data — stands in for a real LOS API call
LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms",        "amount": 250000,  "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC",    "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail",      "amount": 480000,  "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics",   "amount": 750000,  "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000,  "status": "closed"},
]


# --- Tool 1 ---
# The @tool decorator does two things:
#   1. Builds the input schema from the type hints (status: str)
#   2. Builds the tool description from the docstring
# The model picks THIS tool when the user asks about MULTIPLE loans or counts.
@tool
def list_loans(status: str) -> list[dict]:
    """Return all loans with the given status.

    Use this tool when the user asks for multiple loans or a count.
    Allowed values for status: 'open' or 'closed'.
    Do NOT use this tool when the user gives a specific loan ID — use get_loan instead.
    """
    return [loan for loan in LOANS if loan["status"] == status]


# --- Tool 2 ---
# The model picks THIS tool when the user gives a specific loan ID (e.g. L-003).
# Returning a structured error dict (not raising an exception) lets the model
# handle "not found" gracefully and tell the user — without inventing data.
@tool
def get_loan(loan_id: str) -> dict:
    """Return one loan by its ID.

    Loan IDs follow the format L-000 (e.g. L-001, L-003).
    Returns the loan dict if found.
    Returns {"error": "not found", "loan_id": <id>} if the ID does not exist — never invent data.
    Use this tool when the user asks about a specific loan by ID.
    Do NOT use this tool for listing or counting — use list_loans instead.
    """
    for loan in LOANS:
        if loan["loan_id"] == loan_id:
            return loan
    # Structured error — the model sees this and tells the user clearly
    return {"error": "not found", "loan_id": loan_id}


def build_agent() -> Agent:
    """Wire together the model, tools, and system prompt into a Strands Agent.

    How it works:
    - BedrockModel connects to Claude Sonnet 4.6 via our cross-account session
    - We pass the guardrail (required by the model account's org policy)
    - We load the system prompt from the file next to this script
    - Agent takes the model + tools + system prompt and manages the loop for us
    """
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"],
    )

    # Load system prompt from the prompts/ folder next to this file
    system_prompt = (Path(__file__).parent / "prompts" / "system_prompt.txt").read_text()

    # Build and return the agent with both tools registered
    return Agent(
        model=model,
        tools=[list_loans, get_loan],
        system_prompt=system_prompt,
    )


if __name__ == "__main__":
    # Accept the question from the command line, default to a sample question
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    build_agent()(question)
