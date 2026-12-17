"""Lab 1b - stream Sonnet 4.6 and optionally turn on adaptive thinking.

    cd day-01/code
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
from lab1_model import GUARDRAIL, model_account_session  # noqa: E402  (your Lab 1 session + the guardrail)

MODEL_ID = os.environ["MODEL_ID"]


def thinking_fields(enabled: bool) -> dict | None:
    """Return additionalModelRequestFields for adaptive thinking, or None when off."""
    # TODO 1: when enabled, return {"thinking": {"type": "adaptive", "display": "summarized"}}
    if enabled:
        return {"thinking": {"type": "adaptive", "display": "summarized"}}
    return None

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
    # TODO 2: call client.converse_stream(**request) and loop over response["stream"]:
    #   - contentBlockDelta.delta.reasoningContent.text -> print dimmed / prefixed "[thinking]"
    #   - contentBlockDelta.delta.text                  -> print as the answer (end="", flush=True)
    #   - messageStop.stopReason                        -> remember it
    #   - metadata.usage                                -> remember input/output tokens
    # Print time to first answer token, total time, stopReason and token usage at the end.
    response = client.converse_stream(**request)

    for event in response["stream"]:
        if "contentBlockDelta" in event:
            delta = event["contentBlockDelta"]["delta"]
            if "reasoningContent" in delta:
                print(f"[thinking] {delta['reasoningContent']['text']}")
            if "text" in delta:
                print(delta["text"], end="", flush=True)
        elif "messageStop" in event:
            stop_reason = event["messageStop"]["stopReason"]
        elif "metadata" in event and "usage" in event["metadata"]:
            usage = event["metadata"]["usage"]

    elapsed = time.monotonic() - start
    print(f"\n\nTime to first token: {elapsed:.2f}s")
    print(f"Total time: {elapsed:.2f}s")
    print(f"Stop reason: {stop_reason}")
    if usage:
        print(f"Input tokens: {usage.get('inputTokens', 0)}")
        print(f"Output tokens: {usage.get('outputTokens', 0)}")
        print(f"Total tokens: {usage.get('totalTokens', 0)}")   
    


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--think", action="store_true", help="enable adaptive thinking")
    args = parser.parse_args()
    stream_answer(args.question, args.think)
