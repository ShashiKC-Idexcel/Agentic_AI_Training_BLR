"""Streamlit demo UI for the Team-6 Cync LOS Tickler Agent.

Run from teams/team-6/capstone/:
    streamlit run app.py
"""

import json
import os
import uuid
from pathlib import Path

import boto3
import streamlit as st
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
# The cync-agent-bootcamp folder if present; BOOTCAMP_ROOT overrides; otherwise this project's root.
BOOTCAMP = Path(os.environ["BOOTCAMP_ROOT"]) if os.environ.get("BOOTCAMP_ROOT") else next(
    (p for p in HERE.parents if (p / "setup" / "check_setup.py").exists()), HERE.parent
)


def load_config() -> tuple[str, str, str]:
    load_dotenv(BOOTCAMP / ".env", override=True)
    load_dotenv(BOOTCAMP / "bootcamp.env")
    load_dotenv(HERE / "config.env", override=True)
    region = os.environ["AWS_REGION"]
    prefix = os.environ["TEAM_PREFIX"]
    token = os.environ.get("TENANT_TOKEN", "")
    return region, f"{prefix}-capstone", token


@st.cache_resource
def get_runtime_arn(region: str, stack: str) -> str:
    cfn = boto3.client("cloudformation", region_name=region)
    outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def stream_agent(arn: str, region: str, session_id: str, prompt: str, token: str):
    client = boto3.client("bedrock-agentcore", region_name=region)
    payload = {"prompt": prompt, "authToken": token, "sessionId": session_id}
    response = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,
        qualifier="DEFAULT",
        payload=json.dumps(payload).encode(),
    )
    for line in response["response"].iter_lines():
        text = line.decode("utf-8").strip()
        if not text:
            continue
        text = text.removeprefix("data:").strip()
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


st.set_page_config(page_title="Team-6 Tickler Agent", page_icon="📋", layout="wide")
st.title("Cync LOS Tickler Assistant (Team-6 Capstone)")

region, stack, env_token = load_config()
prefix = stack.removesuffix("-capstone")

if "session_id" not in st.session_state:
    st.session_state.session_id = f"{prefix}-{uuid.uuid4()}"
if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.subheader("Connection")
    st.code(f"Stack: {stack}\nRegion: {region}\nSession: {st.session_state.session_id}")
    if st.button("New Session", use_container_width=True):
        st.session_state.session_id = f"{prefix}-{uuid.uuid4()}"
        st.session_state.messages = []
        st.rerun()

    token_override = st.text_input(
        "TENANT_TOKEN override (optional)",
        type="password",
        help="Leave blank to use TENANT_TOKEN from cync-agent-bootcamp/.env",
    )
    active_token = (token_override or env_token).strip()
    st.caption(f"Token loaded: {'Yes' if active_token else 'No'}")

    st.divider()
    st.subheader("Demo Quick Prompts")
    quick_prompts = [
        "List Past Due ticklers for entity XYZ0058924I",
        "Get tickler 1012501 and tell me if it is a regular tickler or a portal tickler task",
        "Browse ticklers for entity XYZ0058924I with allHistory true and startRow 0, endRow 5",
        "Show comments for evaluation 30367053",
        "Create a tickler named 'POC Demo Tickler' for entity XYZ0058924I with evaluationFrequency Monthly and dueDate 2026-03-15T00:00:00.000Z",
        "Update tickler 1012501 to set evaluationFrequency to Monthly and dueDate to 2026-02-15T00:00:00.000Z",
        "Change evaluationFrequency to Quarterly and dueDate to 2026-03-01T00:00:00.000Z",
        "Update the comment on tickler 1012501 evaluation 30367053 to 'Verified in POC demo'",
        "Delete tickler 1012501",
        "Yes, go ahead",
    ]
    for qp in quick_prompts:
        if st.button(qp, use_container_width=True):
            st.session_state.pending_prompt = qp

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg.get("thinking"):
            with st.expander("Thinking", expanded=False):
                st.text(msg["thinking"])
        st.markdown(msg["content"])

prompt = st.chat_input("Ask about ticklers or request a create/update/delete...")
if not prompt and "pending_prompt" in st.session_state:
    prompt = st.session_state.pop("pending_prompt")

if prompt:
    if not active_token:
        st.error("TENANT_TOKEN is empty. Set it in cync-agent-bootcamp/.env or the sidebar.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        thinking_box = st.status("Working on it...", expanded=True)
        answer_placeholder = st.empty()
        thinking_parts: list[str] = []
        answer_parts: list[str] = []
        error_msg = ""

        try:
            arn = get_runtime_arn(region, stack)
            for event in stream_agent(arn, region, st.session_state.session_id, prompt, active_token):
                kind = event.get("type")
                content = event.get("content", "")
                if kind == "thinking":
                    thinking_parts.append(content)
                    thinking_box.write(content.strip())
                elif kind == "chunk":
                    answer_parts.append(content)
                    answer_placeholder.markdown("".join(answer_parts))
                elif kind == "error":
                    error_msg = content
                    st.error(error_msg)
                elif kind == "done":
                    thinking_box.update(label="Complete", state="complete", expanded=False)
        except Exception as exc:
            error_msg = str(exc)
            thinking_box.update(label="Failed", state="error", expanded=False)
            st.error(f"Invocation failed: {error_msg}")

        final_text = "".join(answer_parts) or error_msg
        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": final_text,
                "thinking": "".join(thinking_parts),
            }
        )
