"""Streamlit UI for the Team 2 Collateral Agent.

Run:
    cd teams/team-2/capstone
    streamlit run ui.py

Dependencies: streamlit boto3 python-dotenv
No los_agents_common needed -- the UI is a pure thin client over the deployed AgentCore Runtime.
"""

import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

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
AWS_PROFILE = os.environ.get("AWS_PROFILE", "poc-agents")
TENANT_TOKEN = os.environ.get("TENANT_TOKEN", "")
TEAM_PREFIX = os.environ.get("TEAM_PREFIX", "team-2")
STACK_NAME = f"{TEAM_PREFIX}-capstone"


def _boto_session() -> boto3.Session:
    """Return a boto3 session using the configured AWS profile."""
    return boto3.Session(profile_name=AWS_PROFILE, region_name=REGION)


# ── AWS helpers ───────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def get_agent_arn() -> str | None:
    try:
        cfn = _boto_session().client("cloudformation")
        outputs = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]["Outputs"]
        return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")
    except Exception:
        return None


# ── XML / content cleaning ────────────────────────────────────────────────────
def _clean(text: str) -> str:
    """Strip all Strands SDK tool-call XML from accumulated chunk content.

    Strands streams tool invocations as XML inline in the SSE chunk events:
      <function_calls><invoke name="...">...</invoke></function_calls>
      <function_response>...</function_calls>   <- NOTE: Strands uses wrong closing tag

    None of this should ever be visible to end users.
    """
    # Complete <function_calls> blocks (tool invocation)
    text = re.sub(r"<function_calls>.*?</function_calls>", "", text, flags=re.DOTALL)

    # <function_response> blocks -- Strands SDK closes them with </function_calls> (SDK bug)
    text = re.sub(
        r"<function_response>.*?</(?:function_response|function_calls)>",
        "", text, flags=re.DOTALL
    )

    # Stray / unclosed invoke or parameter tags
    text = re.sub(r"<invoke[^>]*>.*?</invoke>", "", text, flags=re.DOTALL)
    text = re.sub(r"<parameter[^>]*>.*?</parameter>", "", text, flags=re.DOTALL)

    # Legacy tool_call / tool_response XML (older Strands versions)
    text = re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.DOTALL)
    text = re.sub(r"<tool_response>.*?</tool_response>", "", text, flags=re.DOTALL)

    # Orphaned closing tags left after any of the above
    text = re.sub(
        r"</(?:function_calls|function_response|invoke|tool_call|tool_response)>",
        "", text
    )

    # Incomplete open blocks (malformed or still-arriving during streaming)
    # Only strip if the tag is genuinely unclosed in the full text
    for tag in ("function_calls", "function_response", "invoke", "tool_call"):
        open_tag = f"<{tag}"
        close_tag = f"</{tag}"
        if open_tag in text and close_tag not in text and "</function_calls>" not in text:
            text = re.sub(rf"<{tag}[^>]*>.*", "", text, flags=re.DOTALL)

    # Collapse extra blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ── Agent streaming ───────────────────────────────────────────────────────────
def collect_agent_response(prompt: str, session_id: str) -> tuple[str, str | None]:
    """Call the deployed AgentCore Runtime, collect all chunks, return (answer, error).

    Buffers all chunks before returning so _clean() can operate on the full text
    (XML blocks may span multiple streaming events).
    """
    arn = get_agent_arn()
    if not arn:
        return "", f"Stack `{STACK_NAME}` not found or not deployed."
    if not TENANT_TOKEN:
        return "", "TENANT_TOKEN not set in .env — cannot authenticate."

    client = _boto_session().client("bedrock-agentcore")
    payload = {"prompt": prompt, "authToken": TENANT_TOKEN, "sessionId": session_id}

    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=arn,
            runtimeSessionId=session_id,
            qualifier="DEFAULT",
            payload=json.dumps(payload).encode(),
        )
        chunks: list[str] = []
        for line in response["response"].iter_lines():
            raw = line.decode("utf-8", errors="replace").strip()
            if not raw:
                continue
            raw = raw.removeprefix("data:").strip()
            if not raw:
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue  # skip SSE metadata lines
            kind = event.get("type") if isinstance(event, dict) else None
            if kind == "chunk":
                chunks.append(event.get("content", ""))
            elif kind == "error":
                return "", event.get("content", "An error occurred.")
            elif kind == "done":
                break
        return _clean("".join(chunks)), None
    except Exception as exc:
        return "", str(exc)


# ── Page setup ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Cync Collateral Agent",
    page_icon="🏦",
    layout="wide",
)

