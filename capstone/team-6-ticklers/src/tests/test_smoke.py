"""Live POC connection smoke tests for team-6-capstone (Day 5).

Run against the real POC environment:
    RUN_SMOKE_TESTS=1 pytest tests/test_smoke.py -q
"""

import json
import os
import sys
import uuid
from pathlib import Path

import boto3
import httpx
import pytest
from dotenv import load_dotenv

STARTER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STARTER / "mcp"))

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_SMOKE_TESTS") != "1",
    reason="Set RUN_SMOKE_TESTS=1 to run live POC connection smoke tests",
)


@pytest.fixture(scope="module", autouse=True)
def _load_smoke_config():
    # The cync-agent-bootcamp folder if present; BOOTCAMP_ROOT overrides; otherwise this project's root.
    bootcamp = Path(os.environ["BOOTCAMP_ROOT"]) if os.environ.get("BOOTCAMP_ROOT") else next(
        (p for p in STARTER.parents if (p / "setup" / "check_setup.py").exists()), STARTER.parent
    )
    load_dotenv(bootcamp / ".env")
    load_dotenv(bootcamp / "bootcamp.env")
    load_dotenv(STARTER / "config.env", override=True)


def _los_covenant_url() -> str:
    from urllib.parse import urlparse

    p = urlparse(os.environ["LOS_API_BASE_URL"])
    return f"{p.scheme}://{p.netloc}/covenant"


def test_smoke_agent_to_model_cross_account():
    sts = boto3.client("sts", region_name=os.environ["AWS_REGION"])
    creds = sts.assume_role(
        RoleArn=os.environ["CROSS_ACCOUNT_ROLE"],
        RoleSessionName="team-6-smoke-test",
    )["Credentials"]
    br = boto3.client(
        "bedrock-runtime",
        region_name=os.environ["AWS_REGION"],
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
    )
    resp = br.converse(
        modelId=os.environ["MODEL_ID"],
        messages=[{"role": "user", "content": [{"text": "Reply with OK"}]}],
        guardrailConfig={
            "guardrailIdentifier": os.environ["GUARDRAIL_ID"],
            "guardrailVersion": os.environ["GUARDRAIL_VERSION"],
        },
        inferenceConfig={"maxTokens": 16},
    )
    text = resp["output"]["message"]["content"][0]["text"]
    assert text.strip()


def test_smoke_tool_to_los_api():
    token = os.environ.get("TENANT_TOKEN", "").removeprefix("Bearer ").strip()
    if not token:
        pytest.skip("TENANT_TOKEN not set")
    url = f"{_los_covenant_url()}/V2/ticklers"
    ok = httpx.post(
        url,
        headers={"Authorization": token, "Content-Type": "application/json"},
        json={"startRow": 0, "endRow": 1},
        timeout=30,
    )
    assert ok.status_code == 200

    from tools import read_tools

    bad = read_tools.get_tickler("1012501", auth_token="Bearer invalid-token")
    assert "error" in bad


def test_smoke_agent_to_mcp_gateway():
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest

    region = os.environ["AWS_REGION"]
    cfn = boto3.client("cloudformation", region_name=region)
    outputs = cfn.describe_stacks(StackName=f"{os.environ['TEAM_PREFIX']}-capstone")["Stacks"][0]["Outputs"]
    gw_url = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "GatewayUrl")

    body = json.dumps({"jsonrpc": "2.0", "id": "1", "method": "tools/list", "params": {}})
    aws_req = AWSRequest(
        method="POST",
        url=gw_url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
    )
    SigV4Auth(boto3.Session().get_credentials().get_frozen_credentials(), "bedrock-agentcore", region).add_auth(aws_req)

    resp = httpx.post(gw_url, content=body, headers=dict(aws_req.headers), timeout=30)
    assert resp.status_code == 200
    payload = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else json.loads(
        next(ln[5:] for ln in resp.text.splitlines() if ln.startswith("data:"))
    )
    names = {t["name"].split("___")[-1] for t in payload["result"]["tools"]}
    assert {"list_ticklers", "get_tickler", "create_tickler", "update_tickler"} <= names


def test_smoke_client_to_runtime_streams():
    token = os.environ.get("TENANT_TOKEN", "").removeprefix("Bearer ").strip()
    if not token:
        pytest.skip("TENANT_TOKEN not set")
    region = os.environ["AWS_REGION"]
    cfn = boto3.client("cloudformation", region_name=region)
    outputs = cfn.describe_stacks(StackName=f"{os.environ['TEAM_PREFIX']}-capstone")["Stacks"][0]["Outputs"]
    arn = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")

    session_id = f"{os.environ['TEAM_PREFIX']}-{uuid.uuid4()}"
    client = boto3.client("bedrock-agentcore", region_name=region)
    resp = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,
        qualifier="DEFAULT",
        payload=json.dumps({"prompt": "What tools do you have?", "authToken": token, "sessionId": session_id}).encode(),
    )
    kinds = []
    for line in resp["response"].iter_lines():
        text = line.decode("utf-8").strip().removeprefix("data:").strip()
        if text:
            kinds.append(json.loads(text).get("type"))
    assert kinds[:1] == ["thinking"]
    assert "chunk" in kinds
    assert kinds[-1:] == ["done"]
