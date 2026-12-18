"""Shared agent code for the Gradio UI (ui/gradio_app.py), run_evals.py and the smoke tests. No web server here.

- Token: tenant_token() reads TENANT_TOKEN from the bootcamp .env on every call (a fresh token works without a
  restart); token_minutes_left() reads only its exp claim. The token never goes to the browser or into a log.
- local_events():    the agent runs on this laptop, with the capstone system prompt and AuthTokenHook, tools from
                     the local MCP server (python mcp/server.py -> http://localhost:8000/mcp, MCP_URL to change).
- deployed_events(): calls the deployed Agent Runtime of stack <TEAM_PREFIX>-capstone, like invoke.py.
Both yield plain event dicts: thinking / chunk / tool / tool_result / error / done. Tool arguments never include
auth_token, and a tool result is reduced to a short status (preview / error / ok / updated...).
"""

import asyncio
import base64
import json
import os
import sys
import time
import uuid
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ReadTimeoutError
from dotenv import dotenv_values, load_dotenv

CAPSTONE = Path(__file__).resolve().parents[1]
BOOTCAMP = next(p for p in CAPSTONE.parents if (p / "setup" / "check_setup.py").exists())
SERVICE_REPO = BOOTCAMP.parent
load_dotenv(CAPSTONE / "config.env")
load_dotenv(BOOTCAMP / ".env")
load_dotenv(BOOTCAMP / "bootcamp.env")

MCP_URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")
HIDDEN_ARGS = {"auth_token", "authToken"}


# ---------------------------------------------------------------- token (server side only)

def tenant_token() -> str:
    """The bare tenant JWT from .env, read fresh each call."""
    token = (dotenv_values(BOOTCAMP / ".env").get("TENANT_TOKEN") or "").strip().strip('"').strip("'")
    return token[7:].strip() if token.lower().startswith("bearer ") else token


def token_minutes_left(token: str) -> float | None:
    """Minutes until the JWT expires (None if it can't be read). Reads only the exp claim."""
    try:
        claims = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
        return round((claims["exp"] - time.time()) / 60, 1)
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- event helpers (shared by both modes)

def tool_result_status(text: str) -> dict:
    """Short status of a tool result for the page: preview / error / ok - never the full payload."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return {"status": "ok"}
    if isinstance(data, dict):
        if data.get("requiresConfirmation"):
            return {"status": "preview"}
        if "error" in data:
            return {"status": "error", "detail": str(data["error"])[:200]}
        if "status" in data:
            return {"status": str(data["status"])}
    return {"status": "ok"}


def events_from_message(message: dict, tool_names: dict) -> list[dict]:
    """Turn a finished Strands message into page events: tool calls (assistant) and tool results (user)."""
    out = []
    for block in message.get("content", []):
        if "toolUse" in block:
            use = block["toolUse"]
            tool_names[use.get("toolUseId")] = use.get("name")
            args = {k: v for k, v in (use.get("input") or {}).items() if k not in HIDDEN_ARGS}
            out.append({"type": "tool", "name": use.get("name"), "input": args})
        elif "toolResult" in block:
            res = block["toolResult"]
            text = " ".join(c.get("text", "") for c in res.get("content", []) if isinstance(c, dict))
            out.append({"type": "tool_result", "name": tool_names.get(res.get("toolUseId"), "tool"),
                        **tool_result_status(text)})
    return out


def parse_runtime_line(raw: bytes | str) -> dict | None:
    """One line of the deployed runtime's stream -> a page event (or None to skip)."""
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    text = text.strip().removeprefix("data:").strip()
    if not text:
        return None
    try:
        event = json.loads(text)
    except json.JSONDecodeError:
        return {"type": "chunk", "content": text}
    if isinstance(event, dict) and event.get("type") in ("thinking", "chunk", "done", "error"):
        return {"type": event["type"], "content": event.get("content", "")}
    return None


# ---------------------------------------------------------------- local mode

