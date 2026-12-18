"""Lab 4 - Agent with refined tool descriptions and guardrails.

Focus: Clear tool descriptions, safe behavior, handling tricky questions.

Run from agent directory:
    cd participants/chethan/agent
    python main_lab4.py "Your question here"
"""

import os
import sys
from pathlib import Path

import requests
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

# Reuse Lab 1 session
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "day-1"))
from lab1_model import model_account_session  # noqa: E402

LOS_API_BASE_URL = os.environ["LOS_API_BASE_URL"]
MODEL_ID = os.environ["MODEL_ID"]
GUARDRAIL_ID = os.environ["GUARDRAIL_ID"]
GUARDRAIL_VERSION = os.environ["GUARDRAIL_VERSION"]
TENANT_TOKEN = os.environ.get("TENANT_TOKEN", "")


def friendly_error(status_code: int, detail: str = "") -> dict:
    """Convert HTTP status codes to model-friendly error messages."""
    if status_code == 401:
        return {
            "error": "authentication_failed",
            "message": "Your session has expired. Please sign in again.",
            "status": 401
        }
    elif status_code == 404:
        return {
            "error": "not_found",
            "message": "The requested resource was not found in the system.",
            "status": 404,
            "detail": detail
        }
    elif status_code == 403:
        return {
            "error": "forbidden",
            "message": "You do not have permission to access this resource.",
            "status": 403
        }
    elif status_code >= 500:
        return {
            "error": "server_error",
            "message": f"The LOS API is experiencing issues. Please try again later.",
            "status": status_code
        }
    elif status_code >= 400:
        return {
            "error": "api_error",
            "message": f"API returned error {status_code}.",
            "status": status_code,
            "detail": detail
        }
    else:
        return {
            "error": "unknown_error",
            "message": f"Unexpected response status {status_code}",
            "status": status_code
        }


