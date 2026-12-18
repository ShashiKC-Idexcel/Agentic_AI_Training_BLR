"""Call the LOCAL capstone agent (local/local_agent.py on :8080) and print the stream - like invoke.py.

    python local/local_invoke.py "List the covenants for entity XYZ0119427C"
    python local/local_invoke.py --session <same-id> "Yes, go ahead"      # confirm a write
"""

import argparse
import json
import os
import uuid
from pathlib import Path

import requests
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
BOOTCAMP = next(p for p in HERE.parents if (p / "setup" / "check_setup.py").exists())
load_dotenv(BOOTCAMP / ".env")                       # TENANT_TOKEN

URL = os.environ.get("LOCAL_AGENT_URL", f"http://localhost:{os.environ.get('AGENT_PORT', '8080')}/invocations")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt")
    parser.add_argument("--session", help="reuse a session id to continue a conversation (e.g. to confirm a write)")
    args = parser.parse_args()

    token = os.environ.get("TENANT_TOKEN", "")
    if not token:
        raise SystemExit("TENANT_TOKEN is not set in the bootcamp .env - tools will have no user token.")
    session_id = args.session or f"team-4-local-{uuid.uuid4()}"
    payload = {"prompt": args.prompt, "authToken": token, "sessionId": session_id}

    print(f"session: {session_id}\n")
    with requests.post(URL, json=payload, stream=True, timeout=300) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            text = line.decode("utf-8").strip().removeprefix("data:").strip()
            if not text:
                continue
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
