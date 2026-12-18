"""Lab 2 - first Strands agent, written by hand.

Save as participants/<YOUR_NAME>/agent/main.py, then from that folder:
	cd participants/<YOUR_NAME>/agent
	python main.py "Which loans are open?"
"""

import os
import sys
from pathlib import Path
import requests

from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

sys.path.append(str(Path(__file__).resolve().parents[4] / "shared" / "python" / "los_agents_common"))
from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402
 
 
load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

# Reuse your Lab 1 cross-account session (participants/<YOUR_NAME>/day-1/lab1_model.py).
sys.path.append( str(Path(__file__).resolve().parents[1] / "day-1"))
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
def list_loans(status:str) -> list[dict]:
	"""Return a list of loans filtered by status.

	Allowed status values: "open" / "closed".
	When NOT to use it: if you need details of a specific loan, use get_loan instead.
	"""
	if status == "open":
		return [x for x in LOANS if x["status"]=="open"]
	elif status == "closed":
		return [x for x in LOANS if x["status"]=="closed"]



# TODO 3: write prompts/system_prompt.txt next to this file. Include at least:
#   - role and scope (read-only loan lookups)
#   - "Never guess an identifier; if none was given, ask."
#   - "Answer only from tool results."


def build_agent() -> Agent:
	# TODO 4: BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
	#                      guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
	#         Agent(model=..., tools=[...], system_prompt=<contents of prompts/system_prompt.txt>)
	#BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
	#             guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
	return Agent(model=BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
							 guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"]),
		  tools=[list_loans, get_inprocess_loans],
		  hooks=[AuthTokenHook()],
		  system_prompt=open(Path(__file__).resolve().parent / "prompts" / "system_prompt.txt").read())




@tool
def get_inprocess_loans(loan_id: str, authToken: str = ""):   # Python
	"""Return the loan details for the given loan_id.

	ID format: L-000.
	Returns {"error": "not found", "loan_id": loan_id} if the loan is not found.
	"""
	# TODO 5: call get_loan(loan_id) and return its result.
	base = os.environ["LOS_API_BASE_URL"]
	url = f"{base}/{loan_id}"
	try:
		res = requests.get(url, headers={"Authorization": authToken}, timeout=10)
	except requests.RequestException as e:
		return {"error": f"could not reach the LOS API: {e}", "loan_id": loan_id}

	if res.status_code == 200:
		return res.json()
	if res.status_code == 404:
		return {"error": "not found", "loan_id": loan_id}
	if res.status_code in (401, 403):
		return {"error": "sign-in missing or expired", "loan_id": loan_id}
	return {"error": f"LOS API returned status {res.status_code}", "loan_id": loan_id}


from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.tools.mcp import MCPClient

client = MCPClient(lambda: streamablehttp_client("http://localhost:8000/mcp"))
with client:
	tools = client.list_tools_sync()
	#agent = Agent(model=model, tools=tools, hooks=[AuthTokenHook(inject_snake_case=True)])
	eee=Agent(model=BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
							 guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"]),
	system_prompt=open(Path(__file__).resolve().parent / "prompts" / "system_prompt.txt").read())
	print(eee(question, authToken=os.environ["TENANT_TOKEN"]))
	
if __name__ == "__main__":
	question = " ".join(sys.argv[1:]) or "Which loans are open?"
	build_agent()(question, authToken=os.environ["TENANT_TOKEN"])
