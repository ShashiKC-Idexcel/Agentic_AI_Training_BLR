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
from datetime import date, datetime

from tools.read_tools import TIMEOUT_SECONDS, _bare, _base_url, _friendly_error, _get, _is_error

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
        return _friendly_error(response.status_code, body.get("covenantName") or body.get("name", ""))
    return response.json()


COVENANT = "/covenant"


def _create_body(args: dict) -> dict:
    """POST /covenant/covenants body for a Non-Financial covenant.

    Shape copied from the captured UI request documented in
    covenant_agent_src/mcp/crud/payloads/covenant_payload.py (Non-Financial, custom value, one rule).
    as_of_date, evaluation_date and evaluation_frequency_id back NOT NULL columns - all required.
    """
    rule = {
        "ruleType": args["rule_type_id"],          # a catalog id (get_covenant_catalog("rule_type")), not "Range"
        "minimumValue": args["minimum_value"], "isMinValueInclusive": True,
        "maximumValue": args["maximum_value"], "isMaxValueInclusive": False,
        "equalValue": args["equal_value"], "expiry": args["end_evaluation_date"] or None,
    }
    return {
        "entityList": [{"entityId": args["entity_id"]}],
        "loanList": [], "collateralList": [],
        "evaluationDate": args["evaluation_date"], "asOfDate": args["as_of_date"],
        "evaluationFrequencyId": args["evaluation_frequency_id"],
        "isSourceCommitment": False, "isBooked": False, "bookedLoanNumber": None,
        "startDateBasis": None, "noticeDate": None,
        "curePeriodStartDate": None, "curePeriodDays": None, "curePeriodEndDate": None,
        "notificationTime": [], "predefinedCovenantId": None, "sourceType": None, "sourceTypeName": "",
        "covenantName": args["covenant_name"], "standardCovenantName": args["covenant_name"],
        "covenantType": "Non-Financial", "financialCovenantType": None,
        "sourceFieldIdentifier": None, "propertySpreadEntityId": None, "customRatio": None,
        "resultFormat": None, "customCovenantValue": args["custom_value"],
        "rules": [rule],
        "covenantDescription": args["description"],
        "endEvaluationDate": args["end_evaluation_date"] or None,
    }


