"""Exercise 02 - type hints and docstrings (Day 1 homework, 🚫 Claude Code Off).

Agent frameworks read a tool's type hints and docstring to tell the model what the tool does
and what arguments it takes. Here you read them yourself.

Run the checks:  pytest practice/tests/test_ex02.py -q
"""

import inspect
import typing


def get_collateral(collateral_id: str, include_owners: bool = False, limit: int = 10) -> dict:
    """Return one collateral record by its collateral ID (e.g. XYZ0027727COL).

    Do not use for entity IDs or loan numbers.
    """
    return {"collateral_id": collateral_id, "include_owners": include_owners, "limit": limit}


def describe_function(fn) -> dict:
    """Describe a function the way a tool registry would.

    describe_function(get_collateral) ->
    {
        "name": "get_collateral",
        "description": "Return one collateral record by its collateral ID (e.g. XYZ0027727COL).",
        "params": {"collateral_id": "str", "include_owners": "bool", "limit": "int"},
        "required": ["collateral_id"],
    }

    - description = first non-empty line of the docstring ("" if none)
    - params = parameter name -> type name, in order (ignore the return annotation)
    - required = parameters with no default value

    Hints: inspect.signature(fn).parameters; param.default is inspect.Parameter.empty when there
    is no default; typing.get_type_hints(fn); a type's name is t.__name__.
    """
    raise NotImplementedError("TODO - see the docstring above")
