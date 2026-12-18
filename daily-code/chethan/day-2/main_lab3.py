"""Lab 3 - Agent with real LOS API tools.

Part A: list_loan_requests tool
Part B: get_loan_request tool

Run from agent directory:
    cd participants/chethan/agent
    python main_lab3.py "Show me the existing loan requests"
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
    """Convert HTTP status codes to model-friendly error messages.
    
    Based on practice ex07_errors_retries.py pattern.
    The model can act on friendly messages; it cannot act on stack traces.
    """
    if status_code == 401:
        return {
            "error": "authentication_failed",
            "message": "Your session has expired. Please sign in again.",
            "status": 401,
            "detail": detail
        }
    elif status_code == 404:
        return {
            "error": "not_found",
            "message": f"The requested resource was not found in the system. {detail}",
            "status": 404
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
            "message": f"The LOS API is experiencing issues (status {status_code}). Please try again later.",
            "status": status_code
        }
    elif status_code >= 400:
        return {
            "error": "api_error",
            "message": f"API returned error {status_code}. {detail}",
            "status": status_code
        }
    else:
        return {
            "error": "unknown_error",
            "message": f"Unexpected response status {status_code}",
            "status": status_code
        }


# ==================== PART A: First Tool ====================

@tool
def list_loan_requests(authToken: str = "") -> dict:
    """Get list of existing loan requests from the CYNC LOS API.
    
    Args:
        authToken: Authentication token (injected automatically by AuthTokenHook, never from model)
    
    Returns:
        Dictionary with list of loan requests or error information
    
    Use this when user asks to see loan requests, existing loans, or wants a list of loans.
    This tool shows all existing loan requests in the system.
    
    Security note: authToken is NEVER provided by the model - it is injected at runtime
    by the AuthTokenHook from invocation_state. The model should never see the token value.
    """
    # Build the API URL - endpoint from requirements
    url = f"{LOS_API_BASE_URL}/loan/v3/loanrequests?type=existing"
    
    # Set headers with the token (send bare JWT, not "Bearer <token>")
    headers = {
        "Authorization": authToken,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        
        # Handle specific HTTP errors with friendly messages
        if response.status_code == 401:
            return friendly_error(401)
        elif response.status_code == 404:
            return friendly_error(404, "The loan requests endpoint may not be available.")
        elif response.status_code >= 400:
            return friendly_error(response.status_code, response.text[:200] if response.text else "")
        
        # Success - return the loan data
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
            "message": "The request timed out after 10 seconds. The LOS API may be slow or unavailable. Please try again."
        }
    except requests.ConnectionError as e:
        return {
            "error": "connection_error",
            "message": f"Could not connect to LOS API at {LOS_API_BASE_URL}. The service may be down. Error: {str(e)[:100]}"
        }
    except requests.RequestException as e:
        return {
            "error": "network_error",
            "message": f"Network error occurred: {str(e)[:100]}"
        }
    except Exception as e:
        return {
            "error": "unexpected_error",
            "message": f"An unexpected error occurred: {str(e)[:100]}"
        }


# ==================== PART B: Second Tool ====================

@tool
def get_loan_request(loan_id: str, authToken: str = "") -> dict:
    """Get details of a specific loan request by its ID from the CYNC LOS API.
    
    Args:
        loan_id: The loan request identifier (numeric ID as string, e.g., "12345")
        authToken: Authentication token (injected automatically, never from model)
    
    Returns:
        Dictionary with loan request details or error information
    
    Use this when user asks about a SPECIFIC loan by its ID number.
    Do NOT use this to list multiple loans - use list_loan_requests for that.
    
    Security note: authToken parameter is automatically injected and should never be
    mentioned in responses or logged.
    """
    # Build the API URL for specific loan request
    # Pattern assumption: /loan/v3/loanrequests/{id}
    url = f"{LOS_API_BASE_URL}/loan/v3/loanrequests/{loan_id}"
    
    # Set headers with the token (bare JWT)
    headers = {
        "Authorization": authToken,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        
        # Handle specific HTTP errors
        if response.status_code == 401:
            return friendly_error(401)
        elif response.status_code == 404:
            return friendly_error(404, f"Loan request {loan_id} was not found in the system.")
        elif response.status_code >= 400:
            return friendly_error(response.status_code, response.text[:200] if response.text else "")
        
        # Success - return the loan data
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
            "message": f"Request for loan {loan_id} timed out after 10 seconds. Please try again."
        }
    except requests.ConnectionError as e:
        return {
            "error": "connection_error",
            "message": f"Could not connect to LOS API. Error: {str(e)[:100]}"
        }
    except requests.RequestException as e:
        return {
            "error": "network_error",
            "message": f"Network error while fetching loan {loan_id}: {str(e)[:100]}"
        }
    except Exception as e:
        return {
            "error": "unexpected_error",
            "message": f"Unexpected error for loan {loan_id}: {str(e)[:100]}"
        }


def build_agent() -> Agent:
    """Build agent with AuthTokenHook registered for secure token injection."""
    # Import the AuthTokenHook from los_agents_common
    from los_agents_common.agentcore.hooks import AuthTokenHook
    
    # Read system prompt
    system_prompt_path = Path(__file__).parent / "prompts" / "system_prompt_lab3.txt"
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
        tools=[list_loan_requests, get_loan_request],  # Part A and Part B tools
        system_prompt=system_prompt,
        hooks=[AuthTokenHook()]  # Injects authToken from invocation_state
    )
    
    return agent


if __name__ == "__main__":
    # Validate token exists
    if not TENANT_TOKEN:
        print("❌ ERROR: TENANT_TOKEN not set in .env file")
        print("Add the token to .env:")
        print("TENANT_TOKEN=eyJ...")
        sys.exit(1)
    
    # Validate base URL
    if not LOS_API_BASE_URL or LOS_API_BASE_URL == "":
        print("❌ ERROR: LOS_API_BASE_URL not set in bootcamp.env")
        sys.exit(1)
    
    # Get question from command line or use default
    question = " ".join(sys.argv[1:]) or "Show me the existing loan requests"
    print(f"\n🔍 Question: {question}\n")
    print(f"📡 API Base URL: {LOS_API_BASE_URL}")
    print(f"🔑 Token present: {'Yes' if TENANT_TOKEN else 'No'}\n")
    
    # Build agent
    agent = build_agent()
    
    # Invoke with token in invocation_state (this is what Lambda does in production)
    # The token is NEVER in the prompt - it's injected by AuthTokenHook
    result = agent(
        question,
        invocation_state={"authToken": TENANT_TOKEN}
    )
    
    print(f"\n💬 Answer: {result}\n")
