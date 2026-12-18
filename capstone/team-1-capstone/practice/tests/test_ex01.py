import json

import pytest
from load_helper import load

m = load("ex01_dicts_json")


def test_parse_payload_full():
    assert m.parse_payload('{"prompt": "  show loan L-1 ", "sessionId": "s-9", "realm": "xyz"}') == {
        "prompt": "show loan L-1", "session_id": "s-9", "realm": "xyz"}


def test_parse_payload_defaults():
    assert m.parse_payload('{"prompt": "hi"}') == {"prompt": "hi", "session_id": "new-session", "realm": None}


@pytest.mark.parametrize("raw", ['{}', '{"prompt": "   "}'])
def test_parse_payload_requires_prompt(raw):
    with pytest.raises(ValueError):
        m.parse_payload(raw)


def test_build_event():
    assert json.loads(m.build_event("chunk", content="Hi")) == {"type": "chunk", "content": "Hi"}
    assert json.loads(m.build_event("done")) == {"type": "done"}


def test_pick_fields_nested_and_missing():
    record = {"id": 1, "owner": {"name": "Acme", "tax_id": "x"}, "status": "open"}
    assert m.pick_fields(record, ["id", "owner.name", "owner.missing", "nope"]) == {"id": 1, "owner.name": "Acme"}
