"""Gated type/subtype updates and deletes, following the reference admin API contract."""
import math
from typing import Optional

import httpx

from mcp_instance import mcp
from tools.read_tools import _get, _bare, _base_url, _auth_headers, _friendly_error, TIMEOUT
from tools.crud_tools import confirmation_gate


def _type(main_type_id, token):
    data = _get("/collateral/mainType", token, "collateral types")
    if isinstance(data, dict) and "error" in data:
        return data
    items = data if isinstance(data, list) else data.get("data") or data.get("types") or []
    return next((dict(item) for item in items if str(item.get("mainTypeId") or item.get("main_type_id")) == str(main_type_id)), {"error": "Collateral type not found. List types to resolve the numeric ID."})


def _subtype(sub_type_id, token):
    data = _get(f"/collateral/subType/{sub_type_id}", token, "collateral subtype")
    if isinstance(data, dict) and "error" in data:
        return data
    if isinstance(data, list):
        data = data[0] if data else {}
    elif isinstance(data, dict) and "subTypeId" not in data:
        data = data.get("data") or data.get("result") or data
    if not isinstance(data, dict) or str(data.get("subTypeId")) != str(sub_type_id):
        return {"error": "Collateral subtype not found. Resolve the numeric ID with get_collateral_subtypes."}
    return dict(data)


def _send(method, path, token, body=None):
    if not _base_url() or not _bare(token):
        return {"error": "LOS URL or user authentication is missing. No request was sent."}
    try:
        response = httpx.request(method, f"{_base_url()}{path}", headers=_auth_headers(_bare(token)), json=body, timeout=TIMEOUT)
    except httpx.RequestError:
        return {"error": "The request did not complete. The change may or may not have been saved. Read before retrying.", "outcome_unknown": True, "retry_allowed": False}
    if response.status_code >= 500:
        return {"error": "LOS returned a server error. Read before retrying; the save outcome is unknown.", "outcome_unknown": True, "retry_allowed": False}
    if response.status_code in (200, 201, 204):
        return {"success": True}
    if response.status_code in (400, 409):
        return {"error": "LOS refused the change. The item may be in use, duplicated, or have dependent records. Nothing was confirmed as changed.", "http_status": response.status_code}
    return _friendly_error(response.status_code)


def _apply(kind, current, changes, identity, token, confirmation, path, deleting=False):
    if "error" in current:
        return current
    if current.get("isBase") or current.get("is_base"):
        return {"error": "System/base taxonomy is protected. Only custom types and subtypes can be changed with these tools."}
    gate = confirmation_gate(kind, {"before": current, "changes": changes}, confirmation,
        preview={"current": current, "changes": changes, "action": "PERMANENT DELETE" if deleting else "UPDATE",
                 "warning": "Deletion cannot be undone; LOS refuses dependent records." if deleting else "Only listed fields will change."},
        action_text=f"{'permanently delete' if deleting else 'update'} this custom taxonomy item")
    if gate:
        return gate
    body = {**current, **changes}
    result = _send("DELETE" if deleting else "PUT", path, token, None if deleting else body)
    return {**result, **identity, "changedFields": list(changes)}


@mcp.tool()
def update_collateral_type(main_type_id: int, main_type_name: Optional[str] = None,
                           is_active: Optional[bool] = None, confirmationToken: str = "", auth_token: str = "") -> dict:
    """Rename or activate/deactivate a CUSTOM collateral TYPE, not a record or subtype.

    Resolve numeric main_type_id using list_collateral_types; never guess IDs. Supply only
    changed name/status. Type code is preserved. Reads current data, returns a preview,
    and writes only with its matching confirmationToken after explicit user confirmation.
    System/base types are protected. A concurrent change requires a fresh preview.
    Returns requiresConfirmation/preview or success/error; read types again to verify success.
    """
    changes = {}
    if main_type_id <= 0:
        return {"error": "main_type_id must be positive."}
    if main_type_name is not None:
        if not main_type_name.strip() or len(main_type_name.strip()) > 100:
            return {"error": "Type name must contain 1-100 characters."}
        changes["mainTypeName"] = main_type_name.strip()
    if is_active is not None:
        changes["isActive"] = is_active
    if not changes:
        return {"error": "Provide a changed name or is_active status."}
    return _apply("update_collateral_type", _type(main_type_id, auth_token), changes, {"mainTypeId": main_type_id}, auth_token, confirmationToken, "/collateral/mainType")


