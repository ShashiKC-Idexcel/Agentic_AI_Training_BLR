"""Streamlit UI for the Team 2 Collateral Agent.

Run:
    cd teams/team-2/capstone
    streamlit run ui.py
"""

import json
import os
import re
import uuid
from pathlib import Path
from datetime import datetime

import boto3
import streamlit as st
from dotenv import load_dotenv

# ── Config ────────────────────────────────────────────────────────────────────
HERE = Path(__file__).resolve().parent
BOOTCAMP = next(
    (p for p in HERE.parents if (p / "setup" / "check_setup.py").exists()),
    HERE.parents[2],
)
load_dotenv(HERE / "config.env")
load_dotenv(BOOTCAMP / ".env")
load_dotenv(BOOTCAMP / "bootcamp.env")

REGION = os.environ.get("AWS_REGION", "us-east-1")
TENANT_TOKEN = os.environ.get("TENANT_TOKEN", "")
TEAM_PREFIX = os.environ.get("TEAM_PREFIX", "team-2")
STACK_NAME = f"{TEAM_PREFIX}-capstone"


# ── AWS ───────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def get_agent_arn():
    try:
        cfn = boto3.client("cloudformation", region_name=REGION)
        outputs = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]["Outputs"]
        return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")
    except Exception:
        return None


def _clean(text: str) -> str:
    """Remove Strands tool-call XML blocks and other internal details from chunk content."""
    # Strands SDK streams tool invocations as XML inside chunk events
    text = re.sub(r"<function_calls>.*?</function_calls>", "", text, flags=re.DOTALL)
    text = re.sub(r"<function_response>.*?</function_response>", "", text, flags=re.DOTALL)
    text = re.sub(r"<invoke[^>]*>.*?</invoke>", "", text, flags=re.DOTALL)
    text = re.sub(r"<parameter[^>]*>.*?</parameter>", "", text, flags=re.DOTALL)
    # Legacy tag names (tool_call / tool_response)
    text = re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.DOTALL)
    text = re.sub(r"<tool_response>.*?</tool_response>", "", text, flags=re.DOTALL)
    # JSON-style tool use blocks
    text = re.sub(r'\{"type"\s*:\s*"tool_?use".*?\}', "", text, flags=re.DOTALL)
    # Collapse extra blank lines left by removal
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def stream_agent(prompt: str, session_id: str):
    """
    Stream events from the AgentCore Runtime.
    Yields (kind, text) tuples:
        ("chunk", "token text")  — final answer tokens
        ("error", "message")     — error
        ("done", "")             — finished
    """
    arn = get_agent_arn()
    if not arn:
        yield ("error", f"Stack `{STACK_NAME}` not found. Deploy first.")
        return
    if not TENANT_TOKEN:
        yield ("error", "TENANT_TOKEN not set in .env — cannot authenticate.")
        return

    client = boto3.client("bedrock-agentcore", region_name=REGION)
    payload = {"prompt": prompt, "authToken": TENANT_TOKEN, "sessionId": session_id}

    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=arn,
            runtimeSessionId=session_id,
            qualifier="DEFAULT",
            payload=json.dumps(payload).encode(),
        )
        for line in response["response"].iter_lines():
            text = line.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            text = text.removeprefix("data:").strip()
            try:
                event = json.loads(text)
            except json.JSONDecodeError:
                continue

            kind = event.get("type") if isinstance(event, dict) else None
            if kind == "chunk":
                yield ("chunk", event.get("content", ""))
            elif kind == "error":
                yield ("error", event.get("content", "An error occurred."))
            elif kind == "done":
                yield ("done", "")
                break
    except Exception as e:
        yield ("error", str(e))


# ── Page ──────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Cync Collateral Agent",
    page_icon="🏦",
    layout="wide",
)

