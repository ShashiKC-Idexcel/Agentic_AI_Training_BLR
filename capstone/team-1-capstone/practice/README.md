# Python practice snippets

**Claude Code: 🚫 Off** for everything in this folder. These are short, offline exercises (no AWS needed) for the
exact Python the labs use. Each file has the task and hints in its docstrings; the tests tell you when you're done.

```bash
pytest practice/tests -q                    # everything
pytest practice/tests/test_ex03.py -q       # one exercise
```

A test fails with `NotImplementedError: TODO` until you write that function.

## How these are used

- **Pre-work is the HackerRank Python test** (10 short problems, link in the bootcamp channel) - not this folder.
- These exercises are **optional warm-up** before Day 1 (01-06, 08, 09, 12 cover the same ideas in more depth), and
  several labs point you to one of them (see "Used in").
- 07 and 11 are done on Day 2, 10 on Day 5.

| # | File | Idea | Used in | When |
|---|---|---|---|---|
| 01 | `ex01_dicts_json.py` | Parse payloads, build events, pick fields from nested JSON | Every lab | Before Day 1 (optional) |
| 02 | `ex02_typing_docstrings.py` | Read a function's hints and docstring like a tool registry | Lab 2, 4 | Before Day 1 (optional) |
| 03 | `ex03_decorators.py` | Write `@tool` and a logging decorator that hides tokens | Lab 2, 5, 7 | Before Day 1 (optional) |
| 04 | `ex04_json_schema.py` | Build the JSON Schema the model actually sees | Lab 2, 4 | Before Day 1 (optional) |
| 05 | `ex05_async.py` | `gather`, timeouts, async generators (streaming entrypoints) | Lab 1b, 7 | Before Day 1 (optional) |
| 06 | `ex06_env_config.py` | Config from env vars; mask secrets in logs | Every lab | Before Day 1 (optional) |
| 07 | `ex07_errors_retries.py` | Retry with backoff; turn HTTP errors into model-friendly text | Lab 3 | Day 2 |
| 08 | `ex08_boto3_session.py` | Session from assumed-role credentials (faked STS) | Lab 1 | Before Day 1 (optional) |
| 09 | `ex09_agent_loop.py` | The agent loop by hand, with a fake model | Lab 2 | Before Day 1 (optional) |
| 10 | `ex10_mocking.py` | Code that calls an API, tested with `unittest.mock` - **read the test** | Day 5 tests | Day 5 |
| 11 | `ex11_chunk_and_rank.py` | Chunking + cosine similarity + top-k (retrieval) | Lab 3b | Day 2 |
| 12 | `ex12_stream_events.py` | Parse `converse_stream` events; adaptive-thinking request fields | Lab 1b, 7 | Before Day 1 (optional) |

## Rules

1. Try it yourself first; use the docstring hints.
2. Stuck for more than 10 minutes? Re-read the hints, then ask in the bootcamp channel - what the idea is, not the answer.
3. The trainer has the model answers - ask to compare once your tests pass.

The trainer can check the answer key with `PRACTICE_TARGET=solutions pytest practice/tests -q`.
