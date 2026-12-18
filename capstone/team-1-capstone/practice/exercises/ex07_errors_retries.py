"""Exercise 07 - errors and retries (Day 2, 🚫 Claude Code Off).

Tools must retry the right failures, give up on the wrong ones, and tell the model what happened
in words it can act on.

Run the checks:  pytest practice/tests/test_ex07.py -q
"""

import time


class TransientError(Exception):
    """A failure worth retrying (timeout, 429, 503)."""


def call_with_retries(fn, attempts: int = 3, base_delay: float = 0.5, sleep=time.sleep):
    """Call fn(); on TransientError wait and retry, up to `attempts` calls in total.

    Wait base_delay, then 2x, then 4x ... between attempts (exponential backoff).
    Any other exception is raised immediately (no retry). After the last failed attempt,
    re-raise the TransientError.
    `sleep` is a parameter so tests can check the delays without waiting.

    Hints: for attempt in range(attempts); try/except TransientError; base_delay * 2 ** attempt.
    """
    raise NotImplementedError("TODO - see the docstring above")


def friendly_error(status: int, record_id: str = "") -> str:
    """Turn an HTTP status from a LOS API into a message the MODEL can act on.

    401 -> "Token expired or invalid - ask the user to sign in again."
    403 -> "No permission to read this record."
    404 -> "Not found: <record_id>"
    429 or any 5xx -> "LOS is busy or unavailable - try again shortly."
    anything else -> "Unexpected LOS error (HTTP <status>)."
    """
    raise NotImplementedError("TODO - see the docstring above")
