"""Chat UI for the LOCAL team-4 covenant agent (local/local_agent.py). Demo only - not deployed.

    ./local/run_local.sh                                   # terminal 1: MCP server + agent
    ../../../.venv/bin/streamlit run local/ui.py           # terminal 2: opens http://localhost:8501

Streams the agent's thinking / chunk / done events. Keeps one session id per browser tab, so
"Yes, go ahead" after a write preview confirms it. The tenant token is read from the bootcamp .env
on every message (so a refreshed token is picked up) and is never shown.
"""

import json
import os
import uuid
from pathlib import Path

import boto3
import requests
import streamlit as st
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
BOOTCAMP = next(p for p in HERE.parents if (p / "setup" / "check_setup.py").exists())
AGENT_URL = os.environ.get("LOCAL_AGENT_URL", f"http://localhost:{os.environ.get('AGENT_PORT', '8080')}/invocations")
CONFIG = dotenv_values(HERE.parent / "config.env")
SHARED = dotenv_values(BOOTCAMP / "bootcamp.env")
STACK = f"{CONFIG.get('TEAM_PREFIX', 'team-4')}-capstone"
REGION = SHARED.get("AWS_REGION") or "us-east-1"
PROFILE = os.environ.get("AWS_PROFILE") or SHARED.get("AWS_PROFILE") or "poc-agents"


@st.cache_resource
def deployed_client():
    """bedrock-agentcore client + the deployed AgentRuntimeArn from the stack outputs (same as invoke.py)."""
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    outputs = session.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"][0]["Outputs"]
    arn = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")
    return session.client("bedrock-agentcore"), arn


def tenant_token() -> str:
    return (dotenv_values(BOOTCAMP / ".env").get("TENANT_TOKEN") or "").strip()


def _lines(prompt: str, session_id: str, mode: str):
    payload = {"prompt": prompt, "authToken": tenant_token(), "sessionId": session_id}
    if mode == "Deployed (AWS)":
        client, arn = deployed_client()
        response = client.invoke_agent_runtime(agentRuntimeArn=arn, runtimeSessionId=session_id,
                                               qualifier="DEFAULT", payload=json.dumps(payload).encode())
        yield from response["response"].iter_lines()
    else:
        with requests.post(AGENT_URL, json=payload, stream=True, timeout=300) as response:
            response.raise_for_status()
            yield from response.iter_lines()


def stream_answer(prompt: str, session_id: str, thinking_box, mode: str):
    """Yield answer chunks as they arrive; show thinking text in its own box."""
    thinking = ""
    for line in _lines(prompt, session_id, mode):
        text = line.decode("utf-8").strip().removeprefix("data:").strip()
        if not text:
            continue
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            continue
        kind = event.get("type") if isinstance(event, dict) else None
        if kind == "chunk":
            yield event.get("content", "")
        elif kind == "thinking":
            thinking += event.get("content", "")
            thinking_box.caption(thinking[-600:])
        elif kind == "error":
            yield f"\n\n**Error:** {event.get('content', '')}"


st.set_page_config(page_title="Team-4 Covenant Assistant", page_icon="📄")
st.title("📄 Covenant Assistant")
st.caption("Team-4 capstone · Sonnet 4.6 (cross-account) · covenant MCP tools · real LOS data")
mode = st.sidebar.radio("Agent", ["Deployed (AWS)", "Local"], help="Deployed = team-4-capstone runtime in AWS. Local = ./local/run_local.sh")

if "session_id" not in st.session_state:
    st.session_state.session_id = f"team-4-ui-{uuid.uuid4()}"
    st.session_state.messages = []

with st.sidebar:
    st.subheader("Try")
    examples = [
        "List the covenants for entity XYZ0119427C",
        "What comments are on covenant 1027501?",
        "What evaluation frequencies can a covenant have?",
        "Approve covenant 1027501 for me.",
        "What's the status?",
    ]
    picked = None
    for ex in examples:
        if st.button(ex, use_container_width=True):
            picked = ex
    st.divider()
    st.caption(f"Agent: **{mode}**" + (f" (`{STACK}`)" if mode == "Deployed (AWS)" else f" ({AGENT_URL})"))
    st.caption(f"Session: `{st.session_state.session_id[-12:]}`")
    st.caption("Token: " + ("loaded from .env" if tenant_token() else "**missing** - add TENANT_TOKEN to .env"))
    if st.button("New conversation", use_container_width=True):
        st.session_state.session_id = f"team-4-ui-{uuid.uuid4()}"
        st.session_state.messages = []
        st.rerun()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask about covenants, comments or catalog values...") or picked
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        thinking_box = st.empty()
        try:
            answer = st.write_stream(stream_answer(prompt, st.session_state.session_id, thinking_box, mode))
        except requests.ConnectionError:
            answer = f"Can't reach the local agent at {AGENT_URL}. Start it with `./local/run_local.sh`."
            st.error(answer)
        except Exception as exc:  # noqa: BLE001 - AWS login expired, stack missing, ...
            answer = f"Deployed agent call failed: {type(exc).__name__}. Run `aws sso login --profile {PROFILE}`."
            st.error(answer)
        thinking_box.empty()
    st.session_state.messages.append({"role": "assistant", "content": answer if isinstance(answer, str) else "".join(answer)})
