"""
Rules for every write tool:
- NEVER write on the first request instead return a preview plus a confirmation token;
  the agent shows the preview, ends its turn, and only after the user says yes calls again with the same arguments and the token.
- The token is bound to the exact arguments, so changing anything needs a fresh confirmation.
- Same token/error/timeout rules as read_tools.py.

"""

import hashlib
import json
import logging
import os

from mcp_instance import mcp
from services import collateral_service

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


@mcp.tool()
def update_collateral(
    collateral_id: str,
    collateral_name: str = "",
    collateral_value: float | None = None,
    valuation_date: str = "",
    valuation_source: str = "",
    description: str = "",
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Update an existing collateral record. Shows a preview first; writes only after the user confirms.

    Use only when the user explicitly asks to change a collateral. Pass the collateral ID (format:
    [realm]0027727COL) and ONLY the fields that change; every other field (owners, address, type, subtype)
    is kept as it is. The first call changes nothing and returns requiresConfirmation with each field's
    current and new value and a confirmationToken: show it, ask the user to confirm, and END YOUR TURN.
    Only after they confirm, call again with the same arguments plus the token. Do not use to create a
    collateral, and never pass an entity ID or loan application number as the collateral ID.
    """
    changes = collateral_service.changed_fields(
        collateral_name=collateral_name,
        collateral_value=collateral_value,
        valuation_date=valuation_date,
        valuation_source=valuation_source,
        description=description,
    )
    if not changes:
        logger.info("update_collateral %s: no fields to change", collateral_id)
        return {"error": "Nothing to update - ask the user which fields to change."}

    current = collateral_service.get_record(collateral_id, auth_token)
    if "error" in current:
        logger.warning("update_collateral %s: could not read the record: %s", collateral_id, current["error"])
        return current

    name = current.get("collateralName") or collateral_id
    gate = confirmation_gate("update_collateral", {"collateral_id": collateral_id, **changes}, confirmationToken,
                             preview=collateral_service.update_preview(current, changes),
                             action_text=f"update the collateral '{name}'")
    if gate:
        logger.info("update_collateral %s: preview returned (fields=%s, token_sent=%s)",
                    collateral_id, sorted(changes), bool(confirmationToken))
        return gate

    logger.info("update_collateral %s: confirmed, writing fields=%s", collateral_id, sorted(changes))
    result = collateral_service.update_record(current, changes, auth_token)
    if not result.get("updated"):
        logger.warning("update_collateral %s: not updated: %s", collateral_id, result.get("error"))
        return result
    logger.info("update_collateral %s: updated", collateral_id)
    return {**result, "message": f"Collateral '{name}' updated successfully."}


@mcp.tool()
def delete_collateral(collateral_id: str, confirmationToken: str = "", auth_token: str = "") -> dict:
    """Permanently delete a collateral record. Cannot be undone. Shows a preview first; deletes only after the user confirms.

    Use only when the user explicitly asks to delete a collateral record (format: [realm]0027727COL). This is
    NOT unpledging or releasing collateral from a loan. The first call deletes nothing and returns
    requiresConfirmation with the record's details and a confirmationToken: show it, ask the user to
    confirm, and END YOUR TURN. The service refuses while the collateral is pledged to a loan; on
    deleted=false relay the reason and never claim it was deleted.
    """
    current = collateral_service.get_record(collateral_id, auth_token)
    if "error" in current:
        logger.warning("delete_collateral %s: could not read the record: %s", collateral_id, current["error"])
        return current

    name = current.get("collateralName") or collateral_id
    gate = confirmation_gate("delete_collateral", {"collateral_id": collateral_id}, confirmationToken,
                             preview=collateral_service.delete_preview(current),
                             action_text=f"permanently delete the collateral '{name}'")
    if gate:
        logger.info("delete_collateral %s: preview returned (token_sent=%s)", collateral_id, bool(confirmationToken))
        return gate

    logger.info("delete_collateral %s: confirmed, deleting", collateral_id)
    result = collateral_service.delete_record(collateral_id, auth_token)
    if not result.get("deleted"):
        logger.warning("delete_collateral %s: not deleted: %s", collateral_id, result.get("error"))
        return result
    logger.info("delete_collateral %s: deleted", collateral_id)
    return {**result, "message": f"Collateral '{name}' deleted successfully."}