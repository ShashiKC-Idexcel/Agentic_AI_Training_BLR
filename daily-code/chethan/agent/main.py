"""Lab 2 - first Strands agent, written by hand.

Save as participants/<YOUR_NAME>/agent/main.py, then from that folder:
    cd participants/<YOUR_NAME>/agent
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

# Reuse your Lab 1 cross-account session (participants/<YOUR_NAME>/day-1/lab1_model.py).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "day-1"))
from lab1_model import model_account_session  # noqa: E402

LOANS = [
    {"loan_id": "L-001", "borrower": "Acme Farms", "amount": 250000, "status": "open"},
    {"loan_id": "L-002", "borrower": "Blue River LLC", "amount": 1200000, "status": "closed"},
    {"loan_id": "L-003", "borrower": "Cedar Retail", "amount": 480000, "status": "open"},
    {"loan_id": "L-004", "borrower": "Delta Logistics", "amount": 750000, "status": "open"},
    {"loan_id": "L-005", "borrower": "Evergreen Clinics", "amount": 300000, "status": "closed"},
]


# TODO 1: a @tool list_loans(status: str) -> list[dict]
#   Docstring: what it returns, allowed status values ("open" / "closed"), when NOT to use it.
@tool
def list_loans(status: str) -> list[dict]:
    """Return a list of loans filtered by status.
    
    Args:
        status: Must be exactly "open" or "closed" (case-sensitive).
    
    Returns:
        List of loan dictionaries matching the status.
    
    Use this when the user asks about multiple loans or wants to see all loans with a certain status.
    Do NOT use this when the user asks about a specific loan by ID - use get_loan instead.
    """
    return [loan for loan in LOANS if loan["status"] == status]


# TODO 2: a @tool get_loan(loan_id: str) -> dict
#   Docstring: what it returns, the ID format (L-000), what it returns when not found.
#   Return {"error": "not found", "loan_id": loan_id} for unknown IDs - never invent data.
@tool
def get_loan(loan_id: str) -> dict:
    """Return one loan by its loan ID.
    
    Args:
        loan_id: The loan identifier in format L-XXX (e.g., L-001, L-003).
    
    Returns:
        A single loan dictionary if found, or {"error": "not found", "loan_id": <id>} if not found.
    
    Use this when the user asks about a specific loan by its ID.
    Do NOT use this to list multiple loans - use list_loans instead.
    Never invent or guess loan data - always return the error object for unknown IDs.
    """
    for loan in LOANS:
        if loan["loan_id"] == loan_id:
            return loan
    return {"error": "not found", "loan_id": loan_id}


# TODO 3: write prompts/system_prompt.txt next to this file. Include at least:
#   - role and scope (read-only loan lookups)
#   - "Never guess an identifier; if none was given, ask."
#   - "Answer only from tool results."


def build_agent() -> Agent:
    # TODO 4: BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
    #                      guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    #         Agent(model=..., tools=[...], system_prompt=<contents of prompts/system_prompt.txt>)
    
    # Read system prompt
    system_prompt_path = Path(__file__).parent / "prompts" / "system_prompt.txt"
    system_prompt = system_prompt_path.read_text()
    
    # Build Bedrock model with cross-account session
    model = BedrockModel(
        model_id=os.environ["MODEL_ID"],
        boto_session=model_account_session(),
        guardrail_id=os.environ["GUARDRAIL_ID"],
        guardrail_version=os.environ["GUARDRAIL_VERSION"]
    )
    
    # Build agent with tools
    agent = Agent(
        model=model,
        tools=[list_loans, get_loan],
        system_prompt=system_prompt
    )
    
    return agent


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    print(f"\n🔍 Question: {question}\n")
    result = build_agent()(question)
    print(f"\n💬 Answer: {result}\n")
