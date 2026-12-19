"""Lab 1b - stream the answer (and optional reasoning) with converse_stream.

    python lab1b_stream.py "Which is riskier for a seasonal business, and why?"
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
from lab1_model import GUARDRAIL, MODEL_ID, model_account_session  # noqa: E402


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
    first_answer_token = None
    stop_reason = None
    input_tokens = output_tokens = 0

    response = client.converse_stream(**request)
    print("\n--- Streaming response ---\n")

    for event in response["stream"]:
        if "contentBlockDelta" in event:
            delta = event["contentBlockDelta"]["delta"]
            if "reasoningContent" in delta:
                reasoning = delta["reasoningContent"].get("text", "")
                if reasoning:
                    print(f"\033[2m{reasoning}\033[0m", end="", flush=True)
            elif "text" in delta:
                if first_answer_token is None:
                    first_answer_token = time.monotonic()
                print(delta["text"], end="", flush=True)
        elif "messageStop" in event:
            stop_reason = event["messageStop"].get("stopReason")
        elif "metadata" in event:
            usage = event["metadata"].get("usage", {})
            input_tokens = usage.get("inputTokens", input_tokens)
            output_tokens = usage.get("outputTokens", output_tokens)

    end = time.monotonic()
    print("\n\n--- Summary ---")
    if first_answer_token is not None:
        print(f"Time to first answer token: {first_answer_token - start:.2f} s")
    else:
        print("Time to first answer token: n/a")
    print(f"Total time: {end - start:.2f} s")
    print(f"stopReason: {stop_reason}")
    print(f"Tokens: {input_tokens} in + {output_tokens} out = {input_tokens + output_tokens}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--think", action="store_true", help="enable adaptive thinking")
    args = parser.parse_args()
    stream_answer(args.question, args.think)
