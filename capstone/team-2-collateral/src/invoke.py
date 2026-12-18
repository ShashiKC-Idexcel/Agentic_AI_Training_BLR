"""Call your deployed capstone agent and print the streamed events.

    python capstone/starter/invoke.py "Show me relationship R-123"
    python capstone/starter/invoke.py --session <same-id> "yes, create it"     # continue a conversation

Reads TEAM_PREFIX from config.env, TENANT_TOKEN from your .env and AWS_REGION from bootcamp.env.
"""

import argparse
import json
import os
import re
import sys
import uuid
from pathlib import Path

import boto3
from botocore.config import Config
from dotenv import load_dotenv

# Force stdout to UTF-8 so Unicode agent responses don't crash on Windows cp1252 pipes.
# check_day.py reads subprocess output via text=True (defaults to cp1252 on Windows).
# Reconfigure to UTF-8 with replacement so the output is always decodable.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _safe(text: str) -> str:
    """Return ASCII-safe version of text; non-ASCII chars replaced with '?'."""
    return text.encode("ascii", errors="replace").decode("ascii")


def _strip_tool_xml(text: str) -> str:
    """Remove Strands SDK tool-call XML blocks that leak into chunk content.

    Strands SDK streams tool invocations as raw XML inside chunk events:
      <function_calls><invoke name="...">...</invoke></function_calls>
      <function_response>...</function_calls>   <- NOTE: Strands uses wrong closing tag

    These are internal plumbing -- never shown to end users.
    """
    # Complete <function_calls> blocks (tool invocation)
    text = re.sub(r"<function_calls>.*?</function_calls>", "", text, flags=re.DOTALL)

    # <function_response> blocks -- Strands SDK closes these with </function_calls>
    text = re.sub(
        r"<function_response>.*?</(?:function_response|function_calls)>",
        "", text, flags=re.DOTALL
    )

    # Stray invoke/parameter tags
    text = re.sub(r"<invoke[^>]*>.*?</invoke>", "", text, flags=re.DOTALL)
    text = re.sub(r"<parameter[^>]*>.*?</parameter>", "", text, flags=re.DOTALL)

    # Legacy tool tags
    text = re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.DOTALL)
    text = re.sub(r"<tool_response>.*?</tool_response>", "", text, flags=re.DOTALL)

    # Orphaned closing tags
    text = re.sub(
        r"</(?:function_calls|function_response|invoke|tool_call|tool_response)>",
        "", text
    )

    # Incomplete open blocks (malformed -- genuinely unclosed in full response)
    for tag in ("function_calls", "function_response", "invoke", "tool_call"):
        open_tag = f"<{tag}"
        close_tag = f"</{tag}"
        if open_tag in text and close_tag not in text and "</function_calls>" not in text:
            text = re.sub(rf"<{tag}[^>]*>.*", "", text, flags=re.DOTALL)

    # Collapse extra blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / "config.env")
BOOTCAMP = next((p for p in HERE.parents if (p / "setup" / "check_setup.py").exists()), HERE)
load_dotenv(HERE.parent / ".env")
load_dotenv(HERE / ".env")
load_dotenv(BOOTCAMP / ".env")            # your TENANT_TOKEN
load_dotenv(BOOTCAMP / "bootcamp.env")    # shared settings (AWS_REGION, ...)


