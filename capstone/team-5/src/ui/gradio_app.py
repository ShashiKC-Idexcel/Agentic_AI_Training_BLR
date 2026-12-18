"""Gradio chat UI for the team-5 commitment agent (local only, not in the deploy zips).

    cd teams/team-5/capstone && source ../../../.venv/bin/activate
    python ui/gradio_app.py              # http://127.0.0.1:8091   (GRADIO_PORT to change)

Agent code from ui/agent_core.py (local_events / deployed_events), drawn with Gradio:
- each tool call is a collapsible step: 🔧 name -> ✓ done / ⚠ error / ⏸ preview (auth_token never shown)
- a write preview shows "Yes, go ahead" / "No, cancel" buttons; the reply goes in the same session
- token minutes left, mode (Local / Deployed), New chat
The tenant token is read from the bootcamp .env on every message and never sent to the browser.
"""

import os
import re
import sys
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")   # no usage pings from a bootcamp laptop

import gradio as gr  # noqa: E402
from starlette.concurrency import iterate_in_threadpool  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_core as core  # noqa: E402  (ui/agent_core.py: agent, token and event helpers)

# Suggestions, always shown in the Try panel on the right: the 4 read tools and create_commitment. A read button asks
# straight away; the write button only fills the input box - check or edit the values and press Enter (the write still
# previews first).
TEST_PLACEHOLDER = "<TEST_COMMITMENT>"
PLACEHOLDER_RE = re.compile(r"<[A-Z_/]+>")      # any <...> still in the text means: fill in before sending
SUGGESTIONS = [
    ("get_commitment", "read", "Show me commitment XYZ0000044968COMM"),
    ("get_commitment_loans", "read", "Show me the loans under commitment XYZ0000044968COMM"),
    ("get_commitment_borrowers", "read", "Show me the borrowers and guarantors on commitment XYZ0000044968COMM"),
    ("get_commitment_debt_structure", "read", "Show me the debt structure of commitment XYZ0000044968COMM"),
    # The values of the Create Commitment request captured from the LOS UI (POST /loan/v2/loanrequests?iscommitment=true).
    ("create_commitment", "write", "Create a commitment named devtest, proposed amount 1000 USD, primary borrower entity "
                                   "XYZ0096241C, relationship manager user ID 809, application date 12/01/2026, "
                                   "no structured debt."),
]
WRITE_TEXTS = {text for _, kind, text in SUGGESTIONS if kind == "write"}
# Short button labels for the Try panel (the full question is what gets asked / put in the box).
TRY_LABELS = {
    "get_commitment": "📄 Commitment details",
    "get_commitment_loans": "📋 Loans under a commitment",
    "get_commitment_borrowers": "👥 Borrowers & guarantors",
    "get_commitment_debt_structure": "🏛 Debt classes (tranches)",
    "create_commitment": "✎ Create a commitment (preview first)",
}
CONFIRM_TEXT = "Yes, go ahead."
CANCEL_TEXT = "No, cancel that. Do not make the change."
STEP_TITLES = {"ok": "✓", "error": "⚠", "preview": "⏸"}
# Status lines (from this UI and from the runtime) that say nothing about the answer - not shown inside the step.
PLACEHOLDER_THINKING = {"Working on it...", "Calling the deployed agent..."}


# ---------------------------------------------------------------- rendering (pure, tested)

def _args(event_input: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in (event_input or {}).items() if v not in ("", None))


def apply_event(history: list[dict], event: dict, state: dict) -> None:
    """Draw one agent event into the Gradio message list. state tracks the answer bubble and preview flag."""
    kind = event.get("type")
    if kind == "thinking":
        text = event.get("content") or ""
        index = state.get("thinking")
        if index is None:                      # first piece of thinking in this run: open one step
            history.append({"role": "assistant", "content": "",
                            "metadata": {"title": "💭 Thinking...", "status": "pending"}})
            index = state["thinking"] = len(history) - 1
        if text.strip() and text.strip() not in PLACEHOLDER_THINKING:
            history[index]["content"] += text  # later pieces (often word fragments) extend the same step
    elif kind == "tool":
        _close_thinking(history, state)
        history.append({"role": "assistant", "content": f"`{event['name']}({_args(event.get('input'))})`",
                        "metadata": {"title": f"🔧 {event['name']}", "status": "pending"}})
        state.setdefault("open_tools", []).append(len(history) - 1)
        state["answer"] = None                      # text after a tool goes into a new bubble
    elif kind == "tool_result":
        index = next((i for i in state.get("open_tools", []) if event["name"] in history[i]["metadata"]["title"]), None)
        if index is None:
            return
        state["open_tools"].remove(index)
        status = event.get("status", "ok")
        mark = STEP_TITLES.get(status, "✓")
        label = {"preview": "preview - nothing saved yet", "error": "error"}.get(status, status)
        history[index]["metadata"] = {"title": f"{mark} {event['name']} - {label}", "status": "done"}
        if event.get("detail"):
            history[index]["content"] += f"\n\n{event['detail']}"
        if status == "preview":
            state["preview"] = True
    elif kind == "chunk":
        _close_thinking(history, state)
        if state.get("answer") is None:
            history.append({"role": "assistant", "content": ""})
            state["answer"] = len(history) - 1
        history[state["answer"]]["content"] += event.get("content", "")
    elif kind == "error":
        _close_thinking(history, state)
        history.append({"role": "assistant", "content": f"⚠️ {event.get('content', 'Something went wrong.')}"})
    elif kind == "done":
        _close_thinking(history, state)


