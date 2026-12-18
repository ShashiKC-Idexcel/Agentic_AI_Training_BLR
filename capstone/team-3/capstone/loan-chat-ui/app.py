"""Chat UI for the team-3 loan agent on AgentCore. It only calls the deployed agent, like the capstone's invoke.py.

    .venv/bin/chainlit run app.py --port 8001

Log in with CHAT_USERNAME / CHAT_PASSWORD from the .env next to this file. Chats are saved in chats.db, also here.
Everyone who logs in acts with the TENANT_TOKEN in the .env here, or else in the bootcamp .env, so run it only on your own machine.
"""

import asyncio
import hmac
import json
import os
import sqlite3
import sys
from pathlib import Path

import boto3
import chainlit as cl
from botocore.config import Config
from chainlit.data.sql_alchemy import SQLAlchemyDataLayer
from chainlit.element import ElementDict
from chainlit.step import StepDict
from dotenv import dotenv_values

CAPSTONE = os.environ.get("CAPSTONE_DIR", os.path.expanduser(
    "~/Developer/ml/cync-los-ai-agents-service/cync-agent-bootcamp/teams/team-3/capstone"))
sys.path.append(CAPSTONE)
from invoke import BOOTCAMP, agent_runtime_arn  # noqa: E402  (importing it also loads config.env and bootcamp.env)

REGION = os.environ["AWS_REGION"]
TEAM = os.environ["TEAM_PREFIX"]
ARN = agent_runtime_arn(boto3.client("cloudformation", region_name=REGION), f"{TEAM}-capstone")
# One attempt only: an automatic retry could create the same loan twice. Saving in LOS can take a minute.
CLIENT = boto3.client("bedrock-agentcore", region_name=REGION,
                      config=Config(read_timeout=300, retries={"total_max_attempts": 1}))


CHATS = Path(__file__).with_name("chats.db")
# Columns come from Chainlit's own types: it saves every field it has, and a missing column silently loses the message.
TABLES = {
    "users": ["identifier", "metadata", "createdAt"],
    "threads": ["createdAt", "name", "userId", "userIdentifier", "tags", "metadata"],
    "steps": [name for name in StepDict.__annotations__ if name not in ("id", "feedback")],
    "elements": [name for name in ElementDict.__annotations__ if name != "id"],
    "feedbacks": ["forId", "threadId", "value", "comment"],
}
with sqlite3.connect(CHATS) as db:
    for table, columns in TABLES.items():
        db.execute(f'CREATE TABLE IF NOT EXISTS {table} ("id" TEXT PRIMARY KEY, {", ".join(f"{chr(34)}{c}{chr(34)}" for c in columns)})')
CHATS.chmod(0o600)  # the chats hold borrower names and loan amounts


@cl.data_layer
def saved_chats():
    return SQLAlchemyDataLayer(conninfo=f"sqlite+aiosqlite:///{CHATS}")


@cl.password_auth_callback
def login(username: str, password: str):
    good = (hmac.compare_digest(username.encode(), os.environ["CHAT_USERNAME"].encode())
            and hmac.compare_digest(password.encode(), os.environ["CHAT_PASSWORD"].encode()))
    return cl.User(identifier=username) if good else None


@cl.on_chat_resume
async def reopen(_thread):
    """Nothing to restore: the agent session below comes from the chat's own id. Chainlit needs this to allow reopening."""


@cl.on_message
async def ask(message: cl.Message):
    # One AgentCore session per saved chat, so the agent still remembers it when the chat is reopened (for 7 days).
    session = f"{TEAM}-ui-{cl.context.session.thread_id}"
    # Read for every message: LOS tokens expire often, and this way a new one in .env works without a restart.
    # This folder's .env first, then the bootcamp .env that invoke.py uses.
    token = next((t for f in (Path(__file__).with_name(".env"), BOOTCAMP / ".env")
                  if (t := dotenv_values(f).get("TENANT_TOKEN"))), "")
    answer = cl.Message(content="")
    try:
        async with cl.Step(name="Thinking") as thinking:
            response = await asyncio.to_thread(
                CLIENT.invoke_agent_runtime, agentRuntimeArn=ARN, runtimeSessionId=session, qualifier="DEFAULT",
                payload=json.dumps({"prompt": message.content, "authToken": token, "sessionId": session}).encode())
            lines = response["response"].iter_lines(chunk_size=1)
            while (line := await asyncio.to_thread(next, lines, None)) is not None:
                text = line.decode().removeprefix("data:").strip()
                if not text:
                    continue
                event = json.loads(text)
                if event.get("type") == "thinking":
                    await thinking.stream_token(event.get("content") or "")
                elif event.get("type") in ("chunk", "error"):
                    await answer.stream_token(event.get("content") or "")
    except Exception as exc:  # noqa: BLE001 - show it in the chat, or the page just waits
        print(f"agent call failed: {exc}", file=sys.stderr)
        await answer.stream_token(f"\n\nCould not finish ({type(exc).__name__}). If you were saving something, check in "
                                  "LOS before trying again.")
    await answer.send()
