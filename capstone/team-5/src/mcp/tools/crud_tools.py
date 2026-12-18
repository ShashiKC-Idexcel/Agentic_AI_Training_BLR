"""Commitment write tools (team-5 capstone): update a commitment, create and delete a debt class.

Rules for every write tool:
- It NEVER writes on the first call. The first call validates the input, returns a preview plus a
  confirmation token; the agent shows the preview, ends its turn, and only after the user says yes calls
  again with the same arguments and the token.
- The token is bound to the exact arguments, so changing anything needs a fresh confirmation.
- Same token/error/timeout rules as read_tools.py. A write that timed out is reported as
  "may or may not have been saved" - never retried blindly.

This is a simplified version of the real gate (collateral_agent_src/src/service/crud/cl_crud_tools.py
`_confirmation_gate`), which also binds the token to the user and the conversation turn so it is
rejected if used before the user has actually replied.

Endpoints and payloads follow loan_agent_src/src/service/crud/commitment_crud_tools.py
(_edit_commitment, _create_debt_class, _delete_debt_class).
"""

import hashlib
import json
import logging
import os
import re

import httpx

from mcp_instance import mcp
from tools.read_tools import _bare, _base_url, _friendly_error, _get, _seg, _unwrap, debt_structure

logger = logging.getLogger(__name__)

# Writes wait longer than reads (10 s): creating a commitment took LOS more than 10 s, our client gave up and reported
# "may or may not have been created" while LOS did create it. Stays below the agent's 120 s MCP tool timeout (60-90 s is the useful range).
WRITE_TIMEOUT_SECONDS = 90

# Lets tokens from one deployment fail on another. Not a secret store - see the real gate.
_GATE_SALT = os.environ.get("SERVICE_NAME", "bootcamp-capstone")

_DATE_RE = re.compile(r"^(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])/\d{4}$")

# catalogType values used by the debt class API (same as loan_agent_src _DEBT_CLASS_CATALOG_TYPES)
LIEN = "debt_class_default_lien_type"
PAYMENT = "debt_class_payment_sharing_basis"
RECOVERY = "debt_class_recovery_sharing_basis"
SUBORDINATION = "debt_class_subordination_rule"
_CATALOG_TYPES = (LIEN, PAYMENT, RECOVERY, SUBORDINATION)


# ---------------------------------------------------------------- the gate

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


# ---------------------------------------------------------------- HTTP