def _close_thinking(history: list[dict], state: dict) -> None:
    """Finish the open thinking step. A step with no real text (only status lines) is removed, not left empty.

    Safe to pop: nothing is appended while a step is open - every event that appends closes it first.
    """
    index = state.pop("thinking", None)
    if index is None:
        return
    if not history[index]["content"].strip() and index == len(history) - 1:
        history.pop()
    else:
        history[index]["metadata"] = {"title": "💭 Thought about it", "status": "done"}


def token_badge() -> str:
    token = core.tenant_token()
    if not token:
        return "🔴 **LOS token:** missing - add `TENANT_TOKEN` to `.env`"
    minutes = core.token_minutes_left(token)
    if minutes is None:
        return "🟢 **LOS token:** set"
    if minutes <= 0:
        return "🔴 **LOS token:** expired - paste a fresh one into `.env` (no restart needed)"
    if minutes < 3:
        return f"🟠 **LOS token:** {minutes} min left"
    return f"🟢 **LOS token:** {minutes} min left"


# ---------------------------------------------------------------- handlers

async def respond(message: str, history: list[dict], mode: str, session_id: str):
    """Stream one turn: user bubble, thinking, tool steps, answer, then confirm buttons if a write is pending."""
    message = (message or "").strip()
    if not message:
        yield history, "", gr.update(), token_badge()
        return
    history = list(history or []) + [{"role": "user", "content": message}]
    state: dict = {}
    yield history, "", gr.update(visible=False), token_badge()

    if mode == "Deployed":
        events = iterate_in_threadpool(core.deployed_events(message, session_id))
    else:
        events = core.local_events(message, session_id)
    async for event in events:
        apply_event(history, event, state)
        yield history, "", gr.update(visible=False), token_badge()
    yield history, "", gr.update(visible=bool(state.get("preview"))), token_badge()


async def confirm(history, mode, session_id):
    async for update in respond(CONFIRM_TEXT, history, mode, session_id):
        yield update


async def cancel(history, mode, session_id):
    async for update in respond(CANCEL_TEXT, history, mode, session_id):
        yield update


async def ask_if_read(message: str, history: list[dict], mode: str, session_id: str):
    """After a Try click: read questions are sent at once; write ones stay in the box to be edited first."""
    if message in WRITE_TEXTS or PLACEHOLDER_RE.search(message or ""):
        yield gr.update(), gr.update(), gr.update(), token_badge()
        return
    async for update in respond(message, history, mode, session_id):
        yield update


def new_chat(session_id: str):
    core.LOCAL.forget(session_id)
    new_id = core.new_session_id()
    return [], new_id, f"`session: {new_id[:18]}...`", gr.update(visible=False), token_badge()


def start():
    new_id = core.new_session_id()
    return new_id, f"`session: {new_id[:18]}...`", token_badge()


# ---------------------------------------------------------------- layout

THEME = gr.themes.Soft(primary_hue="blue", secondary_hue="slate", neutral_hue="slate",
                       font=[gr.themes.GoogleFont("Inter"), "system-ui", "sans-serif"])