# Custom CSS — clean chat look
st.markdown("""
<style>
.user-msg {
    background: #1f6feb22;
    border-left: 3px solid #1f6feb;
    padding: 12px 16px;
    border-radius: 8px;
    margin: 8px 0;
}
.agent-msg {
    background: #161b2222;
    border-left: 3px solid #3fb950;
    padding: 12px 16px;
    border-radius: 8px;
    margin: 8px 0;
}
.msg-time { font-size: 0.75rem; color: #666; margin-top: 4px; }
.stSpinner > div { justify-content: flex-start; }
</style>
""", unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.image("https://www.cyncsoftware.com/wp-content/uploads/2023/01/cync-logo-horizontal.svg",
             use_container_width=True)
    st.markdown("## 🏦 Collateral Agent")
    st.caption("Team 2 · Claude Sonnet 4.6")

    st.divider()

    # Session
    if "session_id" not in st.session_state:
        st.session_state.session_id = f"{TEAM_PREFIX}-{uuid.uuid4()}"

    arn = get_agent_arn()
    if arn:
        st.success("Agent Online", icon="✅")
    else:
        st.error("Agent Offline", icon="❌")
        st.caption(f"Deploy `{STACK_NAME}` first")

    st.caption(f"Session: `{st.session_state.session_id[:22]}...`")

    if st.button("🔄 New Conversation", use_container_width=True):
        st.session_state.session_id = f"{TEAM_PREFIX}-{uuid.uuid4()}"
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.markdown("**Try asking:**")
    examples = [
        ("📋 List types", "Show me all collateral types"),
        ("🔍 View record", "Show me collateral XYZ0045836COL"),
        ("➕ Create type", "Create a collateral type called Machinery"),
        ("✏️ Update value", "Update collateral XYZ0045836COL — change the value to 175000"),
        ("🔗 List subtypes", "What subtypes are under Equipment?"),
        ("📚 Catalogs", "Show all catalog values for valuation sources"),
    ]
    for label, q in examples:
        if st.button(label, use_container_width=True, key=f"ex_{label}"):
            st.session_state.prefill = q

    st.divider()
    st.markdown("""
**ID formats:**
- Record: `XYZ0045836COL`
- Subtype: `1001035` (number)
- Entity: `XYZ0082813I`
    """)

# ── Main chat ─────────────────────────────────────────────────────────────────
st.markdown("## 🏦 Cync LOS — Collateral Agent")
st.caption("Team 2 Capstone · Type a question below to get started")

if "messages" not in st.session_state:
    st.session_state.messages = []

# Display history
for msg in st.session_state.messages:
    if msg["role"] == "user":
        st.markdown(
            f'<div class="user-msg">🧑 **You**<br>{msg["content"]}'
            f'<div class="msg-time">{msg.get("time","")}</div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="agent-msg">🤖 **Collateral Agent**<br>{msg["content"]}'
            f'<div class="msg-time">{msg.get("time","")}</div></div>',
            unsafe_allow_html=True,
        )

# ── Input ─────────────────────────────────────────────────────────────────────
prefill = st.session_state.pop("prefill", "")

prompt = st.chat_input(
    "Ask about collateral types, records, subtypes... e.g. 'Show me collateral XYZ0045836COL'"
) or prefill

if prompt:
    now = datetime.now().strftime("%H:%M:%S")

    # Show user message immediately
    st.markdown(
        f'<div class="user-msg">🧑 **You**<br>{prompt}'
        f'<div class="msg-time">{now}</div></div>',
        unsafe_allow_html=True,
    )
    st.session_state.messages.append({"role": "user", "content": prompt, "time": now})

    # Stream agent response
    agent_placeholder = st.empty()
    full_chunks = []
    has_error = False

    with st.spinner(""):
        for kind, text in stream_agent(prompt, st.session_state.session_id):
            if kind == "chunk":
                full_chunks.append(text)
                # Update the placeholder with accumulated clean text so far
                current = _clean("".join(full_chunks))
                agent_placeholder.markdown(
                    f'<div class="agent-msg">🤖 **Collateral Agent**<br>{current}</div>',
                    unsafe_allow_html=True,
                )
            elif kind == "error":
                agent_placeholder.error(f"❌ {text}")
                full_chunks = [f"❌ {text}"]
                has_error = True
                break
            elif kind == "done":
                break

    # Final clean render with timestamp
    final_answer = _clean("".join(full_chunks)) if not has_error else "".join(full_chunks)
    now_end = datetime.now().strftime("%H:%M:%S")

    agent_placeholder.markdown(
        f'<div class="agent-msg">🤖 **Collateral Agent**<br>{final_answer}'
        f'<div class="msg-time">{now_end}</div></div>',
        unsafe_allow_html=True,
    )

    st.session_state.messages.append({
        "role": "assistant",
        "content": final_answer,
        "time": now_end,
    })

# ── Welcome ───────────────────────────────────────────────────────────────────
if not st.session_state.messages:
    st.info("""
👋 **Welcome!** This agent manages collateral in Cync LOS.

Type a **natural language question** like:
- *Show me all collateral types*
- *Show me collateral XYZ0045836COL*
- *Create a collateral type called Heavy Equipment*
- *Update collateral XYZ0045836COL — change value to 200000*

For writes, the agent will show a **preview** and ask you to **confirm** before saving.
""")
