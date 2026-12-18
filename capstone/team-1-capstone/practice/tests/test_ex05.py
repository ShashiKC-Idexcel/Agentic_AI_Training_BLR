import asyncio
import time

import pytest
from load_helper import load

m = load("ex05_async")


def test_fetch_many_is_concurrent_and_ordered():
    ids = [f"r{i}" for i in range(10)]
    start = time.monotonic()
    result = asyncio.run(m.fetch_many(ids))
    assert [r["id"] for r in result] == ids
    assert time.monotonic() - start < 0.3, "looks sequential - use asyncio.gather"


def test_first_done_times_out():
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(m.first_done(["a", "b"], timeout=0.001))


def test_stream_answer_events():
    events = asyncio.run(m.collect(m.stream_answer("hello runtime")))
    assert events == [{"type": "thinking"}, {"type": "chunk", "content": "hello"},
                      {"type": "chunk", "content": "runtime"}, {"type": "done"}]