def _send(method: str, path: str, record_id: str, auth_token: str, body: dict | None = None) -> dict:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    try:
        response = httpx.request(method, f"{_base_url()}{path}", json=body,
                                 headers={"Authorization": token}, timeout=WRITE_TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        # A write that timed out may still have happened - never retry blindly.
        return {"error": "LOS did not answer in time. The change may or may not have been saved - "
                         "check with a read tool before retrying."}
    except httpx.HTTPError:
        return {"error": "Could not reach LOS - nothing was saved. Try again shortly."}
    logger.info("%s %s -> %s", method, path, response.status_code)
    if response.status_code not in (200, 201, 204):
        return _friendly_error(response.status_code, record_id)
    try:
        return {"status": "success", "result": _unwrap(response.json()) if response.content else None}
    except ValueError:
        return {"status": "success", "result": None}


def _error(message: str) -> dict:
    return {"error": message}


# ---------------------------------------------------------------- create_commitment

# The entity id format LOS uses for parties (e.g. XYZ0096241C / XYZ0082813I): letters, digits, ending in a letter.
_ENTITY_RE = re.compile(r"^[A-Za-z]{2,}\d+[A-Za-z]$")


@mcp.tool()
def create_commitment(
    commitment_name: str,
    proposed_commitment_amount: float,
    borrower_entity_id: str,
    relationship_manager_id: int,
    application_date: str,
    currency: str = "USD",
    is_debt_structure: bool = False,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a new commitment (credit facility) with one primary borrower. Shows a preview first; writes only after
    the user confirms. Returns the new commitment number.

    All five are mandatory in LOS (as in its Create Commitment form) - ask for any the user did not give:
    commitment_name: the name, at most 100 characters. proposed_commitment_amount: a positive number. borrower_entity_id: the primary
    borrower's ENTITY ID (e.g. XYZ0096241C) - not a name and not a commitment or loan number. relationship_manager_id:
    the relationship manager's numeric USER ID (e.g. 809). application_date: MM/DD/YYYY. currency: only USD.
    is_debt_structure: true only if the user wants structured debt (needed later for debt classes).
    Never fill in a value the user did not give - ask for it.

    Use only when the user explicitly asks to create a commitment. Do not use to change an existing commitment
    (update_commitment) or to add a loan.
    """
    name = (commitment_name or "").strip()
    entity = (borrower_entity_id or "").strip().upper()
    date = (application_date or "").strip()
    if not name:
        return _error("commitment_name is required - ask the user for it.")
    if len(name) > 100:                                     # the LOS form allows 100 characters
        return _error(f"commitment_name can be at most 100 characters (it is {len(name)}) - ask for a shorter name.")
    if proposed_commitment_amount is None or proposed_commitment_amount <= 0:
        return _error("proposed_commitment_amount must be a positive number.")
    if not _ENTITY_RE.match(entity):
        return _error("borrower_entity_id must be the borrower's entity ID (e.g. XYZ0096241C) - ask the user for it.")
    if not isinstance(relationship_manager_id, int) or relationship_manager_id <= 0:
        return _error("relationship_manager_id must be the relationship manager's numeric user ID - ask the user.")
    if not _DATE_RE.match(date):
        return _error("application_date must be in MM/DD/YYYY format.")
    if (currency or "").strip().upper() != "USD":
        return _error("Only USD commitments can be created here (the conversion rate is fixed at 1).")

    args = {"commitment_name": name, "proposed_commitment_amount": proposed_commitment_amount,
            "borrower_entity_id": entity, "relationship_manager_id": relationship_manager_id,
            "application_date": date, "currency": "USD", "is_debt_structure": bool(is_debt_structure)}
    preview = {"commitmentName": name, "proposedCommitmentAmount": proposed_commitment_amount, "currency": "USD",
               "primaryBorrowerEntityId": entity, "relationshipManagerUserId": relationship_manager_id,
               "applicationDate": date, "structuredDebt": bool(is_debt_structure)}
    gate = confirmation_gate("create_commitment", args, confirmationToken, preview=preview,
                             action_text=f"create the commitment '{name}'")
    if gate:
        return gate

    # Same body the LOS UI sends (captured from the browser): POST /loan/v2/loanrequests?iscommitment=true.
    payload = {
        "applicationDate": f"{date}, 05:30:00.000 AM",   # the UI's exact format for a date-only value
        "borrowers": [{"entityId": entity, "isPrimary": True}],
        "commConversionRate": 1,
        "commitmentName": name,
        "currency": "USD",
        "isDebtStructure": bool(is_debt_structure),
        "loans": [],
        "proposedCommitmentAmount": proposed_commitment_amount,
        "relationshipManager": relationship_manager_id,
    }
    result = _send("POST", "/loan/v2/loanrequests?iscommitment=true", name, auth_token, payload)
    if "error" in result:
        return result
    created = result.get("result") or {}
    number = created.get("commitmentNumber") if isinstance(created, dict) else None
    if not number:
        return _error("LOS accepted the request but returned no commitment number - check before creating again.")
    return {"status": "created", "commitmentNumber": number}   # the internal commitmentId is never shown


# ---------------------------------------------------------------- update_commitment

@mcp.tool()
def update_commitment(
    commitment_number: str,
    commitment_name: str = "",
    proposed_commitment_amount: float | None = None,
    currency: str = "",
    expiry_date: str = "",
    maturity_date: str = "",
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Update fields of an existing commitment. Shows a preview first; writes only after the user confirms.

    commitment_number is the commitment application number (e.g. XYZ0001234COMM). Pass only the fields the
    user asked to change: commitment_name, proposed_commitment_amount (a positive number), currency (3-letter
    code, e.g. USD), expiry_date and maturity_date (MM/DD/YYYY). Never fill in a value the user did not give.

    Use only when the user explicitly asks to change a commitment. Do not use to create a commitment or to
    change loans or debt classes. Call get_commitment first so the preview can show current values.
    """
    number = (commitment_number or "").strip()
    if not number:
        return _error("Commitment number is required - ask the user for it.")

    changes: dict = {}
    if commitment_name.strip():
        changes["commitmentName"] = commitment_name.strip()
    if proposed_commitment_amount is not None:
        if proposed_commitment_amount <= 0:
            return _error("proposed_commitment_amount must be a positive number.")
        changes["proposedCommitmentAmount"] = proposed_commitment_amount
    if currency.strip():
        if not re.fullmatch(r"[A-Za-z]{3}", currency.strip()):
            return _error("currency must be a 3-letter code such as USD.")
        changes["currency"] = currency.strip().upper()
    for field, value in (("expiryDate", expiry_date), ("maturityDate", maturity_date)):
        if value.strip():
            if not _DATE_RE.match(value.strip()):
                return _error(f"{field} must be in MM/DD/YYYY format.")
            changes[field] = value.strip()
    if not changes:
        return _error("No change given - ask the user which field to update and the new value.")

    args = {"commitment_number": number, **changes}
    gate = confirmation_gate("update_commitment", args, confirmationToken,
                             preview={"commitmentNumber": number, "changes": changes},
                             action_text=f"update commitment {number}")
    if gate:
        return gate
    result = _send("PUT", f"/loan/commitment/{_seg(number)}", number, auth_token, changes)
    if "error" in result:
        return result
    return {"status": "updated", "commitmentNumber": number, "changes": changes}


# ---------------------------------------------------------------- debt class catalogs

def _catalogs(auth_token: str) -> dict:
    """Debt class catalogs keyed by catalogType: {type: [{"catalogId", "catalogValue"}, ...]}."""
    raw = _unwrap(_get(f"/loanproducts/catalog?catalogType={','.join(_CATALOG_TYPES)}", "catalog", auth_token))
    if isinstance(raw, dict) and "error" in raw:
        return raw
    result = {t: [] for t in _CATALOG_TYPES}
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and item.get("catalogType") in result:
                result[item["catalogType"]].append(item)
    elif isinstance(raw, dict):
        for t in _CATALOG_TYPES:
            if isinstance(raw.get(t), list):
                result[t] = raw[t]
    return result


def resolve_catalog(value: str, items: list, field: str) -> tuple[object, str] | dict:
    """Name or id -> (catalogId, catalogValue). Exact id, exact name, then a single partial match.

    Returns an {"error": ...} listing the options when nothing or more than one value matches.
    """
    text = (value or "").strip()
    for item in items:
        if str(item.get("catalogId")) == text:
            return item["catalogId"], str(item.get("catalogValue", ""))
    exact = [i for i in items if str(i.get("catalogValue", "")).strip().lower() == text.lower()]
    partial = exact or [i for i in items if text.lower() in str(i.get("catalogValue", "")).lower()]
    if len(partial) == 1:
        return partial[0]["catalogId"], str(partial[0].get("catalogValue", ""))
    options = ", ".join(str(i.get("catalogValue")) for i in (partial if len(partial) > 1 else items)[:10])
    reason = "matches more than one value" if len(partial) > 1 else "is not a known value"
    return _error(f"{field} '{value}' {reason}. Ask the user to choose one of: {options or 'none available'}.")


# ---------------------------------------------------------------- create_debt_class

@mcp.tool()
def create_debt_class(
    commitment_number: str,
    class_name: str,
    rank: int,
    default_lien_type: str,
    payment_sharing_basis: str,
    recovery_sharing_basis: str,
    subordination_rule: str = "",
    notes: str = "",
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a debt class (tranche) on a commitment's debt structure. Shows a preview first; writes only after
    the user confirms.

    commitment_number is the commitment application number (e.g. XYZ0001234COMM); the commitment must have a
    debt structure. class_name e.g. "First Out"; rank is a positive integer (1 = most senior).
    default_lien_type, payment_sharing_basis, recovery_sharing_basis and the optional subordination_rule take
    the catalog value names (e.g. "First Lien Secured", "Pro-rata by Outstanding"); if one is unknown the tool
    lists the valid choices. Never fill in a value the user did not give - ask.

    Use only when the user explicitly asks to add a debt class. Do not use to change an existing class or to
    change the commitment itself.
    """
    number = (commitment_number or "").strip()
    name = (class_name or "").strip()
    if not number or not name:
        return _error("commitment_number and class_name are required - ask the user for them.")
    if not isinstance(rank, int) or rank < 1:
        return _error("rank must be a positive whole number (1 = most senior).")

    structure = debt_structure(number, auth_token)
    if "error" in structure:
        return structure
    if not structure.get("debtStructureId"):
        return _error(structure["message"])

    catalogs = _catalogs(auth_token)
    if "error" in catalogs:
        return catalogs
    resolved = {}
    wanted = [(LIEN, "default_lien_type", default_lien_type), (PAYMENT, "payment_sharing_basis", payment_sharing_basis),
              (RECOVERY, "recovery_sharing_basis", recovery_sharing_basis)]
    if subordination_rule.strip():
        wanted.append((SUBORDINATION, "subordination_rule", subordination_rule))
    for catalog_type, field, value in wanted:
        if not (value or "").strip():
            return _error(f"{field} is required - ask the user for it.")
        match = resolve_catalog(value, catalogs[catalog_type], field)
        if isinstance(match, dict):
            return match
        resolved[field] = match

    args = {"commitment_number": number, "class_name": name, "rank": rank,
            **{field: cid for field, (cid, _) in resolved.items()}, "notes": notes.strip()}
    preview = {"commitmentNumber": number, "className": name, "rank": rank,
               **{field: label for field, (_, label) in resolved.items()}, "notes": notes.strip() or "none"}
    existing_ranks = [c.get("rank") for c in structure["debtClasses"] if isinstance(c, dict)]
    if rank in existing_ranks:
        preview["note"] = f"Another debt class already has rank {rank}; they will rank equally (pari passu)."

    gate = confirmation_gate("create_debt_class", args, confirmationToken, preview=preview,
                             action_text=f"create debt class '{name}' on commitment {number}")
    if gate:
        return gate

    payload = {
        "debt_class_name": name,
        "rank": rank,
        "default_lien_type": resolved["default_lien_type"][0],
        "payment_sharing_basis": resolved["payment_sharing_basis"][0],
        "recovery_sharing_basis": resolved["recovery_sharing_basis"][0],
        "subordination_rule": resolved["subordination_rule"][0] if "subordination_rule" in resolved else None,
        "notes": notes.strip() or None,
    }
    result = _send("POST", f"/loanproducts/debtstructure/{_seg(structure['debtStructureId'])}/debtclass",
                   number, auth_token, payload)
    if "error" in result:
        return result
    return {"status": "created", "commitmentNumber": number, "className": name, "result": result["result"]}


# ---------------------------------------------------------------- delete_debt_class

@mcp.tool()
def delete_debt_class(commitment_number: str, debt_class_id: str, confirmationToken: str = "",
                      auth_token: str = "") -> dict:
    """Delete one debt class from a commitment's debt structure. Shows a preview first; deletes only after the
    user confirms.

    commitment_number is the commitment application number; debt_class_id comes from
    get_commitment_debt_structure (never guess it). Use only when the user explicitly asks to delete a debt
    class. The preview warns when loans are linked to the class.
    """
    number = (commitment_number or "").strip()
    class_id = str(debt_class_id or "").strip()
    if not number or not class_id:
        return _error("commitment_number and debt_class_id are required - get the id from "
                      "get_commitment_debt_structure.")

    structure = debt_structure(number, auth_token)
    if "error" in structure:
        return structure
    if not structure.get("debtStructureId"):
        return _error(structure["message"])
    match = next((c for c in structure["debtClasses"]
                  if isinstance(c, dict) and str(c.get("debtClassId", c.get("debt_class_id"))) == class_id), None)
    if match is None:
        return _error(f"Not found: no debt class {class_id} on commitment {number}.")

    linked = match.get("loans") or []
    preview = {"commitmentNumber": number, "debtClassId": class_id,
               "className": match.get("debtClassName", match.get("debt_class_name")), "rank": match.get("rank")}
    if linked:
        preview["warning"] = f"{len(linked)} loan(s) are linked to this debt class."

    args = {"commitment_number": number, "debt_class_id": class_id}
    gate = confirmation_gate("delete_debt_class", args, confirmationToken, preview=preview,
                             action_text=f"delete debt class {class_id} from commitment {number}")
    if gate:
        return gate
    result = _send("DELETE", f"/loanproducts/debtstructure/{_seg(structure['debtStructureId'])}/debtclass/"
                             f"{_seg(class_id)}", class_id, auth_token)
    if "error" in result:
        return result
    return {"status": "deleted", "commitmentNumber": number, "debtClassId": class_id}
