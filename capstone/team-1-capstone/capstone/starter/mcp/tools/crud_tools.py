"""Your capstone's write (CRUD) tools - one example create tool behind a confirmation gate.

Rules for every write tool:
- It NEVER writes on the first call. The first call returns a preview plus a confirmation token;
  the agent shows the preview, ends its turn, and only after the user says yes calls again with
  the same arguments and the token.
- The token is bound to the exact arguments, so changing anything needs a fresh confirmation.
- Same token/error/timeout rules as read_tools.py.

This is a simplified version of the real gate (collateral_agent_src/src/service/crud/cl_crud_tools.py
`_confirmation_gate`), which also binds the token to the user and the conversation turn so it is
rejected if used before the user has actually replied. Read it and explain the difference in your demo.

Production splits read and CRUD into two MCP servers (e.g. loan_agent_src/mcp/read and mcp/crud) so a
read-only client can attach without write tools. relationship_agent_src keeps both on one server in
tools/read and tools/crud - the layout this starter uses.
"""

import hashlib
import json
import logging
import os

import httpx

from mcp_instance import mcp
from tools.read_tools import TIMEOUT_SECONDS, _bare, _base_url, _friendly_error

logger = logging.getLogger(__name__)

# Lets tokens from one deployment fail on another. Not a secret store - see the real gate.
_GATE_SALT = os.environ.get("SERVICE_NAME", "bootcamp-capstone")


def confirmation_token(kind: str, args: dict) -> str:
    """A token bound to the action kind and its exact arguments."""
    canonical = json.dumps({"kind": kind, "args": args}, sort_keys=True, default=str)
    return hashlib.sha256(f"{_GATE_SALT}|{canonical}".encode()).hexdigest()[:16]


def confirmation_gate(kind: str, args: dict, token: str, preview: dict, action_text: str) -> dict | None:
    """Return a preview to show the user, or None when the write may proceed."""
    if token and token == confirmation_token(kind, args):
        return None
    return {
        "requiresConfirmation": True,
        "preview": preview,
        "confirmationToken": confirmation_token(kind, args),
        "instructions": (
            f"Nothing has been saved yet. Show the user these details, ask them to confirm they want to "
            f"{action_text}, and END YOUR TURN. Only after they confirm, call this tool again with the same "
            "arguments plus this confirmationToken. If they change anything, call again with the change to "
            "get a new preview. Never tell the user this is done before the tool says so."
            + (" The confirmationToken you sent does not match these details." if token else "")
        ),
    }


def _post(path: str, body: dict, auth_token: str) -> dict:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    try:
        response = httpx.post(f"{_base_url()}{path}", json=body,
                              headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        # A write that timed out may still have happened - never retry blindly.
        return {"error": "LOS did not answer in time. The change may or may not have been saved - check before retrying."}
    logger.info("POST %s -> %s", path, response.status_code)
    if response.status_code not in (200, 201):
        return _friendly_error(response.status_code, body.get("name", ""))
    return response.json()


# TODO: replace with your domain's first write tool (create / update / delete). Keep the shape:
#
# @mcp.tool()
# def create_<thing>(name: str, <fields>..., confirmationToken: str = "", auth_token: str = "") -> dict:
#     """Create a <thing>. Shows a preview first; writes only after the user confirms.
#
#     Use only when the user explicitly asks to create a <thing>. Do not use to update an existing one.
#     """
#     args = {"name": name, ...}                     # every user-visible field, nothing else
#     gate = confirmation_gate("create_<thing>", args, confirmationToken, preview=args,
#                              action_text=f"create the <thing> '{name}'")
#     if gate:
#         return gate
#     return _post("/<path>", args, auth_token)
