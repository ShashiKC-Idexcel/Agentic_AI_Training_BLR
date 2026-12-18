"""Exercise 03 - decorators (Day 1, 🚫 Claude Code Off).

`@tool`, `@mcp.tool()` and `@app.entrypoint` are all decorators: functions that take your function
and register or wrap it. Build two small ones yourself.

Run the checks:  pytest practice/tests/test_ex03.py -q
"""

import functools

REGISTRY: dict[str, dict] = {}
CALL_LOG: list[tuple] = []
SECRET_ARG_NAMES = {"auth_token", "authToken"}


def tool(fn):
    """Register fn in REGISTRY under its name and return fn unchanged.

    REGISTRY["get_loan"] == {"fn": get_loan, "description": "<first docstring line>"}
    Raise ValueError if fn has no docstring - a tool without a description is useless to a model.

    Hints: fn.__name__, fn.__doc__; a decorator is just a function that returns a function.
    """
    raise NotImplementedError("TODO - see the docstring above")


def log_calls(fn):
    """Wrap fn so each call appends (fn_name, args, kwargs) to CALL_LOG, then returns fn's result.

    Secrets must never be logged: any keyword argument named in SECRET_ARG_NAMES is recorded as "***".
    The wrapper must keep fn's name and docstring (frameworks read them).

    Hints: def wrapper(*args, **kwargs); functools.wraps(fn); build a redacted copy of kwargs.
    """
    raise NotImplementedError("TODO - see the docstring above")
