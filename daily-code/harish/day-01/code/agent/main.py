"""Lab 2 - first Strands agent, written by hand.

Save as participants/<YOUR_NAME>/agent/main.py, then from that folder:
    cd participants/<YOUR_NAME>/agent
    python main.py "Which loans are open?"
"""

import json
import os
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
import requests
from strands import Agent, tool
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient
from mcp.client.streamable_http import streamable_http_client

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

# Reuse your Lab 1 cross-account session (day-01/code/lab1_model.py).
sys.path.append(str(Path(__file__).resolve().parents[1]))
from lab1_model import model_account_session  # noqa: E402

# los_agents_common is not on PyPI; it comes from cync-los-ai-agents-service. Install it with
# `pip install -e <cync-los-ai-agents-service>/shared/python/los_agents_common`, or clone that repo
# next to this one so the fallback path below resolves.
try:
    from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402
except ImportError:
    sys.path.append(str(Path(__file__).resolve().parents[6] / "cync-los-ai-agents-service" / "shared" / "python" / "los_agents_common"))
    from los_agents_common.agentcore.hooks import AuthTokenHook  # noqa: E402

DOCS_DIR = Path(__file__).resolve().parents[3] / "day-02" / "code" / "docs"
_BEDROCK_RUNTIME = None
_DOC_INDEX: tuple[list[tuple[str, list[float]]], dict[str, str]] | None = None


def embed(text: str) -> list[float]:
    global _BEDROCK_RUNTIME
    if _BEDROCK_RUNTIME is None:
        _BEDROCK_RUNTIME = model_account_session().client("bedrock-runtime")
    body = json.dumps({"inputText": text})
    response = _BEDROCK_RUNTIME.invoke_model(
        modelId=os.environ["EMBED_MODEL_ID"],
        body=body,
        contentType="application/json",
        accept="application/json",
    )
    return json.loads(response["body"].read())["embedding"]


def chunk_text(text: str, max_chars: int = 1000) -> list[str]:
    """Split text into paragraph-aligned chunks of at most max_chars characters."""
    chunks: list[str] = []
    current = ""
    for para in (p.strip() for p in text.split("\n\n")):
        if not para:
            continue
        while len(para) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(para[:max_chars])
            para = para[max_chars:]
        if current and len(current) + 2 + len(para) > max_chars:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def rank_top_k(query_vec: list[float], items: list[tuple[str, list[float]]], k: int = 3,
               min_score: float = 0.0) -> list[tuple[float, str]]:
    """Return up to k (score, chunk) pairs with cosine similarity >= min_score, best first."""
    scored = [(_cosine(query_vec, vec), chunk) for chunk, vec in items]
    scored = [pair for pair in scored if pair[0] >= min_score]
    return sorted(scored, key=lambda pair: pair[0], reverse=True)[:k]


def _get_doc_index() -> tuple[list[tuple[str, list[float]]], dict[str, str]]:
    global _DOC_INDEX
    if _DOC_INDEX is None:
        items = []
        sources = {}
        for path in sorted(DOCS_DIR.glob("*.txt")):
            for chunk in chunk_text(path.read_text(), max_chars=1000):
                items.append((chunk, embed(chunk)))
                sources[chunk] = path.name
        _DOC_INDEX = (items, sources)
    return _DOC_INDEX


@tool
def search_docs(query: str, top_k: int = 3) -> list[dict]:
    """Search commercial lending policy and product notes by semantic similarity.

    Returns up to top_k matching excerpts with source filename, text, and similarity score.
    Use this for policy, grace period, covenant, collateral valuation, or loan product questions—not for looking up a specific loan ID.
    """
    items, sources = _get_doc_index()
    ranked = rank_top_k(embed(query), items, k=top_k, min_score=0.25)
    if not ranked:
        return [{"message": "No relevant policy or product documentation found."}]
    return [{"source": sources[chunk], "text": chunk, "score": round(score, 4)} for score, chunk in ranked]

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
    """Return the in-memory sample loans filtered by status.

    Allowed status values: "open" or "closed".
    When NOT to use it: do not use it for real LOS application numbers (e.g. XYZ0000043615)—use get_inprocess_loan or get_loan_snapshot instead.
    """
    if status == "open":
        return [x for x in LOANS if x["status"]=="open"]
    elif status == "closed":
        return [x for x in LOANS if x["status"]=="closed"]



