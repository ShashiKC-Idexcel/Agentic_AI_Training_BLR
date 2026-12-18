import pytest
from load_helper import load

m = load("ex03_decorators")


def test_tool_registers_and_returns_function():
    @m.tool
    def get_loan(loan_id: str) -> dict:
        """Return one loan by ID.

        More detail here."""
        return {"loan_id": loan_id}

    assert get_loan("L-1") == {"loan_id": "L-1"}
    assert m.REGISTRY["get_loan"]["fn"] is get_loan
    assert m.REGISTRY["get_loan"]["description"] == "Return one loan by ID."


def test_tool_requires_docstring():
    with pytest.raises(ValueError):
        @m.tool
        def nodoc():
            return 1


def test_log_calls_records_and_redacts():
    m.CALL_LOG.clear()

    @m.log_calls
    def fetch(entity_id, auth_token=""):
        """Fetch an entity."""
        return entity_id.upper()

    assert fetch("e1", auth_token="secret-jwt") == "E1"
    assert m.CALL_LOG == [("fetch", ("e1",), {"auth_token": "***"})]
    assert fetch.__name__ == "fetch" and fetch.__doc__ == "Fetch an entity."
