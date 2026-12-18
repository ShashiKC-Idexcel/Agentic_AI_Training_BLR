# Lab 1b (stretch / homework) - Streaming and adaptive thinking

**Claude Code: 🚫 Off.**

For early finishers on Day 1, otherwise homework. This is how Global Assist talks to the model on every request.

**Goal:** stream Sonnet 4.6's answer token by token, then turn on adaptive thinking and show the reasoning
summary separately from the answer.

## Steps

1. Read [docs/08-global-assist-patterns.md](../../docs/08-global-assist-patterns.md#streaming).
2. Do practice `ex12_stream_events.py` first (offline) - it's the parsing half of this lab.
3. Create `participants/<YOUR_NAME>/day-1/lab1b_stream.py` from the [starter code](#starter-code) below (next to your Lab 1 file) and complete the TODOs.
   It reuses your Lab 1 `model_account_session()`.
4. **Predict**, then run with and without `--think`: which is faster to the first answer token? Which uses more output tokens?

```bash
cd participants/<YOUR_NAME>/day-1
python lab1b_stream.py "Compare a term loan and a revolver in 3 bullets"
python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"
```

## Done when

- [ ] Answer text prints as it arrives
- [ ] With `--think`, reasoning prints (marked) before the answer
- [ ] Checkpoint answered

## Checkpoint (no Claude Code)

1. Name two stream event types and what each contains.
2. When would you turn thinking on for a Cync agent, and when not? Use your timings.

## Hints

<details><summary>Thinking blocks are empty</summary>

You left out `"display": "summarized"`. The default returns thinking blocks with empty text.
</details>

<details><summary>ValidationException mentioning effort</summary>

`output_config` is a **sibling** of `thinking`, not inside it.
</details>

<details><summary>ValidationException mentioning budget_tokens</summary>

That's the legacy `"type": "enabled"` mode - use `"adaptive"` on Sonnet 4.6.
</details>

<details><summary>Loop shape</summary>

```python
for event in client.converse_stream(**request)["stream"]:
    delta = event.get("contentBlockDelta", {}).get("delta", {})
    ...
```
</details>

## Starter code

Save as `participants/<YOUR_NAME>/day-1/lab1b_stream.py` and fill in the TODOs.

```python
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
    raise NotImplementedError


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
    raise NotImplementedError


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--think", action="store_true", help="enable adaptive thinking")
    args = parser.parse_args()
    stream_answer(args.question, args.think)
```