st.markdown("""
<style>
/* Wider chat area */
.block-container { max-width: 900px; padding-top: 2rem; }
/* Timestamp below messages */
.msg-time { font-size: 0.72rem; color: #888; margin-top: 4px; }
</style>
""", unsafe_allow_html=True)


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    try:
        st.image(
            "https://www.cyncsoftware.com/wp-content/uploads/2023/01/cync-logo-horizontal.svg",
            use_container_width=True,
        )
    except Exception:
        st.markdown("### Cync LOS")

    st.markdown("## 🏦 Collateral Agent")
    st.caption("Team 2 · Claude Sonnet 4.6")
    st.divider()

    # Initialise session
    if "session_id" not in st.session_state:
        st.session_state.session_id = f"{TEAM_PREFIX}-{uuid.uuid4()}"
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Agent status
    arn = get_agent_arn()
    if arn:
        st.success("Agent Online", icon="✅")
        st.caption(f"`{arn[-30:]}`")
    else:
        st.error("Agent Offline", icon="❌")
        st.caption(f"Deploy `{STACK_NAME}` first")

    st.caption(f"Session: `{st.session_state.session_id[:22]}...`")

    if st.button("🔄 New Conversation", use_container_width=True):
        st.session_state.session_id = f"{TEAM_PREFIX}-{uuid.uuid4()}"
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.markdown("**Quick actions:**")
    quick = [
        ("📋 List types",      "Show me all collateral types"),
        ("🔍 View record",     "Show me collateral XYZ0045836COL"),
        ("🔗 List subtypes",   "What subtypes are under Equipment?"),
        ("📚 Lien positions",  "What lien positions are available?"),
        ("➕ Create type",     "Create a collateral type called Boat Equipment"),
        ("✏️ Update value",    "Update collateral XYZ0045836COL — change the value to 175000"),
        ("🗑️ Delete record",  "Delete collateral XYZ0045836COL"),
    ]
    for label, q in quick:
        if st.button(label, use_container_width=True, key=f"q_{label}"):
            st.session_state.prefill = q
            st.rerun()

    st.divider()
    st.markdown("""
**ID formats**
- Record: `XYZ0045836COL`
- Type: `1000012`
- Subtype: `1001035`
""")


# ── Main chat ─────────────────────────────────────────────────────────────────
st.markdown("## 🏦 Cync LOS — Collateral Agent")
st.caption("Team 2 Capstone · Powered by Claude Sonnet 4.6 on AWS Bedrock AgentCore")

# Render conversation history
for msg in st.session_state.messages:
    role = "user" if msg["role"] == "user" else "assistant"
    with st.chat_message(role):
        st.markdown(msg["content"])
        if msg.get("time"):
            st.markdown(
                f'<div class="msg-time">{msg["time"]}</div>',
                unsafe_allow_html=True,
            )

# ── Chat input ────────────────────────────────────────────────────────────────
prefill = st.session_state.pop("prefill", "")
prompt = st.chat_input(
    "Ask about collateral types, records, subtypes...",
    key="chat_input",
) or prefill

if prompt:
    now = datetime.now().strftime("%H:%M:%S")

    # Show user message immediately
    with st.chat_message("user"):
        st.markdown(prompt)
        st.markdown(f'<div class="msg-time">{now}</div>', unsafe_allow_html=True)
    st.session_state.messages.append({"role": "user", "content": prompt, "time": now})

    # Collect full agent response before rendering (prevents partial XML flash)
    with st.chat_message("assistant"):
        with st.spinner("Working on it..."):
            answer, error = collect_agent_response(prompt, st.session_state.session_id)

        if error:
            st.error(f"❌ {error}")
            final = f"❌ {error}"
        else:
            st.markdown(answer)
            now_end = datetime.now().strftime("%H:%M:%S")
            st.markdown(f'<div class="msg-time">{now_end}</div>', unsafe_allow_html=True)
            final = answer

    st.session_state.messages.append({
        "role": "assistant",
        "content": final,
        "time": datetime.now().strftime("%H:%M:%S"),
    })


# ── Welcome screen ────────────────────────────────────────────────────────────
if not st.session_state.messages:
    with st.chat_message("assistant"):
        st.markdown("""
👋 **Welcome to the Cync LOS Collateral Agent!**

I can help you with the full collateral lifecycle:

| What you can ask | Example |
|---|---|
| **List collateral types** | "Show me all collateral types" |
| **View a record** | "Show me collateral XYZ0045836COL" |
| **List subtypes** | "What subtypes are under Equipment?" |
| **Create a type** | "Create a collateral type called Boat Equipment" |
| **Update a record** | "Update collateral XYZ0045836COL — set value to 175000" |
| **Delete a record** | "Delete collateral XYZ0045836COL" |

For **writes** (create/update/delete), I will always show you a **preview first** and ask for
your confirmation before making any changes.
""")
