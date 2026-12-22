"""Smoke tests - one per connection, against the REAL POC (Day 5). Read-only: nothing is written.

    pytest tests -q -m smoke -rs        # after a deploy; -rs prints why a test was skipped
    (plain `pytest tests -q` leaves these out - see pytest.ini - so they never block a deploy)

Each test skips (with the reason) when what it needs is missing, so `pytest tests -q` never fails offline:
- AWS SSO login (aws sso login --profile poc-agents)       -> agent -> model, gateway, runtime
- a fresh TENANT_TOKEN in the bootcamp .env                 -> tool -> LOS (200)
- the local MCP server (python mcp/server.py)                -> agent -> MCP (local)
- the deployed team-5-capstone stack                         -> agent -> gateway, client -> runtime

| Connection        | What the test proves                                                             |
|-------------------|----------------------------------------------------------------------------------|
| agent -> model    | The cross-account session works: one tiny Converse call through the guardrail returns text |
| tool -> LOS API   | A real read with a valid token returns the commitment; a bad token becomes "sign in again" |
| agent -> MCP      | The local server (and the deployed gateway) list exactly our 8 tools                  |
| client -> runtime | One invocation of the deployed agent streams thinking, chunk(s), done                 |
"""

import asyncio
import base64
import json
import os
import sys
import time
from pathlib import Path

import boto3
import pytest
from botocore.config import Config
from dotenv import dotenv_values, load_dotenv

CAPSTONE = Path(__file__).resolve().parents[1]
BOOTCAMP = next(p for p in CAPSTONE.parents if (p / "setup" / "check_setup.py").exists())
load_dotenv(CAPSTONE / "config.env")
load_dotenv(BOOTCAMP / "bootcamp.env")
sys.path.insert(0, str(CAPSTONE / "mcp"))
sys.path.insert(0, str(CAPSTONE / "ui"))

pytestmark = pytest.mark.smoke

REGION = os.environ.get("AWS_REGION", "us-east-1")
STACK = f"{os.environ.get('TEAM_PREFIX', 'team-5')}-capstone"
MCP_URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")
FAST = Config(connect_timeout=5, read_timeout=60, retries={"max_attempts": 1})
EXPECTED_TOOLS = {
    "token_check", "get_commitment", "get_commitment_loans", "get_commitment_borrowers",
    "get_commitment_debt_structure", "create_commitment", "update_commitment", "create_debt_class", "delete_debt_class",
}
_BOOT = dotenv_values(BOOTCAMP / ".env")
SMOKE_ID = os.environ.get("SMOKE_RECORD_ID") or _BOOT.get("SMOKE_RECORD_ID") or "XYZ0000044968COMM"


# ---------------------------------------------------------------- prerequisites (skip, never fail, when missing)

def _token() -> str:
    token = (_BOOT.get("TENANT_TOKEN") or "").strip().strip('"')
    return token[7:] if token.lower().startswith("bearer ") else token


def fresh_token() -> str:
    token = _token()
    try:
        exp = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))["exp"]
    except Exception:  # noqa: BLE001
        pytest.skip("no readable TENANT_TOKEN in .env")
    if exp - time.time() < 30:
        pytest.skip("TENANT_TOKEN in .env has expired - paste a fresh one")
    return token


def aws_session() -> boto3.Session:
    session = boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "poc-agents"), region_name=REGION)
    try:
        session.client("sts", config=FAST).get_caller_identity()
    except Exception as exc:  # noqa: BLE001 - expired SSO, no profile, no network
        pytest.skip(f"AWS login not available ({type(exc).__name__}) - run: aws sso login --profile poc-agents")
    return session


def stack_outputs(session: boto3.Session) -> dict:
    try:
        stack = session.client("cloudformation", config=FAST).describe_stacks(StackName=STACK)["Stacks"][0]
    except Exception:  # noqa: BLE001
        pytest.skip(f"stack {STACK} is not deployed yet")
    outputs = {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}
    if stack["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE") or "AgentRuntimeArn" not in outputs:
        pytest.skip(f"stack {STACK} is {stack['StackStatus']}, not deployed - fix and redeploy first")
    return outputs


