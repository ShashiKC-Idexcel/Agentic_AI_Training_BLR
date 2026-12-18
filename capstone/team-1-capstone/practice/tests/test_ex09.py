import pytest
from load_helper import load

m = load("ex09_agent_loop")


class FakeModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def __call__(self, messages):
        self.seen.append(list(messages))
        return self.replies.pop(0)


def get_loan(loan_id):
    return {"loan_id": loan_id, "status": "open"}


def test_tool_then_answer():
    model = FakeModel([
        {"stop_reason": "tool_use", "tool": {"id": "t1", "name": "get_loan", "input": {"loan_id": "L-1"}}},
        {"stop_reason": "end_turn", "text": "L-1 is open."},
    ])
    text, messages = m.run_agent(model, {"get_loan": get_loan}, "Is L-1 open?")
    assert text == "L-1 is open."
    assert messages[2] == {"role": "tool", "tool_use_id": "t1", "content": {"loan_id": "L-1", "status": "open"}}
    assert len(model.seen[1]) == 3, "the model must see the tool result on its second call"


def test_unknown_tool_is_reported_not_crashed():
    model = FakeModel([
        {"stop_reason": "tool_use", "tool": {"id": "t1", "name": "delete_loan", "input": {}}},
        {"stop_reason": "end_turn", "text": "I can't do that."},
    ])
    _, messages = m.run_agent(model, {"get_loan": get_loan}, "Delete L-1")
    assert messages[2]["content"] == {"error": "unknown tool delete_loan"}


def test_max_steps():
    loop = {"stop_reason": "tool_use", "tool": {"id": "t", "name": "get_loan", "input": {"loan_id": "L-1"}}}
    with pytest.raises(RuntimeError, match="max steps"):
        m.run_agent(FakeModel([loop] * 10), {"get_loan": get_loan}, "?", max_steps=3)
