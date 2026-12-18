"""Call your deployed capstone agent and print the streamed events.

    python capstone/starter/invoke.py "Show me relationship R-123"
    python capstone/starter/invoke.py --session <same-id> "yes, create it"     # continue a conversation

Reads TEAM_PREFIX from config.env, TENANT_TOKEN from your .env and AWS_REGION from bootcamp.env.
"""

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import boto3
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / "config.env")
# The nearest folder above with bootcamp.env: cync-agent-bootcamp, or capstone/ in the training repo.
BOOTCAMP = next((p for p in HERE.parents if (p / "bootcamp.env").exists()), None)
if BOOTCAMP is None:
    raise SystemExit("bootcamp.env not found in any folder above this one - copy bootcamp.env.example to bootcamp.env.")
load_dotenv(BOOTCAMP / ".env")            # your TENANT_TOKEN
load_dotenv(BOOTCAMP / "bootcamp.env")    # shared settings (AWS_REGION, ...)


def agent_runtime_arn(cfn, stack: str) -> str:
    outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def print_stream(lines) -> None:
    """Print events as they arrive: thinking dimmed, the answer in normal text below it."""
    dim, reset = ("\033[2m", "\033[0m") if sys.stdout.isatty() else ("", "")   # no colour codes in a file or pipe
    last_thinking = ""   # the thinking text just printed, "" once the answer has started
    for line in lines:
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
        content = event.get("content") or "" if isinstance(event, dict) else ""
        if kind == "thinking" and content:
            # A finished sentence followed by text without a space is a new step: give it its own line.
            new_step = last_thinking.endswith((".", "!", "?")) and not content[0].isspace()
            print(f"{chr(10) if new_step else ''}{dim}{content}{reset}", end="", flush=True)
            last_thinking = content
        elif kind == "chunk":
            if last_thinking:
                print("\n")
                last_thinking = ""
            print(content, end="", flush=True)
        elif kind == "error":
            print(f"\n[error] {content}")
        elif kind == "done":
            print("\n[done]")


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
    # chunk_size=1: the default waits for 1024 bytes, so the text would arrive in bursts.
    print_stream(response["response"].iter_lines(chunk_size=1))


if __name__ == "__main__":
    main()
