"""Lab 1b - stream Sonnet 4.6 and optionally turn on adaptive thinking.

    cd daily-code/abhishek/day-01/code
    python lab1b_stream.py "Compare a term loan and a revolver in 3 bullets"
    python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"
"""

import argparse
import os
import sys
import time

from dotenv import find_dotenv, load_dotenv

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab1_model import GUARDRAIL, model_account_session  # noqa: E402

MODEL_ID = os.environ["MODEL_ID"]


def thinking_fields(enabled: bool) -> dict | None:
    """Return additionalModelRequestFields for adaptive thinking, or None when off."""
    if enabled:
        return {"thinking": {"type": "adaptive", "display": "summarized"}}
    return None


def stream_answer(question: str, think: bool) -> None:
    """Call converse_stream and print reasoning and answer text as they arrive."""
    client = model_account_session().client("bedrock-runtime")
    request = {
        "modelId": MODEL_ID,
        "messages": [{"role": "user", "content": [{"text": question}]}],
        "guardrailConfig": {**GUARDRAIL, "streamProcessingMode": "async"},
    }
    extra = thinking_fields(think)
    if extra:
        request["additionalModelRequestFields"] = extra

    start = time.monotonic()
    first_token_time = None
    stop_reason = None
    usage = None

    for event in client.converse_stream(**request)["stream"]:
        delta = event.get("contentBlockDelta", {}).get("delta", {})

        if "reasoningContent" in delta:
            text = delta["reasoningContent"].get("text", "")
            if text:
                print(f"\033[2m[thinking] {text}\033[0m", end="", flush=True)

        if "text" in delta:
            if first_token_time is None:
                first_token_time = time.monotonic()
            print(delta["text"], end="", flush=True)

        if "messageStop" in event:
            stop_reason = event["messageStop"].get("stopReason")

        if "metadata" in event:
            usage = event["metadata"].get("usage")

    total = time.monotonic() - start
    print()
    print(f"\n--- first token: {(first_token_time - start):.2f}s | total: {total:.2f}s | stop: {stop_reason} | tokens: {usage}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--think", action="store_true", help="enable adaptive thinking")
    args = parser.parse_args()
    stream_answer(args.question, args.think)
