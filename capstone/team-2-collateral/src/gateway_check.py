"""Read-only gateway health check. Never calls a collateral tool."""
import argparse
import json

import boto3
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest


def list_tools(profile="poc-agents", region="us-east-1", stack="team-2-capstone"):
    session = boto3.Session(profile_name=profile, region_name=region)
    outputs = session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    url = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "GatewayUrl")
    credentials = session.get_credentials().get_frozen_credentials()
    with httpx.Client(timeout=90) as client:
        def send(method, params, request_id=None, session_id=None):
            payload = {"jsonrpc": "2.0", "method": method, "params": params}
            if request_id is not None:
                payload["id"] = request_id
            headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                       "MCP-Protocol-Version": "2025-03-26"}
            if session_id:
                headers["Mcp-Session-Id"] = session_id
            body = json.dumps(payload)
            request = AWSRequest(method="POST", url=url, data=body, headers=headers)
            SigV4Auth(credentials, "bedrock-agentcore", region).add_auth(request)
            response = client.post(url, content=body, headers=dict(request.headers))
            response.raise_for_status()
            return response

        def decode(response):
            try:
                payload = response.json()
            except ValueError:
                payload = next(json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:"))
            if "error" in payload:
                raise RuntimeError(payload["error"].get("message", "MCP error"))
            return payload.get("result", {})

        initialized = send("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                           "clientInfo": {"name": "team-2-health-check", "version": "1.0"}}, 1)
        decode(initialized)
        sid = initialized.headers.get("Mcp-Session-Id")
        send("notifications/initialized", {}, session_id=sid)
        tools = []
        cursor = None
        while True:
            result = decode(send("tools/list", {"cursor": cursor} if cursor else {}, 2, sid))
            tools.extend(result.get("tools", []))
            cursor = result.get("nextCursor")
            if not cursor:
                break
        if not tools:
            raise RuntimeError("Gateway returned no tools")
        return [tool["name"].split("___")[-1] for tool in tools]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="poc-agents")
    args = parser.parse_args()
    names = list_tools(profile=args.profile)
    print(f"Gateway connected: {len(names)} tools")
    print("\n".join(sorted(names)))
