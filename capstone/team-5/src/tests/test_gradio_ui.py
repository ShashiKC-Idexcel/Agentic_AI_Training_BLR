"""Offline tests for the Gradio UI (ui/gradio_app.py) - no browser, model, MCP server or AWS."""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))
import gradio_app as g  # noqa: E402

WRITE_TURN = [
    {"type": "thinking", "content": "Working on it..."},
    {"type": "tool", "name": "update_commitment", "input": {"commitment_number": "XYZ1", "commitment_name": "Demo"}},
    {"type": "tool_result", "name": "update_commitment", "status": "preview"},
    {"type": "chunk", "content": "Here is the preview. "},
    {"type": "chunk", "content": "Confirm?"},
    {"type": "done"},
]


def draw(events):
    history, state = [], {}
    for event in events:
        g.apply_event(history, event, state)
    return history, state


def test_write_turn_draws_steps_answer_and_flags_preview():
    history, state = draw(WRITE_TURN)
    titles = [m.get("metadata", {}).get("title") for m in history]
    # The only thinking was the "Working on it..." status line, so no empty thinking bubble is left behind.
    assert titles[0] == "⏸ update_commitment - preview - nothing saved yet"
    assert history[0]["metadata"]["status"] == "done"
    assert history[0]["content"] == "`update_commitment(commitment_number=XYZ1, commitment_name=Demo)`"
    assert history[1] == {"role": "assistant", "content": "Here is the preview. Confirm?"}
    assert state["preview"] is True


def test_deployed_thinking_fragments_become_one_step():
    # What the deployed runtime really streams (seen in invoke.py): the UI status line, the runtime's own status
    # line, then the model's pre-answer text one word fragment at a time.
    stream = [{"type": "thinking", "content": "Calling the deployed agent..."},
              {"type": "thinking", "content": "Working on it...\n"},
              *[{"type": "thinking", "content": part} for part in ["Looking", " up", " the borrow", "ers", "."]],
              {"type": "chunk", "content": "Demo Holdings LLC is the borrower."},
              {"type": "done", "content": ""}]
    history, _ = draw(stream)
    steps = [m for m in history if "metadata" in m]
    assert len(steps) == 1, "one thinking step, not one bubble per fragment"
    assert steps[0] == {"role": "assistant", "content": "Looking up the borrowers.",
                        "metadata": {"title": "💭 Thought about it", "status": "done"}}
    assert history[-1]["content"] == "Demo Holdings LLC is the borrower."


def test_read_error_and_agent_error():
    history, state = draw([
        {"type": "tool", "name": "get_commitment", "input": {"commitment_number": "NOPE"}},
        {"type": "tool_result", "name": "get_commitment", "status": "error", "detail": "Not found: NOPE"},
        {"type": "chunk", "content": "Commitment NOPE not found."},
        {"type": "error", "content": "AWS login expired"},
    ])
    assert history[0]["metadata"]["title"] == "⚠ get_commitment - error"
    assert "Not found: NOPE" in history[0]["content"]
    assert history[-1]["content"] == "⚠️ AWS login expired"
    assert not state.get("preview")


def test_text_after_a_tool_starts_a_new_bubble():
    history, _ = draw([
        {"type": "chunk", "content": "Let me check."},
        {"type": "tool", "name": "get_commitment", "input": {}},
        {"type": "tool_result", "name": "get_commitment", "status": "ok"},
        {"type": "chunk", "content": "Found it."},
    ])
    assert [m["content"] for m in history if "metadata" not in m] == ["Let me check.", "Found it."]


def test_respond_streams_and_shows_confirm_buttons_only_after_a_preview():
    async def fake_events(message, session_id):
        for event in WRITE_TURN:
            yield event

    async def run():
        with patch.object(g.core, "local_events", fake_events), patch.object(g.core, "tenant_token", return_value=""):
            return [u async for u in g.respond("Rename XYZ1 to Demo", [], "Local", "s" * 40)]

    updates = asyncio.run(run())
    final_history, cleared_box, confirm_row, badge = updates[-1]
    assert final_history[0] == {"role": "user", "content": "Rename XYZ1 to Demo"}
    assert cleared_box == ""
    assert confirm_row["visible"] is True
    assert all(u[2]["visible"] is False for u in updates[:-1])
    assert "missing" in badge


def test_token_never_reaches_the_page():
    secret = "header.eyJleHAiOiAxfQ.signature"
    with patch.object(g.core, "tenant_token", return_value=secret):
        badge = g.token_badge()
    history, _ = draw(WRITE_TURN)
    assert secret not in badge and secret not in json.dumps(history)


def test_layout_builds():
    assert g.build() is not None


def test_one_suggestion_per_tool_and_write_cards_are_not_sent():
    tools = [tool for tool, _, _ in g.SUGGESTIONS]
    assert tools == ["get_commitment", "get_commitment_loans", "get_commitment_borrowers",
                     "get_commitment_debt_structure", "create_commitment"]          # only the get tools + create
    create = next(text for tool, _, text in g.SUGGESTIONS if tool == "create_commitment")
    for value in ("devtest", "1000 USD", "XYZ0096241C", "809", "12/01/2026"):     # the captured LOS payload
        assert value in create
    assert set(g.TRY_LABELS) == {tool for tool, _, _ in g.SUGGESTIONS}           # one Try button per suggestion

    sent = []

    async def fake_events(message, session_id):
        sent.append(message)
        yield {"type": "done"}

    async def run(text):
        with patch.object(g.core, "local_events", fake_events), patch.object(g.core, "tenant_token", return_value=""):
            return [u async for u in g.ask_if_read(text, [], "Local", "s" * 40)]

    write_text = next(t for _, k, t in g.SUGGESTIONS if k == "write")
    read_text = next(t for _, k, t in g.SUGGESTIONS if k == "read")
    asyncio.run(run(write_text))
    assert sent == []                       # a write card only fills the box
    asyncio.run(run(read_text))
    assert sent == [read_text]              # a read card is asked at once


def test_try_panel_is_always_on_the_page():
    config = g.build().config
    labels = [c["props"].get("value") for c in config["components"] if c["type"] == "button"]
    for label in g.TRY_LABELS.values():
        assert label in labels                      # a real button, not cards that vanish once the chat starts
    assert not any(c["props"].get("examples") for c in config["components"] if c["type"] == "chatbot")