@mcp.tool()
def create_covenant(
    entity_id: str,
    covenant_name: str,
    evaluation_frequency_id: str,
    evaluation_date: str,
    as_of_date: str,
    rule_type_id: str,
    minimum_value: str = "",
    maximum_value: str = "",
    equal_value: str = "",
    custom_value: str = "",
    description: str = "",
    end_evaluation_date: str = "",
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a Non-Financial covenant on one entity. Shows a preview first; writes only after the user confirms.

    Use only when the user explicitly asks to create a covenant. Do not use to change an existing covenant.
    Ask the user for every value - never guess one.

    Args:
        entity_id: Entity ID ending in C, e.g. "XYZ0119427C".
        covenant_name: Name shown in LOS.
        evaluation_frequency_id: catalogId from get_covenant_catalog("covenant_frequency"), e.g. "1000001" (Bi-Weekly).
        evaluation_date: First evaluation date, MM/DD/YYYY.
        as_of_date: As-of date, MM/DD/YYYY (usually today).
        rule_type_id: catalogId from get_covenant_catalog("rule_type").
        minimum_value / maximum_value / equal_value: the rule's bounds, as text; leave unused ones empty.
        custom_value: The custom covenant value (Non-Financial).
        description: Optional description.
        end_evaluation_date: Optional last evaluation date, MM/DD/YYYY.
        confirmationToken: Leave empty on the first call. Send the token from the preview only after the user confirms.
    """
    args = {
        "entity_id": entity_id.strip(), "covenant_name": covenant_name.strip(),
        "evaluation_frequency_id": evaluation_frequency_id.strip(), "evaluation_date": evaluation_date.strip(),
        "as_of_date": as_of_date.strip(), "rule_type_id": rule_type_id.strip(),
        "minimum_value": minimum_value.strip(), "maximum_value": maximum_value.strip(),
        "equal_value": equal_value.strip(), "custom_value": custom_value.strip(),
        "description": description.strip(), "end_evaluation_date": end_evaluation_date.strip(),
    }
    missing = [k for k in ("entity_id", "covenant_name", "evaluation_frequency_id", "evaluation_date",
                           "as_of_date", "rule_type_id") if not args[k]]
    if missing:
        return {"error": f"Missing required values: {', '.join(missing)}. Ask the user for them - do not guess."}
    if not (args["minimum_value"] or args["maximum_value"] or args["equal_value"]):
        return {"error": "The rule needs a minimum, maximum or equal value. Ask the user which."}

    preview = {k: v for k, v in args.items() if v} | {"covenant_type": "Non-Financial"}
    gate = confirmation_gate("create_covenant", args, confirmationToken, preview=preview,
                             action_text=f"create the covenant '{args['covenant_name']}' on entity {args['entity_id']}")
    if gate:
        return gate
    return _post(f"{COVENANT}/covenants", _create_body(args), auth_token)


# ---------------------------------------------------------------- update
# PUT /covenant/covenants/{covenantId}. The update body is NOT the record GET returns and NOT the
# create body. Ported from covenant_agent_src/src/service/covenant_crud/covenant_crud_tools.py
# (_base_update_payload / _rule_for_update), which was verified against the covenant service:
# - the body is rebuilt from the CURRENT record, then only the requested fields are changed
# - evaluationDate carries the current nextEvaluationDate, or the schedule rewinds
# - rules are diffed on covenantRuleId: a rule missing from the body is DELETED - so this tool always
#   sends every live rule unchanged and does not let rules or loan links be edited
_DATE_FORMAT = "%m/%d/%Y"
_DATE_INPUTS = (_DATE_FORMAT, "%Y-%m-%d", "%m-%d-%Y", "%d %b %Y", "%b %d, %Y")


def _parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    for fmt in _DATE_INPUTS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _us_date(value) -> str | None:
    parsed = _parse_date(value)
    return parsed.strftime(_DATE_FORMAT) if parsed else None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _rule_unchanged(rule: dict) -> dict:
    out = {"ruleType": _text(rule.get("ruleTypeId")) or _text(rule.get("ruleType"))}
    for key in ("minimumValue", "equalValue", "maximumValue"):
        out[key] = _text(rule.get(key))
    for key in ("isMinValueInclusive", "isMaxValueInclusive"):
        out[key] = bool(rule.get(key))
    if _text(rule.get("covenantRuleId")):
        out["covenantRuleId"] = rule["covenantRuleId"]
    expiry = _us_date(rule.get("expiryDate"))
    if expiry:
        out["expiry"] = expiry
    return out


def _loan_list(record: dict) -> list:
    rows = record.get("loanList")
    out = []
    for loan in rows if isinstance(rows, list) else []:
        if isinstance(loan, dict):
            number = loan.get("applicationNumber") or loan.get("loanNumber") or loan.get("loanId")
            if number:
                out.append({"applicationNumber": number, "loanName": loan.get("loanName") or number})
        elif _text(loan):
            out.append({"applicationNumber": _text(loan), "loanName": _text(loan)})
    return out


def _base_update_body(record: dict) -> dict:
    """The body the covenant form sends for an unchanged record."""
    is_custom = _text(record.get("frequencyValue")).lower() == "custom"
    unit_id = record.get("customEvalFrequencyUnitId")
    rules = [r for r in (record.get("rules") or []) if isinstance(r, dict) and r.get("isDeleted") is not True]
    return {
        "evaluationDate": _us_date(record.get("nextEvaluationDate")),
        "asOfDate": _us_date(record.get("asOfDate")),
        "evaluationFrequency": _text(record.get("frequencyId")) or None,
        "customFrequencyNumber": record.get("customEvalFrequencyValue") if is_custom else None,
        "customFrequencyUnitId": _text(unit_id) or None if is_custom else None,
        "covenantNotes": record.get("covenantNotes"),
        "covenantDescription": record.get("covenantDescription"),
        "associatedLoanList": [],                                   # [] leaves loan links alone
        "rules": [_rule_unchanged(r) for r in rules],               # every live rule, unchanged
        "statementType": record.get("statementType"),
        "isSourceCommitment": bool(record.get("isCommitmentSource")),
        "entityList": [{"entityId": record.get("entityId"),
                        "fullName": record.get("relationshipName") or record.get("entityName") or "",
                        "relationshipManager": record.get("relationshipManagerName") or ""}],
        "loanList": _loan_list(record),
        "relationshipManagerId": _text(record.get("relationshipManagerId")),
        "endEvaluationDate": _us_date(record.get("endEvaluationDate")),
        "startDateBasis": record.get("startDateBasis"),
        "noticeDate": _us_date(record.get("curePeriodNoticeDate")),
        "curePeriodStartDate": _us_date(record.get("curePeriodStartDate")),
        "curePeriodDays": record.get("curePeriodDays"),
        "curePeriodEndDate": _us_date(record.get("curePeriodEndDate")),
        "notificationTime": record.get("notificationTime") or None,
    }


def _put(path: str, body: dict, auth_token: str, record_id: str) -> dict:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    try:
        response = httpx.put(f"{_base_url()}{path}", json=body, headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time. The change may or may not have been saved - check before retrying."}
    logger.info("PUT %s -> %s", path, response.status_code)
    if response.status_code not in (200, 201, 204):
        return _friendly_error(response.status_code, record_id)
    return {"status": "updated", "covenantId": record_id}


@mcp.tool()
def update_covenant(
    covenant_id: str,
    description: str = "",
    notes: str = "",
    next_evaluation_date: str = "",
    evaluation_frequency_id: str = "",
    end_evaluation_date: str = "",
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Update an existing covenant. Shows a preview (current -> new) first; writes only after the user confirms.

    Use only when the user explicitly asks to change a covenant. Do not use to create one.
    Only these fields can be changed; leave the others empty. Rules and loan links are kept as they are.

    Args:
        covenant_id: Numeric covenant ID (e.g. "1027501") or unique ID ending in COV.
        description: New covenant description.
        notes: New covenant notes.
        next_evaluation_date: New next evaluation date, MM/DD/YYYY.
        evaluation_frequency_id: New frequency catalogId from get_covenant_catalog("covenant_frequency").
        end_evaluation_date: New last evaluation date, MM/DD/YYYY.
        confirmationToken: Leave empty on the first call. Send the token from the preview only after the user confirms.
    """
    covenant_id = covenant_id.strip()
    requested = {
        "covenantDescription": description.strip(), "covenantNotes": notes.strip(),
        "evaluationDate": next_evaluation_date.strip(), "evaluationFrequency": evaluation_frequency_id.strip(),
        "endEvaluationDate": end_evaluation_date.strip(),
    }
    changes = {k: v for k, v in requested.items() if v}
    if not covenant_id or not changes:
        return {"error": "Give the covenant ID and at least one field to change. Ask the user - do not guess."}
    for field in ("evaluationDate", "endEvaluationDate"):
        if field in changes:
            formatted = _us_date(changes[field])
            if not formatted:
                return {"error": f"{field} must be a date in MM/DD/YYYY format."}
            changes[field] = formatted

    data = _get(f"/covenant/covenants/{covenant_id}", covenant_id, auth_token)   # full record, not trimmed
    if _is_error(data):
        return data
    record = data[0] if isinstance(data, list) and data else data
    if not isinstance(record, dict) or not record:
        return {"error": f"Not found: {covenant_id}"}

    body = _base_update_body(record)
    current = {k: body.get(k) for k in changes}
    body.update(changes)
    if "evaluationFrequency" in changes:
        body["customFrequencyNumber"] = body["customFrequencyUnitId"] = None
    missing = [f for f in ("evaluationDate", "asOfDate", "evaluationFrequency") if not body.get(f)]
    if missing or not body["entityList"][0].get("entityId"):
        return {"error": f"This covenant record is missing {', '.join(missing) or 'entityId'}, so it cannot be "
                         "updated safely here. Use the LOS UI."}

    numeric_id = _text(record.get("covenantId")) or covenant_id
    gate_args = {"covenant_id": numeric_id, **changes}
    preview = {"covenant": f"{record.get('covenantName')} ({numeric_id})",
               "changes": {k: {"current": current[k], "new": changes[k]} for k in changes},
               "kept_unchanged": f"{len(body['rules'])} rule(s), loan links, everything else"}
    gate = confirmation_gate("update_covenant", gate_args, confirmationToken, preview=preview,
                             action_text=f"update covenant {numeric_id}")
    if gate:
        return gate
    return _put(f"/covenant/covenants/{numeric_id}", body, auth_token, numeric_id)
