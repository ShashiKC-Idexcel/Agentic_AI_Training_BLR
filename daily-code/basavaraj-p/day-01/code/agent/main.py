"""Lab 2 - first Strands agent, written by hand.

Run it from the agent folder:
    cd day-01/code/agent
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

# Reuse your Lab 1 cross-account session (lab1_model.py in the code folder).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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
    return [loan for loan in LOANS if loan["status"] == status]


# TODO 2: a @tool get_loan(loan_id: str) -> dict
#   Docstring: what it returns, the ID format (L-000), what it returns when not found.
#   Return {"error": "not found", "loan_id": loan_id} for unknown IDs - never invent data.
@tool
def get_loan(loan_id: str) -> dict:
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
    from strands import Agent
    from strands.models import BedrockModel

    session = model_account_session()
    model = BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=session, guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    agent = Agent(model=model, tools=[list_loans, get_loan], system_prompt=(Path(__file__).parent / "prompts" / "system_prompt.txt").read_text())

    return agent

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    build_agent()(question)
