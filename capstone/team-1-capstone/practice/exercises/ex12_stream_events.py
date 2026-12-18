"""Exercise 12 - streaming events and adaptive thinking (Day 1 homework, 🚫 Claude Code Off).

Bedrock's converse_stream returns a sequence of events. Global Assist turns them into simple client
events (thinking / chunk / done). Do the same, offline, with recorded events.

Run the checks:  pytest practice/tests/test_ex12.py -q
"""

# A recorded (shortened) converse_stream with adaptive thinking on - what the stream looks like.
SAMPLE_STREAM = [
    {"messageStart": {"role": "assistant"}},
    {"contentBlockDelta": {"delta": {"reasoningContent": {"text": "The user wants a comparison. "}}, "contentBlockIndex": 0}},
    {"contentBlockDelta": {"delta": {"reasoningContent": {"text": "Keep it short."}}, "contentBlockIndex": 0}},
    {"contentBlockStop": {"contentBlockIndex": 0}},
    {"contentBlockDelta": {"delta": {"text": "A term loan "}, "contentBlockIndex": 1}},
    {"contentBlockDelta": {"delta": {"text": "is repaid on a schedule."}, "contentBlockIndex": 1}},
    {"contentBlockStop": {"contentBlockIndex": 1}},
    {"messageStop": {"stopReason": "end_turn"}},
    {"metadata": {"usage": {"inputTokens": 42, "outputTokens": 31, "totalTokens": 73}}},
]


def parse_stream(events) -> dict:
    """Collect a stream into {"text": ..., "reasoning": ..., "stop_reason": ..., "usage": {...}}.

    - contentBlockDelta.delta.text                   -> append to text
    - contentBlockDelta.delta.reasoningContent.text  -> append to reasoning
    - messageStop.stopReason                         -> stop_reason
    - metadata.usage                                 -> usage
    Ignore every other event. Missing values: "" for strings, None for stop_reason, {} for usage.

    Hints: event.get("contentBlockDelta", {}).get("delta", {}).
    """
    raise NotImplementedError("TODO - see the docstring above")


def to_client_events(events) -> list[dict]:
    """Turn stream events into client events, in order:
      reasoning delta -> {"type": "thinking", "content": <text>}
      text delta      -> {"type": "chunk", "content": <text>}
      messageStop     -> {"type": "done", "stop_reason": <stopReason>}
    """
    raise NotImplementedError("TODO - see the docstring above")


def thinking_fields(enabled: bool, effort: str | None = None) -> dict | None:
    """Build additionalModelRequestFields for adaptive thinking on Sonnet 4.6.

    - disabled -> None (send nothing)
    - enabled  -> {"thinking": {"type": "adaptive", "display": "summarized"}}
    - with effort ("low" / "medium" / "high") add "output_config": {"effort": effort}
      as a SIBLING of "thinking" - nested inside it, Bedrock rejects the request.
    Raise ValueError for any other effort value.

    (The real one: reasoning_request_fields in los_agents_common/agentcore/reasoning_config.py.)
    """
    raise NotImplementedError("TODO - see the docstring above")


if __name__ == "__main__":
    print(parse_stream(SAMPLE_STREAM))
