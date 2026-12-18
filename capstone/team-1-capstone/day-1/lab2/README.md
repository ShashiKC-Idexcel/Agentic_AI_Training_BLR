# Lab 2 - First agent, by hand - 60 min

**Claude Code: 🚫 Off.** A Strands agent is about 30 lines. Writing it yourself once is how you'll be able to review
what Claude Code writes for you later in the week.

**Goal:** a small Strands agent with **two tools** over an in-memory list of fake loans, using the Lab 1
cross-account session. Then see how the tool **description** steers the model.

## Steps

1. Create `participants/<YOUR_NAME>/agent/main.py` from the [starter code](#starter-code) below.
2. Fill in the TODOs: the two tools, the system prompt file, the agent. Hints in [hints.md](hints.md).
3. Run each question in [sample_questions.md](sample_questions.md). Record which tool was called (Strands prints tool use).
4. **Experiment:** change `get_loan`'s docstring to just `"Gets data."` Predict what changes, re-run questions 2-3, record it. Restore.
5. **Experiment:** remove the "never guess an identifier" rule from the prompt. Re-run question 5. Restore.

## Done when

- [ ] 5/5 sample questions answered with the right tool
- [ ] Results of both experiments recorded
- [ ] Checkpoint answered

## Checkpoint (in `participants/<YOUR_NAME>/notes/day-1.md`, no Claude Code)

1. Where does Strands get each tool's name, description and input schema from?
2. What happened in experiment 4, and why?
3. Walk through the agent loop for question 1: what did the model send, what did your code run, what went back?

## Starter code

Save as `participants/<YOUR_NAME>/agent/main.py` and fill in the TODOs.

```python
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


# TODO 2: a @tool get_loan(loan_id: str) -> dict
#   Docstring: what it returns, the ID format (L-000), what it returns when not found.
#   Return {"error": "not found", "loan_id": loan_id} for unknown IDs - never invent data.


# TODO 3: write prompts/system_prompt.txt next to this file. Include at least:
#   - role and scope (read-only loan lookups)
#   - "Never guess an identifier; if none was given, ask."
#   - "Answer only from tool results."


def build_agent() -> Agent:
    # TODO 4: BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
    #                      guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    #         Agent(model=..., tools=[...], system_prompt=<contents of prompts/system_prompt.txt>)
    raise NotImplementedError


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which loans are open?"
    build_agent()(question)
```
