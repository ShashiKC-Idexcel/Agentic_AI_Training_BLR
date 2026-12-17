"""Collateral record service: reads, updates and deletes collateral records in the LOS.

Endpoints (collateral-service):
- GET    /collateral/records/{collateralId}   the record as the UI edits it
- PUT    /collateral/records                   replaces the WHOLE record
- DELETE /collateral/records/{collateralId}   refused (HTTP 400) while the collateral is pledged

The confirmation gate is not here: it belongs to the tool layer (tools/crud_tools.py), so this module
only builds previews and does the calls once a tool has decided the write may go ahead.
"""

import logging
from urllib.parse import quote

import httpx

from tools.read_tools import (NO_TOKEN_ERROR, NOT_CONFIGURED_ERROR, TIMEOUT_SECONDS, _bare, _base_url,
                              _friendly_error, _get, _json_body)

logger = logging.getLogger(__name__)

# Tool argument -> record field that update_collateral can change.
UPDATABLE_FIELDS = {
    "collateral_name": "collateralName",
    "collateral_value": "collateralValue",
    "valuation_date": "valuationDate",
    "valuation_source": "valuationSource",
    "description": "description",
}

# PUT replaces the whole record, so these are copied from the current record to avoid wiping them.
KEPT_FIELDS = ("collateralId", "subTypeId", "mainTypeCode", "owner", "address", "rManager",
               "collateralCode", "coreBankUniqueId", "propertyUniqueId")

DELETE_WARNING = "This permanently deletes the record and cannot be undone."


def _record_path(collateral_id: str) -> str:
    return f"/collateral/records/{quote(str(collateral_id), safe='')}"


MAY_HAVE_SAVED_ERROR = {"error": "LOS did not answer in time. The change may or may not have been saved - "
                                  "check with a read before retrying."}


def _refusal_reason(response: httpx.Response) -> str:
    """The service's own message from a 400 (e.g. "pledged to a loan"), without the rest of the payload."""
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        for key in ("message", "errorMessage", "error", "detail"):
            if isinstance(payload.get(key), str) and payload[key].strip():
                return payload[key].strip()[:200]
    text = (response.text or "").strip()
    return text[:200] if text and not text.startswith(("{", "[", "<")) else "no reason given"


def _send(method: str, path: str, auth_token: str, record_id: str, body: dict | None = None) -> dict:
    """PUT / DELETE to the LOS with the bare token. Returns the JSON body or {"error": ...} the model can act on."""
    if not _base_url():
        logger.error("%s %s: LOS_API_BASE_URL is not set", method, path)
        return NOT_CONFIGURED_ERROR
    token = _bare(auth_token)
    if not token:
        logger.warning("%s %s: no user token", method, path)
        return NO_TOKEN_ERROR
    try:
        response = httpx.request(method, f"{_base_url()}{path}", json=body if body is not None else {},
                                 headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        # A write that timed out may still have happened - never retry blindly.
        logger.warning("%s %s: timed out after %ss - outcome unknown", method, path, TIMEOUT_SECONDS)
        return MAY_HAVE_SAVED_ERROR
    except httpx.ConnectError as exc:
        # The request never reached LOS, so nothing was written.
        logger.warning("%s %s: could not connect to LOS (%s)", method, path, type(exc).__name__)
        return {"error": "Could not reach LOS - nothing was saved. Try again shortly."}
    except httpx.RequestError as exc:
        logger.warning("%s %s: request failed after sending (%s) - outcome unknown", method, path, type(exc).__name__)
        return MAY_HAVE_SAVED_ERROR
    logger.info("%s %s -> %s", method, path, response.status_code)
    if response.status_code == 400:
        # The service refuses with a reason (e.g. still pledged to a loan). Relay it, never claim success.
        reason = _refusal_reason(response)
        logger.warning("%s %s: refused by the collateral service: %s", method, path, reason)
        return {"error": f"The collateral service refused the request: {reason}. Nothing was changed."}
    if response.status_code not in (200, 201, 204):
        logger.warning("%s %s: failed with HTTP %s", method, path, response.status_code)
        return _friendly_error(response.status_code, record_id)
    return _json_body(method, path, response)


def get_record(collateral_id: str, auth_token: str) -> dict:
    """The current collateral record, or {"error": ...} (e.g. "Not found: <id>")."""
    record = _get(_record_path(collateral_id), collateral_id, auth_token)
    if "error" not in record and not (isinstance(record, dict) and record.get("collateralId")):
        logger.info("get_record %s: no record in the response", collateral_id)
        return {"error": f"Not found: {collateral_id}"}
    return record


def changed_fields(**fields) -> dict:
    """Only the update arguments the caller actually gave."""
    return {key: value for key, value in fields.items() if key in UPDATABLE_FIELDS and value not in ("", None)}


def update_preview(current: dict, changes: dict) -> dict:
    """What the user confirms: each changed field's current and new value."""
    return {
        "collateralId": current.get("collateralId"),
        "collateralName": current.get("collateralName"),
        "changes": {key: {"from": current.get(UPDATABLE_FIELDS[key]), "to": value} for key, value in changes.items()},
    }


def merge_update(current: dict, changes: dict) -> dict:
    """The PUT body: the current record with only the changed fields replaced."""
    body = {key: current.get(key) for key in KEPT_FIELDS}
    for key, field in UPDATABLE_FIELDS.items():
        body[field] = changes[key] if key in changes else current.get(field)

    return body


def update_record(current: dict, changes: dict, auth_token: str) -> dict:
    """PUT the merged record. Returns {"updated": True, ...} or {"updated": False, "error": ...}."""
    collateral_id = current.get("collateralId")
    result = _send("PUT", "/collateral/records", auth_token, collateral_id, merge_update(current, changes))
    if "error" in result:
        return {"updated": False, "collateralId": collateral_id, **result}
    return {"updated": True, "collateralId": collateral_id, "changedFields": sorted(changes)}


def delete_preview(current: dict) -> dict:
    """What the user confirms before a delete: the record's main details and the no-undo warning."""
    return {
        "collateralId": current.get("collateralId"),
        "collateralName": current.get("collateralName"),
        "collateralValue": current.get("collateralValue"),
        "warning": DELETE_WARNING,
    }


def delete_record(collateral_id: str, auth_token: str) -> dict:
    """DELETE the record. Returns {"deleted": True, ...} or {"deleted": False, "error": ...}."""
    result = _send("DELETE", _record_path(collateral_id), auth_token, collateral_id)
    if "error" in result:
        return {"deleted": False, "collateralId": collateral_id, **result}
    return {"deleted": True, "collateralId": collateral_id}
