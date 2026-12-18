"""Lab 1b - stream Sonnet 4.6 and optionally turn on adaptive thinking.

    cd participants/<YOUR_NAME>/day-1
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
    if not enabled:
        return None
    
    return {
        "thinking": {
            "type": "adaptive",
            "display": "summarized"
        },
        "output_config": {
            "effort": "medium"
        }
    }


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
    first_answer_token_time = None
    stop_reason = None
    input_tokens = 0
    output_tokens = 0
    
    # TODO 2: call client.converse_stream(**request) and loop over response["stream"]:
    #   - contentBlockDelta.delta.reasoningContent.text -> print dimmed / prefixed "[thinking]"
    #   - contentBlockDelta.delta.text                  -> print as the answer (end="", flush=True)
    #   - messageStop.stopReason                        -> remember it
    #   - metadata.usage                                -> remember input/output tokens
    # Print time to first answer token, total time, stopReason and token usage at the end.
    
    response = client.converse_stream(**request)
    
    for event in response["stream"]:
        # Handle content block delta events
        if "contentBlockDelta" in event:
            delta = event["contentBlockDelta"].get("delta", {})
            
            # Reasoning content (thinking)
            if "reasoningContent" in delta:
                reasoning_text = delta["reasoningContent"].get("text", "")
                if reasoning_text:
                    print(f"\033[2m[thinking] {reasoning_text}\033[0m", end="", flush=True)
            
            # Answer text
            if "text" in delta:
                text = delta["text"]
                if text:
                    if first_answer_token_time is None:
                        first_answer_token_time = time.monotonic()
                        if think:
                            print()  # New line after thinking
                    print(text, end="", flush=True)
        
        # Handle stop event
        if "messageStop" in event:
            stop_reason = event["messageStop"].get("stopReason")
        
        # Handle usage metadata
        if "metadata" in event:
            usage = event["metadata"].get("usage", {})
            input_tokens = usage.get("inputTokens", 0)
            output_tokens = usage.get("outputTokens", 0)
    
    print()  # New line after answer
    
    # Print statistics
    total_time = time.monotonic() - start
    if first_answer_token_time:
        time_to_first = first_answer_token_time - start
        print(f"\nTime to first answer token: {time_to_first:.2f}s")
    print(f" Total time: {total_time:.2f}s")
    print(f" Stop reason: {stop_reason}")
    print(f"Tokens: {input_tokens} in, {output_tokens} out, {input_tokens + output_tokens} total")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--think", action="store_true", help="enable adaptive thinking")
    args = parser.parse_args()
    stream_answer(args.question, args.think)