@mcp.tool()
def delete_collateral_type(main_type_id: int, confirmationToken: str = "", auth_token: str = "") -> dict:
    """Permanently delete a CUSTOM collateral TYPE identified by numeric main_type_id.

    Not a collateral record delete. Resolve ID via list_collateral_types. System/base types
    are protected, and types with subtypes cannot be deleted. Returns a preview first;
    only call again with the same confirmationToken after explicit user confirmation.
    Returns success/error; verify by listing types afterward. Never remove dependencies automatically.
    """
    if main_type_id <= 0:
        return {"error": "main_type_id must be positive."}
    current = _type(main_type_id, auth_token)
    if "error" in current:
        return current
    children = _get(f"/collateral/mainType/{main_type_id}/subTypes", auth_token)
    if isinstance(children, dict) and "error" in children:
        return children
    rows = children if isinstance(children, list) else children.get("data") or children.get("subTypes") or []
    if rows:
        return {"error": "Type has subtypes. No deletion attempted. Review its dependencies first."}
    return _apply("delete_collateral_type", current, {}, {"mainTypeId": main_type_id}, auth_token, confirmationToken, f"/collateral/mainType/{main_type_id}", deleting=True)


@mcp.tool()
def update_collateral_subtype(sub_type_id: int, sub_type_name: Optional[str] = None,
        ltv: Optional[float] = None, policy_discount: Optional[float] = None,
        recovery_rate: Optional[float] = None, max_lien_limit: Optional[int] = None,
        collateral_code: Optional[str] = None, description: Optional[str] = None,
        is_active: Optional[bool] = None, confirmationToken: str = "", auth_token: str = "") -> dict:
    """Update policy/name/status of a CUSTOM collateral SUBTYPE, not a collateral record.

    Resolve numeric sub_type_id with get_collateral_subtypes. Parent type is permanent.
    ltv + policy_discount must equal 100; when only one is supplied, derive the other.
    recovery_rate is 0-100; collateral_code max 10 characters; max_lien_limit is a numeric
    lien catalog ID from get_lien_position_catalog, not the label '1st'. Reads current record
    and preserves unspecified fields. Returns preview first; pass its token only after user
    confirmation. System/base subtypes protected. Read subtypes again to verify success.
    """
    if sub_type_id <= 0:
        return {"error": "sub_type_id must be positive."}
    changes = {}
    if sub_type_name is not None:
        if not sub_type_name.strip() or len(sub_type_name.strip()) > 100:
            return {"error": "Subtype name must contain 1-100 characters."}
        changes["subTypeName"] = sub_type_name.strip()
    if ltv is not None or policy_discount is not None:
        ltv = 100 - policy_discount if ltv is None else ltv
        policy_discount = 100 - ltv if policy_discount is None else policy_discount
        if not all(math.isfinite(v) and 0 <= v <= 100 for v in (ltv, policy_discount)) or round(ltv + policy_discount, 2) != 100:
            return {"error": "LTV and discount must be finite values between 0 and 100 and sum to 100."}
        changes.update(ltv=ltv, policyCollateralDiscount=policy_discount)
    if recovery_rate is not None:
        if not math.isfinite(recovery_rate) or not 0 <= recovery_rate <= 100:
            return {"error": "Recovery rate must be between 0 and 100."}
        changes["recoveryRate"] = recovery_rate
    if max_lien_limit is not None:
        catalog = _get("/collateral/catalogs?catalogType=lien_position", auth_token)
        if isinstance(catalog, dict) and "error" in catalog:
            return catalog
        rows = catalog if isinstance(catalog, list) else catalog.get("lienPosition") or catalog.get("data") or []
        if not any(str(row.get("catalogId")) == str(max_lien_limit) for row in rows):
            return {"error": "Choose a valid max_lien_limit catalog ID from get_lien_position_catalog."}
        changes["maxLienLimit"] = max_lien_limit
    if collateral_code is not None:
        if not collateral_code.strip() or len(collateral_code) > 10:
            return {"error": "Collateral code must contain 1-10 characters and be unique."}
        changes["collateralCode"] = collateral_code
    if description is not None:
        changes["subTypeDescription"] = description
    if is_active is not None:
        changes["isActive"] = is_active
    if not changes:
        return {"error": "Provide at least one field to change."}
    return _apply("update_collateral_subtype", _subtype(sub_type_id, auth_token), changes, {"subTypeId": sub_type_id}, auth_token, confirmationToken, "/collateral/subType")


@mcp.tool()
def delete_collateral_subtype(sub_type_id: int, confirmationToken: str = "", auth_token: str = "") -> dict:
    """Permanently delete a CUSTOM collateral SUBTYPE by its numeric sub_type_id.

    Resolve it with get_collateral_subtypes; not a record ID. System/base subtypes protected.
    Existing collateral records can prevent deletion; LOS enforces that dependency.
    Preview first, then matching confirmationToken after explicit user approval. Never
    delete associated collateral records automatically. Returns success/error; list subtypes to verify.
    """
    if sub_type_id <= 0:
        return {"error": "sub_type_id must be positive."}
    return _apply("delete_collateral_subtype", _subtype(sub_type_id, auth_token), {}, {"subTypeId": sub_type_id}, auth_token, confirmationToken, f"/collateral/subType/{sub_type_id}", deleting=True)