class LocalAgents:
    """One MCP connection for the UI process, one Strands agent (with its conversation) per chat session.

    Defaults: the local MCP server, the capstone system prompt and AuthTokenHook (the same hook as agent/main.py).
    """

    def __init__(self, mcp_url=lambda: MCP_URL, headers=lambda: None,
                 prompt_path: Path = CAPSTONE / "agent" / "prompts" / "system_prompt.txt", auth_hook: bool = True):
        self._client = None
        self._tools = None
        self._agents: dict[str, object] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._mcp_url, self._headers = mcp_url, headers
        self._prompt_path, self._auth_hook = prompt_path, auth_hook

    def _connect(self):
        if self._tools is not None:
            return
        from mcp.client.streamable_http import streamablehttp_client
        from strands.tools.mcp import MCPClient

        url, headers = self._mcp_url(), self._headers()
        client = MCPClient(lambda: streamablehttp_client(url, headers=headers))
        client.__enter__()          # kept open for the life of the UI process
        self._client, self._tools = client, client.list_tools_sync()

    def _model(self):
        from strands.models import BedrockModel

        creds = boto3.client("sts", region_name=os.environ["AWS_REGION"]).assume_role(
            RoleArn=os.environ["CROSS_ACCOUNT_ROLE"],
            RoleSessionName=f"capstone-ui-{os.environ.get('PARTICIPANT', 'local')}",
        )["Credentials"]
        session = boto3.Session(aws_access_key_id=creds["AccessKeyId"], aws_secret_access_key=creds["SecretAccessKey"],
                                aws_session_token=creds["SessionToken"], region_name=os.environ["AWS_REGION"])
        return BedrockModel(model_id=os.environ["MODEL_ID"], boto_session=session,
                            guardrail_id=os.environ["GUARDRAIL_ID"], guardrail_version=os.environ["GUARDRAIL_VERSION"])

    def agent(self, session_id: str):
        if session_id not in self._agents:
            sys.path.insert(0, str(SERVICE_REPO / "shared" / "python" / "los_agents_common"))
            from los_agents_common.agentcore.hooks import AuthTokenHook
            from strands import Agent

            self._connect()
            prompt = self._prompt_path.read_text(encoding="utf-8")
            self._agents[session_id] = Agent(
                model=self._model(), tools=self._tools, system_prompt=prompt, callback_handler=None,
                hooks=[AuthTokenHook(inject_snake_case=True)] if self._auth_hook else [],   # same hook as agent/main.py
            )
        return self._agents[session_id]

    def lock(self, session_id: str) -> asyncio.Lock:
        return self._locks.setdefault(session_id, asyncio.Lock())

    def forget(self, session_id: str) -> None:
        self._agents.pop(session_id, None)
        self._locks.pop(session_id, None)


LOCAL = LocalAgents()


AWS_LOGIN_ERRORS = ("TokenRetrievalError", "SSOTokenLoadError", "UnauthorizedSSOTokenError", "ExpiredToken",
                    "NoCredentialsError", "ExpiredTokenException")


def start_error(exc: Exception) -> str:
    """Name the fix for the usual start-up failures."""
    name = type(exc).__name__
    if name in AWS_LOGIN_ERRORS or "ExpiredToken" in str(exc):
        return f"AWS login expired ({name}). Run: aws sso login --profile poc-agents - then send again."
    if "AccessDenied" in str(exc):
        return f"AWS access denied ({name}) assuming CROSS_ACCOUNT_ROLE - check the role with the trainer."
    return f"Could not start the local agent ({name}). Is the MCP server running at {MCP_URL}?"


async def _agent_events(agents: LocalAgents, message: str, session_id: str, invocation_state: dict, on_start_error):
    yield {"type": "thinking", "content": "Working on it..."}
    try:
        agent = agents.agent(session_id)
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "content": on_start_error(exc)}
        return
    tool_names: dict = {}
    async with agents.lock(session_id):
        try:
            async for event in agent.stream_async(message, invocation_state=invocation_state):
                if "data" in event and isinstance(event["data"], str):
                    yield {"type": "chunk", "content": event["data"]}
                elif isinstance(event.get("message"), dict):
                    for item in events_from_message(event["message"], tool_names):
                        yield item
        except Exception as exc:  # noqa: BLE001 - never a stack trace to the page
            yield {"type": "error", "content": f"Agent error: {type(exc).__name__}: {str(exc)[:200]}"}
            return
    yield {"type": "done"}


async def local_events(message: str, session_id: str):
    """The local agent's answer as event dicts (used by ui/gradio_app.py and run_evals.py)."""
    async for event in _agent_events(LOCAL, message, session_id, {"authToken": tenant_token()}, start_error):
        yield event


# ---------------------------------------------------------------- deployed mode

# The stream can go quiet for over a minute (cold start, tool load, model, LOS): boto3's 60 s default read timeout
# raised ReadTimeoutError. Retries off: a retried InvokeAgentRuntime would send the same turn (maybe a write) again.
RUNTIME_CONFIG = Config(connect_timeout=10, read_timeout=300, retries={"max_attempts": 1})


def runtime_arn() -> str:
    stack = f"{os.environ['TEAM_PREFIX']}-capstone"
    outputs = boto3.client("cloudformation", region_name=os.environ["AWS_REGION"]).describe_stacks(
        StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def deployed_events(message: str, session_id: str):
    """The deployed agent's answer as event dicts, like invoke.py (used by ui/gradio_app.py and run_evals.py)."""
    yield {"type": "thinking", "content": "Calling the deployed agent..."}
    try:
        response = boto3.client("bedrock-agentcore", region_name=os.environ["AWS_REGION"],
                                config=RUNTIME_CONFIG).invoke_agent_runtime(
            agentRuntimeArn=runtime_arn(), runtimeSessionId=session_id, qualifier="DEFAULT",
            payload=json.dumps({"prompt": message, "authToken": tenant_token(), "sessionId": session_id}).encode(),
        )
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "content": f"Deployed agent not reachable: {type(exc).__name__}. "
                                           "Is the stack deployed and are you logged in to AWS?"}
        return
    try:
        for line in response["response"].iter_lines():
            event = parse_runtime_line(line)
            if event:
                yield event
    except ReadTimeoutError:
        yield {"type": "error", "content": "The deployed agent sent nothing for 5 minutes. If you asked for a change, "
                                           "it may or may not have been saved - check with a read question before "
                                           "trying again."}


def new_session_id() -> str:
    return f"{os.environ.get('TEAM_PREFIX', 'team')}-{uuid.uuid4()}"   # 33+ chars, as AgentCore needs
