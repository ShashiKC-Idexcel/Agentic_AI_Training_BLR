"""Chat UI for your deployed capstone agent.

    streamlit run src/ui.py --server.address localhost

Run from the team folder. Same wiring as invoke.py: TEAM_PREFIX and TENANT_TOKEN from .env (or config.env),
AWS_REGION / AWS_PROFILE from bootcamp.env. Runs locally with your AWS credentials; keep it on localhost,
because the page uses your token and AWS session.
"""

import json
import os
import uuid
from pathlib import Path
from typing import Iterator

import boto3
import streamlit as st
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "setup" / "check_setup.py").exists())  # the team folder
load_dotenv(ROOT / "config.env")
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / "bootcamp.env")

REGION = os.environ.get("AWS_REGION", "us-east-1")
TEAM_PREFIX = os.environ.get("TEAM_PREFIX", "")
STACK = f"{TEAM_PREFIX}-capstone"


@st.cache_resource
def bedrock_client():
    return boto3.client("bedrock-agentcore", region_name=REGION)


@st.cache_data(ttl=300, show_spinner=False)
def agent_runtime_arn(stack: str) -> str:
    cfn = boto3.client("cloudformation", region_name=REGION)
    outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def new_session_id() -> str:
    return f"{TEAM_PREFIX}-{uuid.uuid4()}"  # AgentCore requires 33+ chars


def stream_events(arn: str, prompt: str, token: str, session_id: str) -> Iterator[dict]:
    payload = {"prompt": prompt, "authToken": token, "sessionId": session_id}
    response = bedrock_client().invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,
        qualifier="DEFAULT",
        payload=json.dumps(payload).encode(),
    )
    for line in response["response"].iter_lines():
        text = line.decode("utf-8").strip().removeprefix("data:").strip()
        if not text:
            continue
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            yield {"type": "chunk", "content": text}
            continue
        if isinstance(event, dict):
            yield event


st.set_page_config(page_title=f"{TEAM_PREFIX} capstone agent", page_icon="🤖")

SESSION_ID_MIN, SESSION_ID_MAX = 33, 256  # AgentCore runtimeSessionId length limits


def start_session(session_id: str) -> None:
    st.session_state.session_id = session_id
    st.session_state.session_input = session_id
    st.session_state.messages = []


def on_session_edit() -> None:
    edited = st.session_state.session_input.strip()
    if edited != st.session_state.session_id:
        start_session(edited)


if "session_id" not in st.session_state:
    start_session(new_session_id())

with st.sidebar:
    st.header("Settings")
    st.caption(f"Stack: `{STACK}` · Region: `{REGION}`")
    token = st.text_input(
        "Tenant token", value=os.environ.get("TENANT_TOKEN", ""), type="password",
        help="Defaults to TENANT_TOKEN from your .env. Expires within hours.",
    )
    show_thinking = st.toggle("Show thinking", value=True)
    st.text_input(
        "Session ID", key="session_input", on_change=on_session_edit,
        help=f"Paste an existing ID to continue that session ({SESSION_ID_MIN}-{SESSION_ID_MAX} chars). "
             "Changing it clears the chat shown here.",
    )
    session_valid = SESSION_ID_MIN <= len(st.session_state.session_id) <= SESSION_ID_MAX
    if not session_valid:
        st.error(f"Session ID must be {SESSION_ID_MIN}-{SESSION_ID_MAX} characters.")
    st.button("New conversation", use_container_width=True,
              on_click=lambda: start_session(new_session_id()))

st.title("Capstone agent")

if not TEAM_PREFIX:
    st.error("TEAM_PREFIX is not set - add it to .env in the team folder.")
    st.stop()

try:
    arn = agent_runtime_arn(STACK)
except Exception as exc:  # noqa: BLE001 - surface to the user, not a traceback
    st.error(f"Could not find AgentRuntimeArn for stack `{STACK}`: {exc}")
    st.stop()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if show_thinking and msg.get("thinking"):
            with st.expander("Thinking"):
                st.markdown(msg["thinking"])
        st.markdown(msg["content"])

if prompt := st.chat_input("Ask the agent…", disabled=not token or not session_valid):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        thinking_box = st.status("Working…", expanded=False) if show_thinking else None
        thinking_area = thinking_box.empty() if thinking_box else None
        answer_area = st.empty()
        thinking, answer = "", ""
        try:
            for event in stream_events(arn, prompt, token, st.session_state.session_id):
                kind = event.get("type")
                if kind == "chunk":
                    answer += event.get("content", "")
                    answer_area.markdown(answer + "▌")
                elif kind == "thinking":
                    thinking += event.get("content", "")
                    if thinking_area:
                        thinking_area.markdown(thinking)
                elif kind == "error":
                    answer += f"\n\n:red[{event.get('content', '')}]"
                elif kind == "done" and not answer:
                    answer = str(event.get("result", ""))
        except Exception as exc:  # noqa: BLE001
            answer += f"\n\n:red[Request failed: {exc}]"
        if thinking_box:
            thinking_box.update(label="Thinking", state="complete")
        answer_area.markdown(answer or "_(no response)_")

    st.session_state.messages.append({"role": "assistant", "content": answer, "thinking": thinking})

if not token:
    st.info("Set TENANT_TOKEN in your .env or paste a token in the sidebar to start chatting.")
