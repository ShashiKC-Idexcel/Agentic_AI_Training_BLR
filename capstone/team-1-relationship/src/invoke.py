"""Call your deployed capstone agent and print the streamed events.

    python src/invoke.py "Show me relationship XYZ0000254C"
    python src/invoke.py --session <same-id> "yes, create it"     # continue a conversation

Run from the team folder. Reads TEAM_PREFIX and TENANT_TOKEN from .env (or config.env) and AWS_REGION /
AWS_PROFILE from bootcamp.env - all in the team folder (the one with setup/check_setup.py).
"""

import argparse
import json
import os
import uuid
from pathlib import Path

import boto3
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "setup" / "check_setup.py").exists())  # the team folder
load_dotenv(ROOT / "config.env")          # optional team overrides
load_dotenv(ROOT / ".env")                # TEAM_PREFIX, TENANT_TOKEN
load_dotenv(ROOT / "bootcamp.env")        # shared settings (AWS_REGION, ...)


def agent_runtime_arn(cfn, stack: str) -> str:
    outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt")
    parser.add_argument("--session", help="reuse a session id to continue a conversation (e.g. to confirm a write)")
    args = parser.parse_args()

    region = os.environ["AWS_REGION"]
    stack = f"{os.environ['TEAM_PREFIX']}-capstone"
    token = os.environ.get("TENANT_TOKEN", "")
    if not token:
        raise SystemExit("TENANT_TOKEN is not set (repo .env) - tools will have no user token.")

    session_id = args.session or f"{os.environ['TEAM_PREFIX']}-{uuid.uuid4()}"   # must be 33+ chars
    arn = agent_runtime_arn(boto3.client("cloudformation", region_name=region), stack)
    client = boto3.client("bedrock-agentcore", region_name=region)

    payload = {"prompt": args.prompt, "authToken": token, "sessionId": session_id}
    response = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,
        qualifier="DEFAULT",
        payload=json.dumps(payload).encode(),
    )
    print(f"session: {session_id}\n")
    for line in response["response"].iter_lines():
        text = line.decode("utf-8").strip()
        if not text:
            continue
        text = text.removeprefix("data:").strip()
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            print(text)
            continue
        kind = event.get("type") if isinstance(event, dict) else None
        if kind == "chunk":
            print(event.get("content", ""), end="", flush=True)
        elif kind in ("thinking", "error"):
            print(f"[{kind}] {event.get('content', '')}")
        elif kind == "done":
            print("\n[done]")


if __name__ == "__main__":
    main()
