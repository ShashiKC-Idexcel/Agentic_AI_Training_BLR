"""Team 3 Capstone - Loan Domain CRUD Tools

3 write tools for the Loan domain, each behind a confirmation gate:
1. update_loan_general_info - Update general fields (maturity date, loan number, etc.)
2. create_loan_record       - Create a new loan record
3. withdraw_loan            - Withdraw an in-process loan

Rules for every write tool:
- It NEVER writes on the first call. The first call returns a preview plus a confirmation token;
  the agent shows the preview, ends its turn, and only after the user says yes calls again with
  the same arguments and the token.
- The token is bound to the exact arguments, so changing anything needs a fresh confirmation.
- Same token/error/timeout rules as read_tools.py.

This is a simplified version of the real gate (collateral_agent_src/src/service/crud/cl_crud_tools.py
`_confirmation_gate`), which also binds the token to the user and the conversation turn.
"""

import hashlib
import json
import logging
import os
from datetime import datetime
from typing import Annotated, Callable, Optional
from urllib.parse import quote

import httpx
from pydantic import Field

from mcp_instance import mcp
from tools.read_tools import (
    _BORROWER_FIELDS, _bare, _base_url, _borrowers, _children, _friendly_error, _loan_catalog, _pick,
    _users, _withdrawal_choices, get_loan,
)

logger = logging.getLogger(__name__)
# Saving is slower than reading, and giving up early hides a save that worked. Same limit as the real loan agent.
WRITE_TIMEOUT_SECONDS = 60

# Lets tokens from one deployment fail on another. Not a secret store - see the real gate.
_GATE_SALT = os.environ.get("SERVICE_NAME", "team3-loan-capstone")


def confirmation_token(kind: str, args: dict) -> str:
    """A token bound to the action kind and its exact arguments."""
    canonical = json.dumps({"kind": kind, "args": args}, sort_keys=True, default=str)
    return hashlib.sha256(f"{_GATE_SALT}|{canonical}".encode()).hexdigest()[:16]


def confirmation_gate(kind: str, args: dict, token: str, preview: dict, action_text: str) -> dict | None:
    """Return a preview to show the user, or None when the write may proceed.

    If the token matches the args exactly, returns None (write can proceed).
    Otherwise, returns a preview with confirmation instructions.
    """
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


