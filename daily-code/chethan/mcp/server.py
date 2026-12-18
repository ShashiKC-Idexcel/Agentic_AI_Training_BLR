"""
Lab 5: FastMCP Server for Loan Request Tools
This server exposes list_loan_requests and get_loan_request tools via MCP.
"""
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

# Add parent directory to path to import agent code
sys.path.insert(0, str(Path(__file__).parent.parent))

from mcp.server.fastmcp import FastMCP
import httpx
from dotenv import load_dotenv

# Load environment variables
load_dotenv(Path(__file__).parent.parent / '.env')
load_dotenv(Path(__file__).parent.parent.parent.parent.parent / 'bootcamp.env')

# Initialize FastMCP server with stateless HTTP
mcp = FastMCP(
    name="Loan Request Tools Server",
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    instructions="Lab 5 MCP server exposing loan request tools.",
)

LOS_API_BASE_URL = os.getenv('LOS_API_BASE_URL', 'https://losdevapi.cyncsoftware.com')
TENANT_TOKEN = os.getenv('TENANT_TOKEN')


@mcp.tool()
def ping() -> str:
    """Health check. Returns 'pong' and the server time in UTC."""
    return f"pong {datetime.now(timezone.utc).isoformat(timespec='seconds')}"


@mcp.tool()
def describe_token(auth_token: str = "") -> dict:
    """Shows whether a tenant token reached this tool (never returns the token itself).

    Use it to check that your client or the gateway forwards the token.
    """
    token = auth_token.removeprefix("Bearer ").strip()
    return {"token_received": bool(token), "token_length": len(token)}


def friendly_error(status_code: int) -> str:
    """Convert HTTP status codes to model-friendly messages."""
    errors = {
        401: "Authentication failed. The token may be expired or invalid.",
        403: "Access forbidden. You don't have permission to access this resource.",
        404: "Resource not found. The loan ID may not exist.",
        500: "Server error. Please try again later.",
    }
    return errors.get(status_code, f"Request failed with status {status_code}")


@mcp.tool()
def list_loan_requests(auth_token: str = "") -> str:
    """
    List all existing loan requests in the system.
    
    Returns a list of loan requests with their IDs, borrower names, and status.
    Use this to discover available loans before fetching details.
    
    Args:
        auth_token: Authentication token (injected by AuthTokenHook)
    
    Returns:
        JSON string with list of loan requests or error message
    """
    # AuthTokenHook will inject the actual token
    token = auth_token or TENANT_TOKEN
    
    url = f"{LOS_API_BASE_URL}/loan/v3/loanrequests"
    headers = {"Authorization": token}
    params = {"type": "existing"}
    
    try:
        response = httpx.get(url, headers=headers, params=params, timeout=30.0)
        response.raise_for_status()
        return response.text
    except httpx.HTTPStatusError as e:
        return friendly_error(e.response.status_code)
    except Exception as e:
        return f"Error calling LOS API: {str(e)}"


@mcp.tool()
def get_loan_request(loan_id: str, auth_token: str = "") -> str:
    """
    Get detailed information about a specific loan request.
    
    Use this after list_loan_requests to fetch full details about a loan.
    
    Args:
        loan_id: The loan request ID (e.g., "1234567")
        auth_token: Authentication token (injected by AuthTokenHook)
    
    Returns:
        JSON string with loan details or error message
    """
    # AuthTokenHook will inject the actual token
    token = auth_token or TENANT_TOKEN
    
    url = f"{LOS_API_BASE_URL}/loan/v3/loanrequests/{loan_id}"
    headers = {"Authorization": token}
    
    try:
        response = httpx.get(url, headers=headers, timeout=30.0)
        response.raise_for_status()
        return response.text
    except httpx.HTTPStatusError as e:
        return friendly_error(e.response.status_code)
    except Exception as e:
        return f"Error calling LOS API: {str(e)}"


if __name__ == "__main__":
    # Run the MCP server with streamable HTTP transport
    mcp.run(transport="streamable-http")