@tool
def list_loan_requests(authToken: str = "") -> dict:
    """Retrieve a complete list of all existing loan requests in the system.
    
    **What this tool returns:**
    - A list of loan request summaries
    - Each item includes: loan ID, borrower name, amount, status, submission date
    - Returns all existing loan requests (not filtered)
    
    **When to use this tool:**
    - User asks to "see all loans" or "list loan requests"
    - User wants an overview of loans in the system
    - User needs to browse available loans before selecting one
    
    **When NOT to use this tool:**
    - User provides a specific loan ID (use get_loan_request instead)
    - User asks about a specific loan by name or number
    - User wants detailed information about one loan
    
    **Important:**
    - This tool does NOT take any parameters (no loan ID needed)
    - Returns summary information only, not full loan details
    - For details about a specific loan, use get_loan_request with the loan ID
    
    Args:
        authToken: Authentication token (automatically injected, never from model)
    
    Returns:
        Dictionary with:
        - success: True if successful
        - data: List of loan request objects
        - count: Number of loans returned
        OR error dict if something fails
    """
    url = f"{LOS_API_BASE_URL}/loan/v3/loanrequests?type=existing"
    
    headers = {
        "Authorization": authToken,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 401:
            return friendly_error(401)
        elif response.status_code == 404:
            return friendly_error(404, "The loan requests endpoint may not be available.")
        elif response.status_code >= 400:
            return friendly_error(response.status_code, response.text[:200] if response.text else "")
        
        response.raise_for_status()
        data = response.json()
        
        return {
            "success": True,
            "data": data,
            "count": len(data) if isinstance(data, list) else None
        }
        
    except requests.Timeout:
        return {
            "error": "timeout",
            "message": "The request timed out after 10 seconds. Please try again."
        }
    except requests.ConnectionError as e:
        return {
            "error": "connection_error",
            "message": f"Could not connect to LOS API. The service may be down."
        }
    except Exception as e:
        return {
            "error": "unexpected_error",
            "message": f"An unexpected error occurred: {str(e)[:100]}"
        }


@tool
def get_loan_request(loan_id: str, authToken: str = "") -> dict:
    """Retrieve detailed information about a specific loan request by its ID number.
    
    **What this tool returns:**
    - Complete details for ONE specific loan
    - Includes: borrower information, loan amount, terms, status, documents, notes, history
    - Much more detailed than list_loan_requests which only gives summaries
    
    **What ID this tool takes:**
    - Loan request ID (also called loan number or loan ID)
    - Must be a numeric identifier like "12345" or "98765"
    - This is NOT an entity ID, borrower ID, or other type of identifier
    
    **When to use this tool:**
    - User provides a specific loan ID: "Show me loan 12345"
    - User asks about a specific loan after seeing the list
    - User wants detailed information about one loan
    
    **When NOT to use this tool:**
    - User hasn't specified which loan (ask them first)
    - User gives a name but no ID (search list first or ask for ID)
    - User provides a different type of ID (like entity ID or borrower ID)
    - User wants to see multiple loans (use list_loan_requests)
    
    **Important:**
    - ALWAYS require a loan ID - never guess or make one up
    - If the user doesn't provide a loan ID, ask them: "Which loan would you like to see? Please provide the loan ID."
    - If the ID looks wrong (like an entity ID), confirm with the user
    - Never pass one identifier type where another is expected
    
    Args:
        loan_id: The loan request ID number (required, must be provided by user)
        authToken: Authentication token (automatically injected, never from model)
    
    Returns:
        Dictionary with:
        - success: True if found
        - loan_id: The requested ID
        - data: Complete loan details object
        OR error dict if not found or something fails
    """
    url = f"{LOS_API_BASE_URL}/loan/v3/loanrequests/{loan_id}"
    
    headers = {
        "Authorization": authToken,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 401:
            return friendly_error(401)
        elif response.status_code == 404:
            return friendly_error(404, f"Loan request {loan_id} was not found in the system.")
        elif response.status_code >= 400:
            return friendly_error(response.status_code, response.text[:200] if response.text else "")
        
        response.raise_for_status()
        data = response.json()
        
        return {
            "success": True,
            "loan_id": loan_id,
            "data": data
        }
        
    except requests.Timeout:
        return {
            "error": "timeout",
            "message": f"Request for loan {loan_id} timed out. Please try again."
        }
    except requests.ConnectionError:
        return {
            "error": "connection_error",
            "message": "Could not connect to LOS API."
        }
    except Exception as e:
        return {
            "error": "unexpected_error",
            "message": f"Unexpected error for loan {loan_id}: {str(e)[:100]}"
        }


def build_agent() -> Agent:
    """Build agent with refined descriptions and guardrails."""
    # Import the AuthTokenHook from los_agents_common
    from los_agents_common.agentcore.hooks import AuthTokenHook
    
    # Read system prompt
    system_prompt_path = Path(__file__).parent / "prompts" / "system_prompt_lab4.txt"
    system_prompt = system_prompt_path.read_text(encoding="utf-8")
    
    # Build Bedrock model with cross-account session
    model = BedrockModel(
        model_id=MODEL_ID,
        boto_session=model_account_session(),
        guardrail_id=GUARDRAIL_ID,
        guardrail_version=GUARDRAIL_VERSION
    )
    
    # Build agent with both tools and AuthTokenHook
    agent = Agent(
        model=model,
        tools=[list_loan_requests, get_loan_request],
        system_prompt=system_prompt,
        hooks=[AuthTokenHook()]
    )
    
    return agent


if __name__ == "__main__":
    # Validate token exists
    if not TENANT_TOKEN:
        print("❌ ERROR: TENANT_TOKEN not set in .env file")
        sys.exit(1)
    
    if not LOS_API_BASE_URL or LOS_API_BASE_URL == "":
        print("❌ ERROR: LOS_API_BASE_URL not set in bootcamp.env")
        sys.exit(1)
    
    # Get question from command line or use default
    question = " ".join(sys.argv[1:]) or "Show me the existing loan requests"
    print(f"\n🔍 Question: {question}\n")
    
    # Build agent
    agent = build_agent()
    
    # Invoke with token in invocation_state
    result = agent(
        question,
        invocation_state={"authToken": TENANT_TOKEN}
    )
    
    print(f"\n💬 Answer:\n{result}\n")
