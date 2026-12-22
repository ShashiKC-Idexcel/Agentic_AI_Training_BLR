"""Call your deployed capstone agent and print the streamed events.

    python capstone/starter/invoke.py "Show me relationship R-123"
    python capstone/starter/invoke.py --session <same-id> "yes, create it"     # continue a conversation
    python capstone/starter/invoke.py                                         # chat: keep typing in one session

Reads TEAM_PREFIX from config.env, TENANT_TOKEN from your .env and AWS_REGION from bootcamp.env.
"""

import argparse
import json
import os
import uuid
from pathlib import Path

import boto3
from botocore.config import Config
from dotenv import dotenv_values, load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / "config.env")
BOOTCAMP = next(p for p in HERE.parents if (p / "setup" / "check_setup.py").exists())  # the cync-agent-bootcamp folder
load_dotenv(BOOTCAMP / ".env")            # your TENANT_TOKEN
load_dotenv(BOOTCAMP / "bootcamp.env")    # shared settings (AWS_REGION, ...)


def agent_runtime_arn(cfn, stack: str) -> str:
    outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def fresh_token() -> str:
    """TENANT_TOKEN from the bootcamp .env, re-read every turn so a token pasted mid-chat is used straight away."""
    token = (dotenv_values(BOOTCAMP / ".env").get("TENANT_TOKEN") or os.environ.get("TENANT_TOKEN") or "").strip()
    return token.strip('"').strip("'")


def ask(client, arn: str, session_id: str, prompt: str) -> None:
    """Send one turn to the deployed agent and print the stream: thinking on one line, then the answer."""
    token = fresh_token()
    if not token:
        raise SystemExit("TENANT_TOKEN is not set (repo .env) - tools will have no user token.")
    payload = {"prompt": prompt, "authToken": token, "sessionId": session_id}
    response = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,     # same id = same conversation (the agent keeps the session's history)
        qualifier="DEFAULT",
        payload=json.dumps(payload).encode(),
    )
    thinking = False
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
        if kind == "thinking":
            print("" if thinking else "[thinking] ", end="")
            print(event.get("content", "").replace("\n", " "), end="", flush=True)
            thinking = True
            continue
        if thinking:
            print()
            thinking = False
        if kind == "chunk":
            print(event.get("content", ""), end="", flush=True)
        elif kind == "error":
            print(f"[error] {event.get('content', '')}")
        elif kind == "done":
            print("\n[done]")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Talk to the deployed agent. With a prompt: one turn. Without one (or --chat): a chat in one session.")
    parser.add_argument("prompt", nargs="?", help="one question; leave out to start a chat")
    parser.add_argument("--session", help="reuse a session id to continue a conversation (e.g. to confirm a write)")
    parser.add_argument("--chat", action="store_true", help="keep asking in the same session after the first turn")
    args = parser.parse_args()

    region = os.environ["AWS_REGION"]
    stack = f"{os.environ['TEAM_PREFIX']}-capstone"
    session_id = args.session or f"{os.environ['TEAM_PREFIX']}-{uuid.uuid4()}"   # must be 33+ chars
    arn = agent_runtime_arn(boto3.client("cloudformation", region_name=region), stack)
    # read_timeout: the stream can go quiet for over a minute (cold start, tool load, model, LOS) - boto3's 60 s default
    # raised ReadTimeoutError. retries off: a retried InvokeAgentRuntime would send the same turn (maybe a write) again.
    client = boto3.client("bedrock-agentcore", region_name=region,
                          config=Config(connect_timeout=10, read_timeout=300, retries={"max_attempts": 1}))
    print(f"session: {session_id}\n")

    if args.prompt:
        ask(client, arn, session_id, args.prompt)
    if args.prompt and not args.chat:
        print(f"\nTo reply in this conversation (e.g. to confirm):  python invoke.py --session {session_id} \"Yes, go ahead\"")
        return

    print("Chat mode - every message goes to the same session. Type 'exit' (or Ctrl+C) to stop.")
    while True:
        try:
            prompt = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if prompt.lower() in ("exit", "quit"):
            break
        if prompt:
            ask(client, arn, session_id, prompt)


if __name__ == "__main__":
    main()
