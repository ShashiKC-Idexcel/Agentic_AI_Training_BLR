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
        return {
            "thinking": {
                "type": "adaptive",
                "display": "summarized"
            }
        }

    return None


def stream_answer(question: str, think: bool) -> None:
    """Call converse_stream and print reasoning and answer text as they arrive."""

    client = model_account_session().client("bedrock-runtime")

    request = {
        "modelId": MODEL_ID,
        "messages": [
            {
                "role": "user",
                "content": [{"text": question}]
            }
        ],
        "guardrailConfig": {
            **GUARDRAIL,
            "streamProcessingMode": "async"
        },
    }

    extra = thinking_fields(think)

    if extra:
        request["additionalModelRequestFields"] = extra

    start = time.monotonic()
    first_answer_token = None
    stop_reason = None
    input_tokens = 0
    output_tokens = 0

    response = client.converse_stream(**request)

    print("\n--- Streaming response ---\n")

    for event in response["stream"]:

        # Reasoning content
        if "contentBlockDelta" in event:
            delta = event["contentBlockDelta"]["delta"]

            if "reasoningContent" in delta:
                reasoning = delta["reasoningContent"].get("text", "")
                if reasoning:
                    print(f"\033[2m[thinking] {reasoning}\033[0m", end="", flush=True)

            # Answer content
            elif "text" in delta:
                answer = delta["text"]

                if first_answer_token is None:
                    first_answer_token = time.monotonic()

                print(answer, end="", flush=True)

        # Stop reason
        elif "messageStop" in event:
            stop_reason = event["messageStop"].get("stopReason")

        # Token usage
        elif "metadata" in event:
            usage = event["metadata"].get("usage", {})

            input_tokens = usage.get("inputTokens", input_tokens)
            output_tokens = usage.get("outputTokens", output_tokens)

    end = time.monotonic()

    print("\n\n--- Performance Summary ---")

    if first_answer_token is not None:
        print(
            f"Time to first answer token: "
            f"{first_answer_token - start:.2f} seconds"
        )
    else:
        print("Time to first answer token: N/A")

    print(f"Total time: {end - start:.2f} seconds")
    print(f"stopReason: {stop_reason}")
    print(f"Input tokens: {input_tokens}")
    print(f"Output tokens: {output_tokens}")
    print(f"Total tokens: {input_tokens + output_tokens}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--think", action="store_true", help="enable adaptive thinking")
    args = parser.parse_args()
    stream_answer(args.question, args.think)
