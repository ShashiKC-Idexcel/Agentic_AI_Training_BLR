from typing import Optional

from load_helper import load

m = load("ex04_json_schema")


def test_schema_list_covenants():
    assert m.schema_for(m.list_covenants) == {
        "type": "object",
        "properties": {
            "entity_id": {"type": "string"},
            "status": {"type": "string", "enum": ["active", "breached", "waived"]},
            "limit": {"type": "integer"},
        },
        "required": ["entity_id", "status"],
    }


def test_schema_defaults_and_types():
    def f(a: float, b: bool = True, c: Optional[str] = None, d: list = None, e: dict = None):
        return a

    s = m.schema_for(f)
    assert s["properties"] == {"a": {"type": "number"}, "b": {"type": "boolean"}, "c": {"type": "string"},
                               "d": {"type": "array"}, "e": {"type": "object"}}
    assert s["required"] == ["a"]
