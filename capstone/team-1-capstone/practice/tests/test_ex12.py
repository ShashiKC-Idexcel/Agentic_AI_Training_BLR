import pytest
from load_helper import load

m = load("ex12_stream_events")


def test_parse_stream():
    out = m.parse_stream(m.SAMPLE_STREAM)
    assert out["text"] == "A term loan is repaid on a schedule."
    assert out["reasoning"] == "The user wants a comparison. Keep it short."
    assert out["stop_reason"] == "end_turn"
    assert out["usage"]["outputTokens"] == 31


def test_parse_empty_stream():
    assert m.parse_stream([]) == {"text": "", "reasoning": "", "stop_reason": None, "usage": {}}


def test_client_events():
    events = m.to_client_events(m.SAMPLE_STREAM)
    assert [e["type"] for e in events] == ["thinking", "thinking", "chunk", "chunk", "done"]
    assert events[-1] == {"type": "done", "stop_reason": "end_turn"}


def test_thinking_fields():
    assert m.thinking_fields(False) is None
    assert m.thinking_fields(True) == {"thinking": {"type": "adaptive", "display": "summarized"}}
    assert m.thinking_fields(True, "medium")["output_config"] == {"effort": "medium"}
    assert "output_config" not in m.thinking_fields(True, "low")["thinking"]
    with pytest.raises(ValueError):
        m.thinking_fields(True, "extreme")
