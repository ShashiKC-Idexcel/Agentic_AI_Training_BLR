"""Exercise 05 - async/await and async generators (Day 1, 🚫 Claude Code Off).

AgentCore entrypoints are `async def` functions that `yield` events as the answer streams.

Run the checks:  pytest practice/tests/test_ex05.py -q
"""

import asyncio


async def fetch_record(record_id: str, delay: float = 0.05) -> dict:
    """Pretend LOS call (already written). Takes `delay` seconds."""
    await asyncio.sleep(delay)
    return {"id": record_id}


async def fetch_many(record_ids: list[str]) -> list[dict]:
    """Part 1 - fetch all records CONCURRENTLY and return them in the same order as record_ids.

    Ten records at 0.05 s each should take ~0.05 s total, not 0.5 s.

    Hints: build a list of coroutines; await asyncio.gather(*coros).
    """
    raise NotImplementedError("TODO - see the docstring above")


async def first_done(record_ids: list[str], timeout: float) -> list[dict]:
    """Part 2 - like fetch_many, but give up after `timeout` seconds: raise asyncio.TimeoutError.

    Hints: asyncio.wait_for(<awaitable>, timeout).
    """
    raise NotImplementedError("TODO - see the docstring above")


async def stream_answer(text: str):
    """Part 3 - an async GENERATOR shaped like a runtime entrypoint.

    Yield, in order:
      {"type": "thinking"}
      {"type": "chunk", "content": <word>}   one per word of text
      {"type": "done"}
    Await asyncio.sleep(0) between chunks (a real stream would await the model here).

    Hints: `async def` + `yield` = async generator; text.split().
    """
    raise NotImplementedError("TODO - see the docstring above")
    yield  # keeps this function an async generator; remove when you write yours


async def collect(agen) -> list:
    """Part 4 - drain an async generator into a list.

    Hints: `async for item in agen:`.
    """
    raise NotImplementedError("TODO - see the docstring above")


if __name__ == "__main__":
    print(asyncio.run(collect(stream_answer("hello from the runtime"))))
