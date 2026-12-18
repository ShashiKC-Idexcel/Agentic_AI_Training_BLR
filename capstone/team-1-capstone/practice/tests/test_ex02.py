from load_helper import load

m = load("ex02_typing_docstrings")


def test_describe_get_collateral():
    assert m.describe_function(m.get_collateral) == {
        "name": "get_collateral",
        "description": "Return one collateral record by its collateral ID (e.g. XYZ0027727COL).",
        "params": {"collateral_id": "str", "include_owners": "bool", "limit": "int"},
        "required": ["collateral_id"],
    }


def test_describe_no_docstring():
    def ping(x: int, y: str = "a"):
        return x

    d = m.describe_function(ping)
    assert d["description"] == ""
    assert d["params"] == {"x": "int", "y": "str"}
    assert d["required"] == ["x"]
