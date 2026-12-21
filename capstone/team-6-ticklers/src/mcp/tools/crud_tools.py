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
from tools.read_tools import TIMEOUT_SECONDS, _bare, _covenant_base, _friendly_error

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


def _write(method: str, path: str, body: dict | None, auth_token: str, record_label: str = "") -> dict:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    headers = {"Authorization": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    try:
        response = httpx.request(
            method,
            f"{_covenant_base()}{path}",
            json=body,
            headers=headers,
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.TimeoutException:
        # A write that timed out may still have happened - never retry blindly.
        return {"error": "LOS did not answer in time. The change may or may not have been saved - check before retrying."}
    logger.info("%s %s -> %s", method, path, response.status_code)
    if response.status_code not in (200, 201):
        return _friendly_error(response.status_code, record_label)
    return response.json()


@mcp.tool()
def create_tickler(
    payload: dict,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a tickler record in Cync LOS (`POST /ticklers`). Shows a preview first; writes only after confirmation.

    Required payload fields for `POST /ticklers`:
    - `ticklerName` (str)
    - `ticklerTypeId` (int/str)
    - `evaluationFrequency` (catalog ID string) and `evaluationFrequencyValue` (e.g. "Monthly")
    - `evaluationDate` (first due date, ISO/YYYY-MM-DD; `dueDate` is normalized to this) and `asOfDate`
    - `entityList`: `[{"entityId": "<id>"}]` (`entityId` is normalized to this)

    Use only when the user explicitly asks to create a tickler. Do not supply auth_token; it is injected automatically.
    """
    normalized = dict(payload or {})
    if "entityId" in normalized and "entityList" not in normalized:
        normalized["entityList"] = [{"entityId": normalized.pop("entityId")}]
    if "dueDate" in normalized and "evaluationDate" not in normalized:
        normalized["evaluationDate"] = normalized.pop("dueDate")
    if "evaluationDate" in normalized and not normalized.get("asOfDate"):
        normalized["asOfDate"] = normalized["evaluationDate"]

    for date_key in ("evaluationDate", "asOfDate", "endEvaluationDate"):
        val = str(normalized.get(date_key) or "").strip()
        if len(val) >= 10 and val[4] == "-" and val[7] == "-":
            yyyy, mm, dd = val[:10].split("-")
            normalized[date_key] = f"{mm}/{dd}/{yyyy}"

    for str_key in ("ticklerTypeId", "evaluationFrequency"):
        if normalized.get(str_key) is not None:
            normalized[str_key] = str(normalized[str_key])

    normalized.setdefault("loanList", [])
    normalized.setdefault("isInternalUse", False)
    normalized.setdefault("preparationMethod", None)
    normalized.setdefault("additionalInfo", "")
    normalized.setdefault("isBooked", False)
    normalized.setdefault("bookedLoanNumber", None)
    if not normalized["loanList"]:
        normalized.setdefault("isSourceCommitment", False)

    gate = confirmation_gate(
        "create_tickler",
        normalized,
        confirmationToken,
        preview=normalized,
        action_text="create this tickler",
    )
    if gate:
        return gate
    return _write("POST", "/ticklers", normalized, auth_token, str(normalized.get("ticklerName", "")))


@mcp.tool()
def update_tickler(
    tickler_id: str,
    payload: dict,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Update an existing tickler record in Cync LOS (`PUT /ticklers/{tickler_id}`). Shows a preview first.

    Use only when the user explicitly asks to update a tickler. Do not supply auth_token; it is injected automatically.
    """
    if not tickler_id:
        return {"error": "tickler_id is required."}
    args = {"ticklerId": tickler_id, "payload": dict(payload or {})}
    gate = confirmation_gate(
        "update_tickler",
        args,
        confirmationToken,
        preview=args,
        action_text=f"update tickler '{tickler_id}'",
    )
    if gate:
        return gate

    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    try:
        current_resp = httpx.request(
            "GET",
            f"{_covenant_base()}/ticklers/{tickler_id}",
            headers={"Authorization": token},
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time while reading the existing tickler."}
    if current_resp.status_code != 200:
        return _friendly_error(current_resp.status_code, tickler_id)

    current = current_resp.json()
    if isinstance(current, list) and current:
        current = current[0]
    merged = {**(current if isinstance(current, dict) else {}), **(payload or {})}
    return _write("PUT", f"/ticklers/{tickler_id}", merged, auth_token, tickler_id)


@mcp.tool()
def update_tickler_evaluation_comment(
    tickler_id: str,
    evaluation_id: str,
    comment: str,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Update the comment on a tickler evaluation (`PUT /ticklers/{tickler_id}/evaluations/{evaluation_id}/comment`).

    Shows a preview first; writes only after the user confirms. Do not supply auth_token; it is injected automatically.
    """
    if not tickler_id or not evaluation_id:
        return {"error": "tickler_id and evaluation_id are required."}
    args = {"ticklerId": tickler_id, "evaluationId": evaluation_id, "comment": comment}
    gate = confirmation_gate(
        "update_tickler_evaluation_comment",
        args,
        confirmationToken,
        preview=args,
        action_text=f"update comment on tickler '{tickler_id}' evaluation '{evaluation_id}'",
    )
    if gate:
        return gate
    return _write(
        "PUT",
        f"/ticklers/{tickler_id}/evaluations/{evaluation_id}/comment",
        {"comment": comment},
        auth_token,
        evaluation_id,
    )


@mcp.tool()
def delete_tickler(
    tickler_id: str,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Delete a tickler record in Cync LOS (`DELETE /ticklers/{tickler_id}`). Shows a preview first.

    Use only when the user explicitly asks to delete a tickler. Do not supply auth_token; it is injected automatically.
    """
    if not tickler_id:
        return {"error": "tickler_id is required."}
    args = {"ticklerId": tickler_id}
    gate = confirmation_gate(
        "delete_tickler",
        args,
        confirmationToken,
        preview=args,
        action_text=f"delete tickler '{tickler_id}'",
    )
    if gate:
        return gate
    return _write("DELETE", f"/ticklers/{tickler_id}", None, auth_token, tickler_id)
