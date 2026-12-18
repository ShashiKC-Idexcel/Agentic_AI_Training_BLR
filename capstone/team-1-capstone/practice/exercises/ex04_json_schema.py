"""Exercise 04 - JSON Schema from a function signature (Day 1 homework, 🚫 Claude Code Off).

The model never sees your Python - it sees a JSON Schema built from the type hints.
Build that schema yourself so you know what the model is working with.

Run the checks:  pytest practice/tests/test_ex04.py -q
"""

import inspect
import typing
from typing import Literal, Optional

PY_TO_JSON = {str: "string", int: "integer", float: "number", bool: "boolean", list: "array", dict: "object"}


def list_covenants(entity_id: str, status: Literal["active", "breached", "waived"], limit: Optional[int] = None) -> list:
    """List covenants for an entity."""
    return []


def schema_for(fn) -> dict:
    """Return the JSON Schema for fn's parameters.

    schema_for(list_covenants) ->
    {
        "type": "object",
        "properties": {
            "entity_id": {"type": "string"},
            "status": {"type": "string", "enum": ["active", "breached", "waived"]},
            "limit": {"type": "integer"},
        },
        "required": ["entity_id", "status"],
    }

    Rules:
    - Map plain types with PY_TO_JSON.
    - Literal["a", "b"] -> {"type": "string", "enum": ["a", "b"]}.
    - Optional[X] -> schema of X, and the parameter is NOT required.
    - A parameter with a default is not required.

    Hints: typing.get_type_hints(fn); typing.get_origin(t) is Literal / typing.Union;
    typing.get_args(t) gives the inner values; Optional[X] is Union[X, None].
    """
    raise NotImplementedError("TODO - see the docstring above")
