"""Streamlit UI for the Team 2 Collateral Agent.

Run:
    cd teams/team-2/capstone
    streamlit run ui.py

Dependencies: streamlit boto3 python-dotenv
No los_agents_common needed -- the UI is a pure thin client over the deployed AgentCore Runtime.

Session memory:
  Conversation history is prepended as plain text to each prompt so the agent can see
  prior exchanges. The agent is instructed to include the confirmationToken in its preview
  response (Token: <value>) so the confirmation flow works across turns without needing
  complex Strands message serialization.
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

# -- Config -------------------------------------------------------------------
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


# -- AWS helpers --------------------------------------------------------------
@st.cache_data(ttl=300)
def get_agent_arn() -> str | None:
    try:
        cfn = _boto_session().client("cloudformation")
        outputs = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]["Outputs"]
        return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")
    except Exception as exc:
        st.session_state["arn_error"] = str(exc)[:200]
        return None


# -- XML / content cleaning ---------------------------------------------------
def _clean(text: str) -> str:
    """Strip all Strands SDK tool-call XML from accumulated chunk content."""
    # Complete <function_calls> blocks (tool invocation)
    text = re.sub(r"<function_calls>.*?</function_calls>", "", text, flags=re.DOTALL)
    # <function_response> blocks -- Strands SDK closes them with </function_calls>
    text = re.sub(
        r"<function_response>.*?</(?:function_response|function_calls)>",
        "", text, flags=re.DOTALL,
    )
    # Stray invoke/parameter tags
    text = re.sub(r"<invoke[^>]*>.*?</invoke>", "", text, flags=re.DOTALL)
    text = re.sub(r"<parameter[^>]*>.*?</parameter>", "", text, flags=re.DOTALL)
    # Legacy tag names
    text = re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.DOTALL)
    text = re.sub(r"<tool_response>.*?</tool_response>", "", text, flags=re.DOTALL)
    # Orphaned closing tags
    text = re.sub(
        r"</(?:function_calls|function_response|invoke|tool_call|tool_response)>",
        "", text,
    )
    # Incomplete open blocks (malformed or still-arriving)
    for tag in ("function_calls", "function_response", "invoke", "tool_call"):
        if f"<{tag}" in text and f"</{tag}" not in text and "</function_calls>" not in text:
            text = re.sub(rf"<{tag}[^>]*>.*", "", text, flags=re.DOTALL)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# Matches lines like "Token: a1b2c3d4e5f6a1b2" or inside a markdown code block
_TOKEN_LINE_RE = re.compile(
    r"\n?```\s*\n?\s*Token:\s*[a-f0-9]{8,32}\s*\n?```\s*|"   # ```Token: xyz```
    r"\n?Token:\s*[`]?[a-f0-9]{8,32}[`]?\s*",                  # plain Token: xyz
    re.IGNORECASE | re.MULTILINE,
)


def _hide_token_line(text: str) -> str:
    """Remove Token: <value> from displayed text.

    Security: the token is a one-time confirmation code the LOS uses to validate writes.
    It MUST NOT be shown in the chat UI. It is kept in st.session_state.messages["content"]
    (used for history context) but stripped before rendering or sending to the user.
    """
    return _TOKEN_LINE_RE.sub("", text).strip()


# -- Conversation history context ---------------------------------------------
def _build_history_context(messages: list) -> str:
    """Build a plain-text conversation history prefix to prepend to the user prompt.

    Gives the agent the last N exchanges so it can:
    - remember a pending confirmation (Token: line from the prior preview)
    - avoid repeating lookup work already done in this session

    Text-based context is used instead of Strands message objects because serialising
    the binary message format across HTTP calls is fragile.
    """
    prior = messages[:-1] if messages else []  # exclude the current user message
    if not prior:
        return ""
    recent = prior[-6:]  # last 3 exchanges (6 messages)
    lines = ["[Conversation history -- use for context and pending confirmations]"]
    for msg in recent:
        role = "User" if msg["role"] == "user" else "Agent"
        content = msg.get("content", "")
        # Truncate very long messages but keep the end (Token: line is at the bottom)
        if len(content) > 1500:
            content = content[:800] + "\n...[truncated]...\n" + content[-300:]
        lines.append(f"{role}: {content}")
    lines.append("[End of history]")
    lines.append("")
    return "\n".join(lines)


# -- Agent call ---------------------------------------------------------------
def collect_agent_response(prompt: str, session_id: str) -> tuple[str, str | None]:
    """Call the deployed AgentCore Runtime, collect all chunks, return (answer, error).

    Prepends plain-text conversation history so the agent maintains context across turns,
    including the confirmationToken needed for the write-confirmation flow.
    """
    arn = get_agent_arn()
    if not arn:
        return "", f"Stack `{STACK_NAME}` not found or not deployed."
    if not TENANT_TOKEN:
        return "", "TENANT_TOKEN not set in .env -- cannot authenticate."

    client = _boto_session().client("bedrock-agentcore")

    # Prepend history so the agent sees prior tool results and the Token: line
    history = _build_history_context(st.session_state.get("messages", []))
    full_prompt = history + prompt if history else prompt

    payload = {
        "prompt": full_prompt,
        "authToken": TENANT_TOKEN,
        "sessionId": session_id,
    }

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
                continue
            kind = event.get("type") if isinstance(event, dict) else None
            if kind == "chunk":
                chunks.append(event.get("content", ""))
            elif kind == "history":
                pass  # no longer used -- text-based history replaces this
            elif kind == "error":
                return "", event.get("content", "An error occurred.")
            elif kind == "done":
                break
        return _clean("".join(chunks)), None
    except Exception as exc:
        return "", str(exc)


# -- Page setup ---------------------------------------------------------------
st.set_page_config(
    page_title="Cync Collateral Agent",
    page_icon="🏦",
    layout="wide",
)

st.markdown("""
<style>
.block-container { max-width: 900px; padding-top: 2rem; }
.msg-time { font-size: 0.72rem; color: #888; margin-top: 4px; }
</style>
""", unsafe_allow_html=True)


# -- Sidebar ------------------------------------------------------------------
with st.sidebar:
    try:
        st.image(
            "https://www.cyncsoftware.com/wp-content/uploads/2023/01/cync-logo-horizontal.svg",
            use_container_width=True,
        )
    except Exception:
        st.markdown("### Cync LOS")

    st.markdown("## Collateral Agent")
    st.caption("Team 2 - Claude Sonnet 4.6")
    st.divider()

    if "session_id" not in st.session_state:
        st.session_state.session_id = f"{TEAM_PREFIX}-{uuid.uuid4()}"
    if "messages" not in st.session_state:
        st.session_state.messages = []

    arn = get_agent_arn()
    if arn:
        st.success("Agent Online", icon="✅")
        st.caption(f"`{arn[-30:]}`")
    else:
        st.error("Agent Offline", icon="❌")
        err = st.session_state.get("arn_error", "")
        if "ExpiredToken" in err or "expired" in err.lower():
            st.warning("SSO token expired -- run `aws sso login --profile poc-agents`")
        elif "NoCredentials" in err or "credential" in err.lower():
            st.warning("No AWS credentials -- set AWS_PROFILE=poc-agents in your terminal")
        elif err:
            st.caption(f"Error: {err}")
        else:
            st.caption(f"Deploy `{STACK_NAME}` or set AWS_PROFILE=poc-agents")

    st.caption(f"Session: `{st.session_state.session_id[:22]}...`")

    if st.button("New Conversation", use_container_width=True):
        st.session_state.session_id = f"{TEAM_PREFIX}-{uuid.uuid4()}"
        st.session_state.messages = []
        get_agent_arn.clear()
        st.session_state.pop("arn_error", None)
        st.rerun()

    if st.button("Retry Connection", use_container_width=True):
        get_agent_arn.clear()
        st.session_state.pop("arn_error", None)
        st.rerun()

    st.divider()
    st.markdown("**Quick actions:**")
    quick = [
        ("List types",        "Show me all collateral types"),
        ("View record",       "Show me collateral XYZ0045836COL"),
        ("List subtypes",     "What subtypes are under Equipment?"),
        ("Lien positions",    "What lien positions are available?"),
        ("Create type",       "Create a collateral type called Boat Equipment"),
        ("Update value",      "Update collateral XYZ0045836COL -- change the value to 175000"),
        ("Delete record",     "Delete collateral XYZ0045836COL"),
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


# -- Main chat ----------------------------------------------------------------
st.markdown("## Cync LOS -- Collateral Agent")
st.caption("Team 2 Capstone - Powered by Claude Sonnet 4.6 on AWS Bedrock AgentCore")

for msg in st.session_state.messages:
    role = "user" if msg["role"] == "user" else "assistant"
    with st.chat_message(role):
        # For assistant messages: hide the Token: line from display (security)
        # but keep it in session_state.messages for history context
        display = _hide_token_line(msg["content"]) if role == "assistant" else msg["content"]
        st.markdown(display)
        if msg.get("time"):
            st.markdown(
                f'<div class="msg-time">{msg["time"]}</div>',
                unsafe_allow_html=True,
            )

# -- Chat input ---------------------------------------------------------------
prefill = st.session_state.pop("prefill", "")
prompt = st.chat_input("Ask about collateral types, records, subtypes...") or prefill

if prompt:
    now = datetime.now().strftime("%H:%M:%S")

    with st.chat_message("user"):
        st.markdown(prompt)
        st.markdown(f'<div class="msg-time">{now}</div>', unsafe_allow_html=True)
    st.session_state.messages.append({"role": "user", "content": prompt, "time": now})

    with st.chat_message("assistant"):
        with st.spinner("Working on it..."):
            answer, error = collect_agent_response(prompt, st.session_state.session_id)

        if error:
            st.error(f"Error: {error}")
            final = f"Error: {error}"
        else:
            # Store FULL text (with Token: line) for history context
            # Display HIDDEN text (token stripped) for the user -- security
            final = answer  # full text goes to session_state
            st.markdown(_hide_token_line(answer))
            now_end = datetime.now().strftime("%H:%M:%S")
            st.markdown(f'<div class="msg-time">{now_end}</div>', unsafe_allow_html=True)

    st.session_state.messages.append({
        "role": "assistant",
        "content": final,
        "time": datetime.now().strftime("%H:%M:%S"),
    })


# -- Welcome ------------------------------------------------------------------
if not st.session_state.messages:
    with st.chat_message("assistant"):
        st.markdown("""
**Welcome to the Cync LOS Collateral Agent!**

I manage the full collateral lifecycle:

| What you can ask | Example |
|---|---|
| **List collateral types** | "Show me all collateral types" |
| **View a record** | "Show me collateral XYZ0045836COL" |
| **List subtypes** | "What subtypes are under Equipment?" |
| **Create a type** | "Create a collateral type called Boat Equipment" |
| **Update a record** | "Update collateral XYZ0045836COL -- set value to 175000" |
| **Delete a record** | "Delete collateral XYZ0045836COL" |

For **writes**, I always show a **preview first** and ask for your confirmation.
When confirming, just say **"Yes proceed"** or **"Confirm"**.
""")