# TODO 2: a @tool get_loan(loan_id: str) -> dict
#   Docstring: what it returns, the ID format (L-000), what it returns when not found.
#   Return {"error": "not found", "loan_id": loan_id} for unknown IDs - never invent data.
@tool
def get_loan(loan_id:str) -> dict:
    """Return the loan details for the given loan_id.

    ID format: L-000.
    Returns {"error": "not found", "loan_id": loan_id} if the loan is not found.
    """
    for x in LOANS:
        if x["loan_id"] == loan_id:
            return x
    return {"error": "not found", "loan_id": loan_id}


# TODO 3: write prompts/system_prompt.txt next to this file. Include at least:
#   - role and scope (read-only loan lookups)
#   - "Never guess an identifier; if none was given, ask."
#   - "Answer only from tool results."
def _los_get(url: str, auth_token: str, record_id: str) -> dict:
    try:
        response = requests.get(url, headers={"Authorization": auth_token}, timeout=10)
    except requests.Timeout:
        return {"error": "Request to LOS timed out - try again shortly."}
    except requests.RequestException as exc:
        return {"error": f"Could not reach LOS: {type(exc).__name__}"}

    if response.status_code == 401:
        return {"error": "Token expired or invalid - ask the user to sign in again."}
    if response.status_code == 403:
        return {"error": "No permission to read this record."}
    if response.status_code == 404:
        return {"error": f"Not found: {record_id}"}
    if response.status_code != 200:
        return {"error": f"Unexpected LOS error (HTTP {response.status_code})."}

    try:
        data = response.json()
    except ValueError:
        return {"error": "LOS returned a non-JSON response."}
    if not data:
        return {"error": f"Not found: {record_id}"}
    return data


@tool
def get_inprocess_loan(application_number: str, authToken: str = "") -> dict:
    """Look up a single loan request in LOS by its loan application number (e.g. XYZ0000043615).

    Returns the loan record JSON from LOS, or an error dict if not found or if the request fails.
    Do NOT call this tool if the user gave an entity/borrower ID (such as XYZ0096239C) instead of a loan application number, or if no ID was given.
    Do not supply authToken; it is injected automatically.
    """
    url = os.environ["LOS_API_BASE_URL"].rstrip("/") + f"/{application_number}"
    return _los_get(url, authToken, application_number)


@tool
def get_loan_snapshot(application_number: str, authToken: str = "") -> dict:
    """Look up workflow stages and tasks snapshot for a loan in LOS by its loan application number (e.g. XYZ0000043615).

    Use this when the user asks about stages, tasks, or workflow progress for a specific loan application number.
    Do NOT call this tool if the user gave an entity/borrower ID (such as XYZ0096239C) instead of a loan application number, or if no ID was given.
    Do not supply authToken; it is injected automatically.
    """
    url = os.environ["LOS_API_BASE_URL"].rstrip("/") + f"/snapshot/{application_number}"
    return _los_get(url, authToken, application_number)

def build_agent() -> Agent:
    # TODO 4: BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
    #                      guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    #         Agent(model=..., tools=[...], system_prompt=<contents of prompts/system_prompt.txt>)
    #BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
    #             guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    hooks = [AuthTokenHook()]
    _model = BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=model_account_session(),
                          guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])
    return Agent(model=_model,
          tools=[list_loans, get_inprocess_loan, get_loan_snapshot, search_docs],
          system_prompt=open(Path(__file__).resolve().parent / "prompts" / "system_prompt.txt").read(), hooks=hooks)


if __name__ == "__main__":
    #question = " ".join(sys.argv[1:]) or "get snapshot of this loan XYZ0000043615?"
    question = " ".join(sys.argv[1:]) or "summarize about collateral policy?"
    #build_agent()(question, invocation_state={"authToken": os.environ["TENANT_TOKEN"]})
    client = MCPClient(lambda: streamable_http_client("http://localhost:8000/mcp"))
    with client:
        tools = client.list_tools_sync() + [search_docs]
        agent = Agent(model=build_agent().model, tools=tools, system_prompt=open(Path(__file__).resolve().parent / "prompts" / "system_prompt.txt").read(), hooks=[AuthTokenHook(inject_snake_case=True)])
        print(agent(question, invocation_state={"authToken": os.environ["TENANT_TOKEN"]}))