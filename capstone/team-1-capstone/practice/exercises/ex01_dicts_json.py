"""Exercise 01 - dicts and JSON (Day 1, 🚫 Claude Code Off).

Every payload, tool input and tool result this week is JSON. Practise reading it safely.

Run the checks:  pytest practice/tests/test_ex01.py -q
"""

import json


def parse_payload(raw: str) -> dict:
    """Parse a runtime request body and return the parts the agent needs.

    Input example:  '{"prompt": "  show loan L-1 ", "sessionId": "s-9"}'
    Return:         {"prompt": "show loan L-1", "session_id": "s-9", "realm": None}

    Rules:
    - "prompt" is required; strip spaces; raise ValueError if missing or empty.
    - "sessionId" is optional; default "new-session".
    - "realm" is optional; default None.

    Hints: json.loads(raw); dict.get(key, default); str.strip().
    """
    raise NotImplementedError("TODO - see the docstring above")


def build_event(event_type: str, **fields) -> str:
    """Return a JSON string for a streaming event, e.g. build_event("chunk", content="Hi")
    -> '{"type": "chunk", "content": "Hi"}'.

    Hints: build a dict with "type" first, merge **fields, json.dumps it.
    """
    raise NotImplementedError("TODO - see the docstring above")


def pick_fields(record: dict, fields: list[str]) -> dict:
    """Return only the requested fields from a (possibly nested) record - tools should return
    what the model needs, not the whole payload.

    Fields may be dotted paths into nested dicts:
        pick_fields({"id": 1, "owner": {"name": "Acme", "tax_id": "x"}}, ["id", "owner.name"])
        -> {"id": 1, "owner.name": "Acme"}
    Missing fields are left out (no KeyError).

    Hints: split each path on "."; walk down with a loop; stop if a level is missing or not a dict.
    """
    raise NotImplementedError("TODO - see the docstring above")