def _write(send: Callable, path: str, body: dict, record_id: str, auth_token: str) -> dict:
    """Send a write (httpx.post or httpx.put) to the LOS API with error handling."""
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    # A write that got no clear answer may still have happened - never retry blindly.
    def unclear(reason: str) -> dict:
        logger.warning("%s -> unclear: %s", path, reason)
        return {"error": f"{reason} The change may or may not have been saved - check before retrying."}

    try:
        response = send(f"{_base_url()}{path}", json=body, headers={"Authorization": token}, timeout=WRITE_TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return unclear(f"LOS did not answer within {WRITE_TIMEOUT_SECONDS} seconds.")
    except httpx.HTTPError as exc:
        return unclear(f"The connection to LOS failed ({type(exc).__name__}).")
    logger.info("%s -> %s", path, response.status_code)
    if response.status_code >= 500:
        return unclear(f"LOS had a server error (HTTP {response.status_code}).")
    if response.status_code == 400:
        return {"error": f"LOS rejected the details, nothing was saved: {response.text[:300]}"}
    if response.status_code not in (200, 201, 204):
        return _friendly_error(response.status_code, record_id)
    if response.status_code == 204 or not response.content:
        return {}
    try:
        return response.json()
    except ValueError:
        return unclear(f"LOS sent an answer that could not be read (HTTP {response.status_code}).")


# =============================================================================
# LOAN CRUD TOOLS
# =============================================================================

@mcp.tool()
def update_loan_general_info(
    application_number: str,
    credit_facility_type: str = "",
    advisement: str = "",
    fed_call_code: str = "",
    maturity_date: str = "",
    expiry_date: str = "",
    loan_number: str = "",
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Update the General fields of an in-process loan. Shows a preview first; saves only after
    the user confirms.

    application_number is required - the loan to update (e.g., XYZ0000044800).

    Optional fields to change (pass only what needs to change):
    - credit_facility_type: Credit Facility Type (choice name)
    - advisement: Advisement value
    - fed_call_code: FED Call Code
    - maturity_date: Maturity date (format: YYYY-MM-DD)
    - expiry_date: Expiry date (must be later than maturity_date, format: YYYY-MM-DD)
    - loan_number: new value for the Loan Number field (at most 25 characters), not the loan to update

    Two steps:
    1. First call (no confirmationToken): returns preview with 'requiresConfirmation', writes nothing
    2. Second call (with confirmationToken after user confirms): saves the changes

    Use only when the user explicitly asks to update loan general information. Never update as a
    side effect of a question.
    """
    if not application_number:
        return {"error": "application_number is required. Ask the user for the application number."}

    # Build the args dict with only the fields that were provided
    args = {"application_number": application_number}
    update_fields = {}

    if credit_facility_type:
        args["credit_facility_type"] = credit_facility_type
        update_fields["creditFacilityType"] = credit_facility_type
    if advisement:
        args["advisement"] = advisement
        update_fields["advisement"] = advisement
    if fed_call_code:
        args["fed_call_code"] = fed_call_code
        update_fields["fedCallCode"] = fed_call_code
    if maturity_date:
        args["maturity_date"] = maturity_date
        update_fields["maturityDate"] = maturity_date
    if expiry_date:
        args["expiry_date"] = expiry_date
        update_fields["expiryDate"] = expiry_date
    if loan_number:
        args["loan_number"] = loan_number
        update_fields["loanNumber"] = loan_number

    if not update_fields:
        return {"error": "No fields to update. Provide at least one field to change."}

    # Build preview showing what will change
    preview = {
        "applicationNumber": application_number,
        "fieldsToUpdate": update_fields,
    }

    # Check the confirmation gate
    gate = confirmation_gate(
        "update_loan_general_info",
        args,
        confirmationToken,
        preview=preview,
        action_text=f"update the general info for loan {application_number}"
    )
    if gate:
        return gate

    # Confirmation received - proceed with the update
    path = f"/loan/v2/loanrequests/transactiondetails/{application_number}"
    result = _write(httpx.put, path, update_fields, application_number, auth_token)

    if "error" in result:
        return result

    return {
        "success": True,
        "message": f"General info updated for loan {application_number}.",
        "updatedFields": update_fields,
    }


def _parse_date(text: str) -> Optional[datetime]:
    if text.strip().lower() == "today":  # the model does not know the date; the preview shows it for the user to check
        return datetime.now()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            continue
    return None


def _find_borrower(name: str, entity_id: str, auth_token: str) -> dict:
    rows = _borrowers(name, auth_token)
    if isinstance(rows, dict):
        return rows
    options = [{"id": row.get("entityId"), "name": str(row.get("fullName") or "").strip(),
                **{f: row.get(f) for f in _BORROWER_FIELDS[2:]}} for row in rows]
    return _pick(options, "borrower", entity_id or name)


def _find_manager(name: str, user_id: str, auth_token: str) -> dict:
    rows = _users(name, auth_token)
    if isinstance(rows, dict):
        return rows
    options = [{"id": row.get("id"), "name": str(row.get("fullName") or "").strip()} for row in rows]
    return _pick(options, "relationship manager", user_id or name)


@mcp.tool()
def create_loan_record(
    loan_name: str,
    borrower_name: str,
    relationship_manager_name: str,
    application_date: str,
    proposed_loan_amount: float,
    loan_type: str,
    loan_product: str,
    loan_structure: Annotated[str, Field(description=(
        "Needed only when the loan product has structures (see loanStructures in get_loan_products): its id or "
        "full name. Leave empty otherwise."))] = "",
    borrower_entity_id: str = "",
    relationship_manager_id: str = "",
    currency: str = "USD",
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a new in-process loan. Shows a preview first; creates only after the user confirms.

    Required, as on the Create Loan screen. Ask the user for any that is missing, never fill one in yourself:
    - loan_name: name for the loan (e.g., "ABC Corp Term Loan 2027")
    - borrower_name: the borrower's fullName from search_borrowers
    - relationship_manager_name: the manager's fullName from search_relationship_managers
    - application_date: MM/DD/YYYY, YYYY-MM-DD or "today"
    - proposed_loan_amount: a number above 0, without currency sign or commas
    - loan_type: loanTypeId (preferred) or full name, from get_loan_types
    - loan_product: loanProductId (preferred) or full name, from get_loan_products for that loan type

    Sometimes required:
    - loan_structure: loanStructureId (preferred) or full name, only when get_loan_products lists loanStructures for
      the product. Tell the user the allowed structures and let them choose
    - borrower_entity_id: the entityId from search_borrowers. Pass it whenever you have it; required when several
      borrowers share the name
    - relationship_manager_id: the relationshipManagerId from search_relationship_managers. Same rule

    Optional: currency (default USD).

    If the answer has `choices`, nothing was created: show them to the user and call again with the chosen id.
    If it says the loan may or may not have been saved, check list_inprocess_loans before trying again, or the loan
    could be created twice.

    Two steps:
    1. First call (no confirmationToken): returns preview with 'requiresConfirmation', creates nothing
    2. Second call (with confirmationToken after user confirms): creates the loan

    Use only when the user explicitly asks to create a new loan. Never create as a side effect
    of a question.
    """
    required = {"loan_name": loan_name, "borrower_name": borrower_name,
                "relationship_manager_name": relationship_manager_name, "application_date": application_date,
                "loan_type": loan_type, "loan_product": loan_product}
    missing = [name for name, value in required.items() if not value.strip()]
    if missing:
        return {"error": f"Required: {', '.join(missing)}. Ask the user for them."}
    day = _parse_date(application_date)
    if not day:
        return {"error": f"'{application_date}' is not a date. Ask the user for it as MM/DD/YYYY."}
    if not proposed_loan_amount > 0:
        return {"error": "proposed_loan_amount must be above 0. Ask the user for the amount."}
    if not _bare(auth_token):
        return {"error": "No user token reached this tool - ask the user to sign in again."}

    rows = _loan_catalog(auth_token)
    if isinstance(rows, dict):
        return rows
    level1 = _pick(_children(rows), "loan type", loan_type)
    if "error" in level1:
        return level1
    level2 = _pick(_children(rows, level1["id"]), "loan product", loan_product, parent=level1["name"])
    if "error" in level2:
        return level2
    structures = _children(rows, level2["id"])
    level3 = None
    if structures:
        level3 = _pick(structures, "loan structure", loan_structure, parent=level2["name"])
        if "error" in level3:
            return level3
    elif loan_structure.strip():
        return {"error": f"Loan product '{level2['name']}' has no loan structures. Leave loan_structure empty."}

    borrower = _find_borrower(borrower_name, borrower_entity_id, auth_token)
    if "error" in borrower:
        return borrower
    manager = _find_manager(relationship_manager_name, relationship_manager_id, auth_token)
    if "error" in manager:
        return manager

    # Same body as the real agent (loan_agent_src ln_crud_tools._build_create_loan_payload).
    loan = {
        "loanName": loan_name.strip(),
        "relationshipManager": manager["id"],
        "proposedLoanAmount": proposed_loan_amount,
        "currency": currency or "USD",
        "borrowers": [{"entityId": borrower["id"], "contacts": [], "isPrimary": True}],
        "level1": level1["id"],
        "level2": level2["id"],
        "level3": level3["id"] if level3 else None,
        "applicationDate": day.strftime("%m/%d/%Y"),
        "loanPurpose": None,
        "reqConversionRate": 1,
        "disbursementCurrencies": None,
        "bilateral": "No",
        "agentBank": None,
        "warehouseLender": "",
        "lenderName": None,
    }
    preview = {
        "action": "Create new loan",
        "loanName": loan["loanName"],
        "borrower": borrower["name"],
        "borrowerEntityId": borrower["id"],
        "applicationDate": loan["applicationDate"],
        "loanType": level1["name"],
        "loanProduct": level2["name"],
        **({"loanStructure": level3["name"]} if level3 else {}),
        "proposedLoanAmount": proposed_loan_amount,
        "currency": loan["currency"],
        "relationshipManager": manager["name"],
        "relationshipManagerId": manager["id"],
    }
    gate = confirmation_gate("create_loan_record", loan, confirmationToken, preview=preview,
                             action_text=f"create the loan '{loan['loanName']}' for borrower '{borrower['name']}'")
    if gate:
        return gate

    # LOS wants a time too. It is added after the gate, or the token would never match on the second call.
    now = datetime.now()
    stamp = f"{loan['applicationDate']}, {now.strftime('%I:%M:%S')}.{now.microsecond // 1000:03d} {now.strftime('%p')}"
    result = _write(httpx.post, "/loan/v2/loanrequests?iscommitment=false",
                    {"loans": [{**loan, "applicationDate": stamp}]}, loan["loanName"], auth_token)
    if isinstance(result, dict) and "error" in result:
        return result

    created = result if isinstance(result, dict) else {}
    if not created.get("applicationNumber"):
        created = next((item for item in created.get("loans") or [] if isinstance(item, dict)), {})
    if not created.get("applicationNumber"):
        return {"error": "LOS did not return an application number, so the loan may not have been created. "
                         "Check the in-process loans before trying again."}
    return {
        "success": True,
        "message": f"Loan '{loan['loanName']}' created.",
        "applicationNumber": created["applicationNumber"],
    }


@mcp.tool()
def withdraw_loan(
    application_number: str,
    withdrawal_reason: str,
    withdrawal_date: str,
    received_from: str,
    withdrawal_notes: str,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Withdraw an in-process loan application. Shows a preview first; withdraws only after the user confirms.

    All five are required. Ask the user for any that is missing, never fill one in yourself:
    - application_number: the in-process loan to withdraw (e.g., XYZ0000045073), not a booked loan number
    - withdrawal_reason: Reason For Withdrawal - withdrawalReasonId (preferred) or full name, from get_withdrawal_options
    - withdrawal_date: Withdrawal Date, MM/DD/YYYY, YYYY-MM-DD or "today"
    - received_from: How was the withdrawal request received? - receivedFromId (preferred) or full name, from
      get_withdrawal_options
    - withdrawal_notes: Withdrawal Notes, in the user's own words

    If the answer has `choices`, nothing was withdrawn: show them to the user and call again with the chosen id.
    If it says the change may or may not have been saved, check list_withdrawn_loans before trying again.

    Two steps:
    1. First call (no confirmationToken): returns preview with 'requiresConfirmation', withdraws nothing
    2. Second call (with confirmationToken after user confirms): withdraws the loan

    A withdrawn loan gets a new application number (newApplicationNumber): tell the user and use it from then on.
    Use only when the user explicitly asks to withdraw a loan. Do not use to decline or delete one.
    """
    required = {"application_number": application_number, "withdrawal_reason": withdrawal_reason,
                "withdrawal_date": withdrawal_date, "received_from": received_from,
                "withdrawal_notes": withdrawal_notes}
    missing = [name for name, value in required.items() if not value.strip()]
    if missing:
        return {"error": f"Required: {', '.join(missing)}. Ask the user for them."}
    application_number = application_number.strip()
    day = _parse_date(withdrawal_date)
    if not day:
        return {"error": f"'{withdrawal_date}' is not a date. Ask the user for it as MM/DD/YYYY."}

    choices = _withdrawal_choices(auth_token)
    if "error" in choices:
        return choices
    reason = _pick(choices["withdrawal_reason"], "withdrawal reason", withdrawal_reason, show_all=True)
    if "error" in reason:
        return reason
    received = _pick(choices["withdrawal_received_from"], "way the withdrawal request was received", received_from,
                     show_all=True)
    if "error" in received:
        return received
    # Read the loan first, so the user confirms the loan they mean and not just a number.
    loan = get_loan(application_number, auth_token)
    if "error" in loan:
        return loan

    body = {
        "withdrawalReason": reason["id"],
        # shortcut: the fixed time the LOS screen sent from India (midnight UTC), revisit if other time zones see a wrong day
        "withdrawalDate": f"{day.strftime('%m/%d/%Y')}, 05:30:00.000 AM",
        "receivedFrom": received["id"],
        "withdrawalNotes": withdrawal_notes.strip(),
    }
    preview = {
        "action": "Withdraw loan",
        "applicationNumber": application_number,
        **{key: loan.get(key) for key in ("loanName", "borrowerName", "proposedLoanAmount", "currency", "loanStatus")},
        "reasonForWithdrawal": reason["name"],
        "withdrawalDate": day.strftime("%m/%d/%Y"),
        "requestReceivedBy": received["name"],
        "withdrawalNotes": body["withdrawalNotes"],
    }
    gate = confirmation_gate("withdraw_loan", {"application_number": application_number, **body}, confirmationToken,
                             preview=preview, action_text=f"withdraw loan {application_number}")
    if gate:
        return gate

    result = _write(httpx.put, f"/loan/v2/loanrequests/{quote(application_number, safe='')}/withdraw", body,
                    application_number, auth_token)
    if isinstance(result, dict) and "error" in result:
        return result
    new_number = result.get("newApplicationNumber") if isinstance(result, dict) else None
    if not new_number:
        return {"error": "LOS did not return the new application number, so the loan may not have been withdrawn. "
                         "Check the withdrawn loans before trying again."}
    return {"success": True, "message": f"Loan {application_number} was withdrawn.", "newApplicationNumber": new_number}
