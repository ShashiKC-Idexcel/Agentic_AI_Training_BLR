"""
Lab 5: Agent using MCP server tools
This agent connects to the MCP server and uses tools remotely.
"""
import sys
import os
from pathlib import Path

# Add parent directories to path
sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "day-1"))

from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient
from dotenv import load_dotenv

# Import from Lab 1 for session setup
from lab1_model import model_account_session

# Import AuthTokenHook from los_agents_common
from los_agents_common.agentcore.hooks import AuthTokenHook

# Load environment variables
load_dotenv(Path(__file__).parent.parent / '.env')
load_dotenv(Path(__file__).parent.parent.parent.parent.parent / 'bootcamp.env')

MODEL_ID = os.environ["MODEL_ID"]
GUARDRAIL = {
    "guardrailIdentifier": os.environ["GUARDRAIL_ID"],
    "guardrailVersion": os.environ["GUARDRAIL_VERSION"]
}


def main(query: str):
    """Run the agent with MCP tools."""
    
    # Get boto3 session with cross-account credentials
    session = model_account_session()
    
    # Create BedrockModel with guardrails
    model = BedrockModel(
        model_id=MODEL_ID,
        boto_session=session,
        guardrail_id=GUARDRAIL["guardrailIdentifier"],
        guardrail_version=GUARDRAIL["guardrailVersion"]
    )
    
    # Load system prompt
    system_prompt_path = Path(__file__).parent / "prompts" / "system_prompt_lab5.txt"
    system_prompt = system_prompt_path.read_text(encoding="utf-8")
    
    # Get tenant token from environment
    tenant_token = os.environ.get("TENANT_TOKEN")
    if not tenant_token:
        print("❌ ERROR: TENANT_TOKEN not found in environment")
        sys.exit(1)
    
    # Connect to MCP server and get tools
    client = MCPClient(lambda: streamablehttp_client("http://localhost:8000/mcp"))
    
    with client:
        # List available tools from the MCP server
        tools = client.list_tools_sync()
        print(f"🔧 Loaded {len(tools)} tools from MCP server")
        
        # Create agent with MCP tools
        # inject_snake_case=True ensures AuthTokenHook injects both authToken and auth_token
        agent = Agent(
            model=model,
            tools=tools,
            system_prompt=system_prompt,
            hooks=[AuthTokenHook(inject_snake_case=True)]
        )
        
        # Run the agent with the tenant token in invocation_state
        # AuthTokenHook will inject this into tool calls
        print(f"\n💬 Query: {query}\n")
        response = agent(query, invocation_state={"authToken": tenant_token})
        print(f"\n🤖 Response:\n{response}")
        
        return response


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python main_lab5.py '<your question>'")
        print("Example: python main_lab5.py 'Show me existing loan requests'")
        sys.exit(1)
    
    query = " ".join(sys.argv[1:])
    main(query)