CSS = """
#title h1 { margin: 0; }
#title p { margin: 2px 0 0; color: var(--body-text-color-subdued); }
#top-row { align-items: stretch; }
#status-panel { gap: 8px; justify-content: center; padding: var(--block-padding);
                background: var(--block-background-fill); border: var(--block-border-width) solid var(--block-border-color);
                border-radius: var(--block-radius); }   /* a box like the Agent box beside it */
#token-badge p, #session-label p { margin: 0; }
#try-panel { gap: 8px; }
#try-title h3 { margin: 0; }
#try-panel button { justify-content: flex-start; text-align: left; white-space: normal; }
#confirm-row { justify-content: flex-start; gap: 8px; }
#input-row { align-items: stretch; }
#new-chat { height: 100%; }      /* same height as the input box beside it */
footer { display: none !important; }
/* Copy button only on your own prompts: answers' buttons sit on the left side in the bubble layout. */
.message-buttons-left { display: none !important; }
"""
PLACEHOLDER = """### Ask about a commitment
Details, loans, borrowers, debt structure - or ask for a change.
Every write shows a **preview first**; nothing is saved until you confirm."""


def build() -> gr.Blocks:
    with gr.Blocks(title="Commitment Assistant - team-5", fill_height=True) as demo:
        session_id = gr.State("")
        # Rows that share one 3:1 split, so the right side lines up with the left row by row:
        #   title on its own line, then
        #   row 1: agent choice box     | status box (token + session), same height
        #   row 2: conversation         | Try (starts level with the conversation)
        #   row 3: input box            | New chat (level with the input box)
        LEFT, RIGHT = {"scale": 3, "min_width": 560}, {"scale": 1, "min_width": 280}
        gr.Markdown("# Commitment Assistant\nCync LOS · team-5 capstone", elem_id="title")
        with gr.Row(equal_height=True, elem_id="top-row"):          # Agent box | status box, same height
            with gr.Column(**LEFT):
                mode = gr.Radio(["Local", "Deployed"], value="Local", label="Agent",
                                info="Local: agent on this laptop + local MCP server. Deployed: the AgentCore runtime.")
            with gr.Column(**RIGHT, elem_id="status-panel"):
                token = gr.Markdown(token_badge(), elem_id="token-badge")
                session_label = gr.Markdown("", elem_id="session-label")
        with gr.Row(equal_height=False):
            with gr.Column(**LEFT):
                chatbot = gr.Chatbot(
                    label="Conversation", show_label=False, height="58vh", layout="bubble", placeholder=PLACEHOLDER,
                    group_consecutive_messages=False,
                    buttons=["copy"],       # a copy button per message; CSS below keeps it on your prompts only
                )
                with gr.Row(visible=False, elem_id="confirm-row") as confirm_row:
                    yes_btn = gr.Button("✅ Yes, go ahead", variant="primary", scale=0, min_width=160)
                    no_btn = gr.Button("✖ No, cancel", variant="stop", scale=0, min_width=140)
            with gr.Column(**RIGHT, elem_id="try-panel"):
                gr.Markdown("### Try", elem_id="try-title")
                try_buttons = [(gr.Button(TRY_LABELS[tool], size="sm", variant="secondary"), text)
                               for tool, _, text in SUGGESTIONS]
                gr.Markdown("<small>Read: asks at once. ✎ Write: fills the box - check the values, press Enter; "
                            "nothing is saved until you confirm the preview.</small>")
        with gr.Row(equal_height=True, elem_id="input-row"):
            with gr.Column(**LEFT):
                box = gr.Textbox(placeholder="Ask about a commitment, e.g. Show me commitment XYZ0000044968COMM",
                                 show_label=False, autofocus=True, submit_btn=True)
            with gr.Column(**RIGHT):
                new_btn = gr.Button("➕ New chat", variant="secondary", elem_id="new-chat")
        gr.Markdown("<small>Writes only on the approved POC test commitment. The LOS token stays on this laptop; "
                    "it is never shown here.</small>")

        outputs = [chatbot, box, confirm_row, token]
        box.submit(respond, [box, chatbot, mode, session_id], outputs)
        for button, text in try_buttons:        # always available, in a new chat and in an existing one
            button.click(lambda t=text: t, None, box).then(ask_if_read, [box, chatbot, mode, session_id], outputs)
        yes_btn.click(confirm, [chatbot, mode, session_id], outputs)
        no_btn.click(cancel, [chatbot, mode, session_id], outputs)
        reset_outputs = [chatbot, session_id, session_label, confirm_row, token]
        new_btn.click(new_chat, [session_id], reset_outputs)
        mode.change(new_chat, [session_id], reset_outputs)
        demo.load(start, None, [session_id, session_label, token])
        gr.Timer(30).tick(token_badge, None, token)
    return demo


if __name__ == "__main__":
    build().queue().launch(server_name="127.0.0.1", server_port=int(os.environ.get("GRADIO_PORT", "8091")),
                           theme=THEME, css=CSS, share=False, inbrowser=True)