# ---------------------------------------------------------------- 1. agent -> model

def test_smoke_agent_to_model_cross_account():
    session = aws_session()
    creds = session.client("sts", config=FAST).assume_role(
        RoleArn=os.environ["CROSS_ACCOUNT_ROLE"], RoleSessionName="team-5-smoke")["Credentials"]
    model = boto3.client("bedrock-runtime", region_name=REGION, config=FAST,
                         aws_access_key_id=creds["AccessKeyId"], aws_secret_access_key=creds["SecretAccessKey"],
                         aws_session_token=creds["SessionToken"])
    response = model.converse(
        modelId=os.environ["MODEL_ID"],
        messages=[{"role": "user", "content": [{"text": "Reply with exactly the word: pong"}]}],
        inferenceConfig={"maxTokens": 10},
        guardrailConfig={"guardrailIdentifier": os.environ["GUARDRAIL_ID"],
                         "guardrailVersion": os.environ["GUARDRAIL_VERSION"]},
    )
    assert response["stopReason"] in ("end_turn", "max_tokens"), response["stopReason"]   # not guardrail_intervened
    assert "pong" in response["output"]["message"]["content"][0]["text"].lower()


# ---------------------------------------------------------------- 2. tool -> LOS API

def test_smoke_tool_to_los_real_read():
    from tools import read_tools

    result = read_tools.get_commitment(SMOKE_ID, f"Bearer {fresh_token()}")
    assert "error" not in result, result.get("error")
    assert isinstance(result, dict) and len(result) > 1          # a real record, not an empty body


def test_smoke_tool_to_los_bad_token_is_a_clear_message():
    from tools import read_tools

    result = read_tools.get_commitment(SMOKE_ID, "Bearer not.a.valid-token")
    if "Could not reach LOS" in result.get("error", ""):
        pytest.skip("LOS not reachable from this network")
    assert result == {"error": "Token expired or invalid - ask the user to sign in again."}


# ---------------------------------------------------------------- 3. agent -> MCP / gateway

def test_smoke_agent_to_local_mcp_lists_our_tools():
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async def names():
        async with streamablehttp_client(MCP_URL) as (read, write, _):
            async with ClientSession(read, write) as client:
                init = await client.initialize()
                return init.serverInfo.name, {t.name for t in (await client.list_tools()).tools}

    try:
        server, found = asyncio.run(asyncio.wait_for(names(), timeout=10))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"local MCP server not running at {MCP_URL} ({type(exc).__name__}) - python mcp/server.py")
    if server != "team-5-commitments":
        pytest.skip(f"another MCP server ({server}) is on {MCP_URL} - stop it and start the capstone mcp/server.py")
    assert found == EXPECTED_TOOLS


def test_smoke_agent_to_deployed_gateway_lists_our_tools():
    session = aws_session()
    gateway_url = stack_outputs(session)["GatewayUrl"]
    pytest.importorskip("mcp_proxy_for_aws", reason="pip install mcp-proxy-for-aws==1.8.0 (the agent's SigV4 MCP client)")
    sys.path.insert(0, str(BOOTCAMP.parent / "shared" / "python" / "los_agents_common"))
    from los_agents_common.agentcore.mcp_tools import initialize_tools

    tools = initialize_tools(gateway_url=gateway_url, aws_region=REGION)
    assert {t.tool_name for t in tools} == EXPECTED_TOOLS        # target___ prefix stripped by initialize_tools


# ---------------------------------------------------------------- 4. client -> runtime

def test_smoke_client_to_runtime_streams_thinking_chunk_done():
    session = aws_session()
    stack_outputs(session)
    import agent_core as ui

    events = list(ui.deployed_events("What can you help me with?", ui.new_session_id()))
    types = [e["type"] for e in events]
    assert events[0]["type"] == "thinking"
    assert "error" not in types, [e for e in events if e["type"] == "error"]
    assert "chunk" in types and types[-1] == "done"
    assert "".join(e["content"] for e in events if e["type"] == "chunk").strip()