def agent_runtime_arn(cfn, stack: str) -> str:
    outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt")
    parser.add_argument("--session", help="reuse a session id to continue a conversation (e.g. to confirm a write)")
    parser.add_argument("--verbose", action="store_true", help="show thinking events (agent reasoning)")
    args = parser.parse_args()
    if args.session and not re.fullmatch(r"[A-Za-z0-9_-]{33,200}", args.session):
        parser.error("session must be 33-200 letters, digits, underscores or hyphens")

    region = os.environ["AWS_REGION"]
    stack = f"{os.environ['TEAM_PREFIX']}-capstone"
    token = os.environ.get("TENANT_TOKEN", "")
    if not token:
        raise SystemExit("TENANT_TOKEN is not set (repo .env) - tools will have no user token.")

    session_id = args.session or f"{os.environ['TEAM_PREFIX']}-{uuid.uuid4()}"   # must be 33+ chars
    arn = agent_runtime_arn(boto3.client("cloudformation", region_name=region), stack)
    client = boto3.client("bedrock-agentcore", region_name=region, config=Config(connect_timeout=10, read_timeout=180, retries={"total_max_attempts": 1}))

    # Store conversation text locally so --session actually continues a conversation.
    history_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CyncCollateralAgent" / "sessions"
    history_path = history_dir / f"{session_id}.json"
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
    write_path = history_dir / f"{session_id}.write.json"
    write_state = json.loads(write_path.read_text(encoding="utf-8")) if write_path.exists() else {}
    prefix = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
    prompt = f"[Conversation history]\n{prefix}\n[End of history]\n{args.prompt}" if prefix else args.prompt
    payload = {"prompt": prompt, "authToken": token, "sessionId": session_id}
    if args.prompt.strip().lower().strip(".! ") in {"yes", "confirm", "proceed", "yes proceed", "yes, go ahead"}:
        if write_state.get("pending"):
            payload["confirmedWrite"] = write_state["pending"]
            write_state = {"uncertain": {"tool_name": payload["confirmedWrite"]["tool_name"], "arguments": payload["confirmedWrite"]["arguments"], "preview": payload["confirmedWrite"].get("preview", {})}}
        elif write_state.get("uncertain"):
            name = write_state["uncertain"]["arguments"].get("collateral_name", "")
            payload["prompt"] = f"Read-only recovery: search collateral records named {name!r}; report matching IDs and values. Do not perform any write."
    elif write_state.get("pending"):
        write_state = {}  # cancel/new details must not leave a stale executable preview
    history_dir.mkdir(parents=True, exist_ok=True)
    if write_state.get("uncertain") and not payload.get("confirmedWrite"):
        payload["recoveryWrite"] = write_state["uncertain"]
        name = write_state["uncertain"]["arguments"].get("collateral_name", "")
        payload["prompt"] = f"Read-only recovery: use list_collaterals with collateral_name={name!r}. Report matching IDs and values; do not perform writes."
    write_path.write_text(json.dumps(write_state), encoding="utf-8")
    response = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,
        qualifier="DEFAULT",
        payload=json.dumps(payload).encode(),
    )
    print(f"session: {session_id}\n")
    chunks: list[str] = []
    for line in response["response"].iter_lines():
        text = line.decode("utf-8").strip()
        if not text:
            continue
        text = text.removeprefix("data:").strip()
        if not text:
            continue
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            # Skip raw SSE metadata lines (e.g. "event: message") — not user-facing content
            continue
        kind = event.get("type") if isinstance(event, dict) else None
        if kind == "chunk":
            chunks.append(event.get("content", ""))
        elif kind == "write_preview":
            chunks.clear()
            write_state = {"pending": event["pending"]}
            write_path.write_text(json.dumps(write_state), encoding="utf-8")
        elif kind == "write_result":
            write_state = {"uncertain": event["attempted"]} if event["result"].get("outcome_unknown") else {}
            write_path.write_text(json.dumps(write_state), encoding="utf-8")
        elif kind == "recovery_checked":
            write_state = {}
            write_path.write_text(json.dumps(write_state), encoding="utf-8")
        elif kind == "history":
            # Silently discard — invoke.py is stateless (use --session for confirmation flow)
            pass
        elif kind == "thinking" and args.verbose:
            # Thinking = Claude's internal reasoning (includes tool call narration).
            # Hidden by default; pass --verbose to see it.
            print(f"[thinking] {_safe(event.get('content', ''))}")
        elif kind == "error":
            print(f"\n[error] {_safe(event.get('content', ''))}")
            raise SystemExit(1)
        elif kind == "done":
            # Print the full cleaned response only after all chunks are collected.
            # This strips <function_calls> / <function_response> XML that Strands
            # streams inline with the text content.
            answer = _strip_tool_xml("".join(chunks))
            history.extend([{"role": "User", "content": args.prompt}, {"role": "Agent", "content": answer}])
            history_dir.mkdir(parents=True, exist_ok=True)
            history_path.write_text(json.dumps(history[-6:]), encoding="utf-8")
            print(_safe(answer))
            print("\n[done]")


if __name__ == "__main__":
    main()
