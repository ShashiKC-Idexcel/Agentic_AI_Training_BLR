import pytest
from load_helper import load

m = load("ex07_errors_retries")


def flaky(failures, exc=None):
    state = {"calls": 0}

    def fn():
        state["calls"] += 1
        if state["calls"] <= failures:
            raise (exc or m.TransientError("busy"))
        return "ok"

    return fn, state


def test_retries_then_succeeds_with_backoff():
    fn, state = flaky(2)
    delays = []
    assert m.call_with_retries(fn, attempts=3, base_delay=0.5, sleep=delays.append) == "ok"
    assert state["calls"] == 3 and delays == [0.5, 1.0]


def test_gives_up_after_attempts():
    fn, state = flaky(5)
    with pytest.raises(m.TransientError):
        m.call_with_retries(fn, attempts=3, sleep=lambda s: None)
    assert state["calls"] == 3


def test_other_errors_not_retried():
    fn, state = flaky(1, exc=ValueError("bad input"))
    with pytest.raises(ValueError):
        m.call_with_retries(fn, sleep=lambda s: None)
    assert state["calls"] == 1


@pytest.mark.parametrize("status,text", [
    (401, "Token expired or invalid - ask the user to sign in again."),
    (403, "No permission to read this record."),
    (404, "Not found: E-9"),
    (429, "LOS is busy or unavailable - try again shortly."),
    (503, "LOS is busy or unavailable - try again shortly."),
    (418, "Unexpected LOS error (HTTP 418)."),
])
def test_friendly_error(status, text):
    assert m.friendly_error(status, "E-9") == text
