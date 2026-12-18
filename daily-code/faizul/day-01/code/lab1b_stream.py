"""Lab 1b - stream Sonnet 4.6 and optionally turn on adaptive thinking.

    cd participants/faizul/day-1
    python lab1b_stream.py "Compare a term loan and a revolver in 3 bullets"
    python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"
"""

import argparse
import os
import sys
import time

from dotenv import find_dotenv, load_dotenv

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab1_model import GUARDRAIL, model_account_session  # noqa: E402

MODEL_ID = os.environ["MODEL_ID"]


def thinking_fields(enabled: bool) -> dict | None:
    """Return additionalModelRequestFields for adaptive thinking, or None when off."""
    if not enabled:
        return None
    return {"thinking": {"type": "adaptive", "display": "summarized"}}


def stream_answer(question: str, think: bool) -> None:
    """Call converse_stream and print reasoning and answer text as they arrive."""
    client = model_account_session().client("bedrock-runtime")
    request = {
        "modelId": MODEL_ID,
        "messages": [{"role": "user", "content": [{"text": question}]}],
        "guardrailConfig": {**GUARDRAIL, "streamProcessingMode": "async"},   # required by the model account
    }
    extra = thinking_fields(think)
    if extra:
        request["additionalModelRequestFields"] = extra

    start = time.monotonic()
    first_answer = None
    stop_reason = None
    usage = {}
    in_thinking = False

    response = client.converse_stream(**request)
    for event in response["stream"]:
        delta = event.get("contentBlockDelta", {}).get("delta", {})
        reasoning = delta.get("reasoningContent", {}).get("text")
        if reasoning:
            if not in_thinking:
                print("\033[2m[thinking] ", end="")
                in_thinking = True
            print(reasoning, end="", flush=True)
        text = delta.get("text")
        if text:
            if in_thinking:
                print("\033[0m\n")
                in_thinking = False
            if first_answer is None:
                first_answer = time.monotonic() - start
            print(text, end="", flush=True)
        if "messageStop" in event:
            stop_reason = event["messageStop"].get("stopReason")
        if "metadata" in event:
            usage = event["metadata"].get("usage", {})
    if in_thinking:
        print("\033[0m")

    total = time.monotonic() - start
    first = f"{first_answer:.2f}s" if first_answer is not None else "n/a"
    print(f"\n\n--- first answer token: {first} | total: {total:.2f}s | stopReason: {stop_reason} "
          f"| input tokens: {usage.get('inputTokens')} | output tokens: {usage.get('outputTokens')}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--think", action="store_true", help="enable adaptive thinking")
    args = parser.parse_args()
    stream_answer(args.question, args.think)
