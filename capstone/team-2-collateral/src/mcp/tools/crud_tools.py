"""Team 2 Capstone -- Collateral write tools (all 5 behind confirmation gate).

Tools:
  1. create_collateral_type    -- add a new type to the taxonomy
  2. create_collateral_subtype -- add a rated subtype under a type
  3. create_collateral         -- create a collateral record
  4. update_collateral         -- update fields on an existing record
  5. delete_collateral         -- permanently delete a collateral record

Confirmation gate pattern (every write):
  First call  -> returns requiresConfirmation=true + preview + confirmationToken (NOTHING written)
  User confirms
  Second call -> same args + confirmationToken -> actual write

Pre-flight validation:
  - create_collateral_type:    name <= 100 chars, typeCode auto-derived
  - create_collateral_subtype: ltv+discount=100, recovery_rate required (DB NOT NULL),
                                name<=100 chars, code<=10 chars, default lien=1st
  - create_collateral:         subTypeId required, owner required, name<=300 chars
  - update_collateral:         at least one field required, value>=0
  - delete_collateral:         strong warning, prerequisites listed

Reference:
  collateral_agent_src/mcp/crud/tools/crud/configuration.py
  collateral_agent_src/mcp/crud/tools/crud/collateral.py
  collateral_agent_src/src/service/admin/service.py
  collateral_agent_src/src/service/crud/los_client.py

DB (coll schema):
  tb_main_type:   main_type_id, main_type_name, type_code (auto), is_base, is_deleted
  tb_sub_type:    sub_type_id, sub_type_name, loan_to_value NOT NULL, policy_coll_discount,
                  max_lien_limit NOT NULL (FK catalog), recovery_rate NOT NULL, collateral_code
  tb_collateral:  collateral_id, unique_id (XYZ...COL), collateral_name, collateral_value,
                  sub_type_id NOT NULL (PERMANENT FK), valuation_source (FK catalog)
"""

import hashlib
import json
import logging
import os
import re
from typing import List, Optional

import httpx

from mcp_instance import mcp
from tools.read_tools import (
    NO_TOKEN_ERROR, NOT_CONFIGURED_ERROR, TIMEOUT,
    _auth_headers, _bare, _base_url, _friendly_error, _get,
)

logger = logging.getLogger(__name__)

# Gate salt -- tokens from one deployment are invalid in another
_GATE_SALT = os.environ.get("SERVICE_NAME", "team-2-collateral")

# Field limits from LOS varchar constraints (confirmed from DB schema)
_TYPE_NAME_MAX = 100    # coll.tb_main_type.main_type_name
_SUBTYPE_NAME_MAX = 100 # coll.tb_sub_type.sub_type_name
_COLL_NAME_MAX = 300    # coll.tb_collateral.collateral_name
_CODE_MAX = 10          # coll.tb_sub_type.collateral_code (globally unique)


# =============================================================================
# Confirmation gate
# =============================================================================

def confirmation_token(kind: str, args: dict) -> str:
    """SHA-256 hash bound to action kind + exact args + deployment salt.
    Same args -> same token every time. Changed args -> different token.
    """
    canonical = json.dumps({"kind": kind, "args": args}, sort_keys=True, default=str)
    return hashlib.sha256(f"{_GATE_SALT}|{canonical}".encode()).hexdigest()[:16]


def confirmation_gate(kind: str, args: dict, token: str, preview: dict, action_text: str) -> dict | None:
    """Return preview dict (nothing written) or None (proceed with write).

    Returns None ONLY when: a token was provided AND it matches the hash of the exact args.
    If the user changed any field, the hash changes -> token rejected -> new preview shown.
    """
    if token and token == confirmation_token(kind, args):
        return None
    return {
        "requiresConfirmation": True,
        "preview": preview,
        "confirmationToken": confirmation_token(kind, args),
        "confirmation_reason": "arguments_changed_or_token_missing" if token else "preview_required",
        "instructions": (
            f"Nothing has been saved yet. Show the user these details, "
            f"ask them to confirm they want to {action_text}, and END YOUR TURN. "
            "Only after they confirm, call this tool again with the same arguments "
            "plus this confirmationToken. If they change anything, call again with "
            "the change to get a new preview. Never say this is done before the "
            "tool result confirms it."
            + (" (The confirmationToken you sent does not match -- details may have changed.)" if token else "")
        ),
    }


# =============================================================================
# HTTP helpers
# =============================================================================

def _post(path: str, body: dict, token: str) -> dict:
    """POST to the LOS API and return parsed JSON or error dict."""
    bare = _bare(token)
    if not bare:
        return {"error": "No user token reached this tool -- ask the user to sign in again."}
    url = f"{_base_url()}{path}"
    try:
        resp = httpx.post(url, json=body, headers=_auth_headers(bare), timeout=TIMEOUT)
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time. The change may or may not have been saved -- read before retrying.", "outcome_unknown": True, "retry_allowed": False}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API -- check VPN or network connection."}
    logger.info("POST %s -> %s", path, resp.status_code)
    if resp.status_code >= 500:
        return {"error": "LOS returned a server error. The save outcome is unknown; do not claim nothing was written or repeat the write. Search/read the record first.", "http_status": resp.status_code, "outcome_unknown": True, "retry_allowed": False}
    if resp.status_code not in (200, 201):
        return _friendly_error(resp.status_code, body.get("mainTypeName") or body.get("collateralName") or "")
    return resp.json() if resp.text else {"success": True}


def _put(path: str, body: dict, token: str) -> dict:
    """PUT to the LOS API and return parsed JSON or error dict."""
    bare = _bare(token)
    if not bare:
        return {"error": "No user token reached this tool -- ask the user to sign in again."}
    url = f"{_base_url()}{path}"
    try:
        resp = httpx.put(url, json=body, headers=_auth_headers(bare), timeout=TIMEOUT)
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time. The change may or may not have been saved -- read before retrying.", "outcome_unknown": True, "retry_allowed": False}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API -- check VPN or network connection."}
    logger.info("PUT %s -> %s", path, resp.status_code)
    if resp.status_code >= 500:
        return {"error": "LOS returned a server error. Read before retrying; the save outcome is unknown.", "http_status": resp.status_code, "outcome_unknown": True, "retry_allowed": False}
    if resp.status_code in (200, 201, 204):
        return resp.json() if resp.text else {"success": True}
    return _friendly_error(resp.status_code, body.get("collateralId") or "")


def _get_record(collateral_id: str, token: str) -> dict:
    """GET /collateral/records/{collateralId} -- full editable record (NOT the snapshot).

    Required before every PUT because the LOS treats PUT /collateral/records as a full replace:
    any field not sent in the body is overwritten with null. This call fetches the current record
    so we can merge only the user's changes over it and re-send everything.

    Reference: collateral_agent_src/src/service/crud/los_client.py -> get_record()
    """
    if not _base_url():
        return NOT_CONFIGURED_ERROR
    if not _bare(token):
        return NO_TOKEN_ERROR
    url = f"{_base_url()}/collateral/records/{collateral_id}"
    try:
        resp = httpx.get(url, headers=_auth_headers(_bare(token)), timeout=TIMEOUT)
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time."}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API."}
    if resp.status_code != 200:
        return _friendly_error(resp.status_code, context=collateral_id)
    return resp.json()


def _create_default_sections(path: str, token: str) -> dict:
    """POST default sections (Overview, Collateral Files, Pledged Loans) after subtype creation.

    Reference: collateral_agent_src/src/service/admin/service.py -> _create_default_sections()
    Creates sections one at a time in order -- mirrors what the admin UI does.
    Endpoint: POST /collateral/subtype/{subTypeId}/section
    DB: coll.tb_section linked to sub_type_id
    """
    _DEFAULT_SECTIONS = ("Overview", "Collateral Files", "Pledged Loans")
    created = []
    errors = []
    bare = _bare(token)
    for section_name in _DEFAULT_SECTIONS:
        url = f"{_base_url()}{path}"
        try:
            resp = httpx.post(
                url,
                json=[{"sectionName": section_name, "sectionDetails": "", "defaultSectionName": section_name}],
                headers=_auth_headers(bare),
                timeout=TIMEOUT,
            )
            if resp.status_code in (200, 201):
                created.append(section_name)
            else:
                errors.append(f"{section_name}: HTTP {resp.status_code}")
        except Exception as exc:
            errors.append(f"{section_name}: {exc}")
    return {"created": created, "errors": errors}


# =============================================================================
# Validation helpers
# =============================================================================

def _derive_type_code(name: str) -> str:
    """Auto-derive typeCode from mainTypeName.
    Mirrors collateral-service common.utils.removeSpaceAddUnderscore.
    Rule: spaces->underscores, non-alpha stripped, lowercase.
    Example: "Commercial Real Estate" -> "commercial_real_estate"
    DB column: coll.tb_main_type.type_code
    """
    collapsed = re.sub(r"\s+", "_", str(name).strip())
    return re.sub(r"[^A-Za-z_]", "", collapsed).strip("_").lower()


def _validate_ltv_discount(ltv, discount):
    """Validate that ltv + policyCollateralDiscount = 100.
    Reference: service/admin/service.py -> _normalize_ltv_discount()
    DB columns: coll.tb_sub_type.loan_to_value + policy_coll_discount
    """
    try:
        ltv_n = round(float(ltv), 2)
        disc_n = round(float(discount), 2)
    except (TypeError, ValueError):
        return None, None, "ltv and policyCollateralDiscount must be numbers."
    if ltv_n < 0 or ltv_n > 100:
        return None, None, "ltv (advance rate) must be between 0 and 100."
    if round(ltv_n + disc_n, 2) != 100:
        return None, None, f"ltv ({ltv_n}) + policyDiscount ({disc_n}) = {round(ltv_n + disc_n, 2)} -- must equal exactly 100."
    return ltv_n, disc_n, None


# =============================================================================
# TOOL 1 -- create_collateral_type
# Endpoint: POST /collateral/mainType
# Reference: mcp/crud/tools/crud/configuration.py -> create_collateral_type()
#
# Key improvements over reference:
#   - Full confirmation gate (reference writes immediately with no preview)
#   - Pre-flight name length validation
#   - Shows auto-derived typeCode in preview so user knows before confirming
# =============================================================================
@mcp.tool()
def create_collateral_type(
    main_type_name: str,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a new collateral type (taxonomy category for collateral records).

    Shows a preview first -- NOTHING is written until the user confirms.
    Returns the new mainTypeId and auto-derived typeCode on success.

    Returns on success: {success, mainTypeId, mainTypeName, typeCode, message}
    Returns on first call: {requiresConfirmation, preview, confirmationToken, instructions}

    Use when: user explicitly asks to add a new collateral type.
    Do NOT use to create a subtype -- use create_collateral_subtype for that.
    Do NOT delete system types (is_base=true: CRE, Equipment, etc.) -- LOS refuses.

    Rules:
    - main_type_name max 100 characters (DB: coll.tb_main_type.main_type_name varchar cap)
    - typeCode is auto-derived: spaces->underscores, non-alpha stripped, lowercase
    - Only custom types can be deleted later; system base types cannot

    Args:
        main_type_name:    Display name for the new type (e.g. "Medical Equipment")
        confirmationToken: Returned by the preview call -- pass back to confirm the write
        auth_token:        Injected automatically by AuthTokenHook -- do not supply this
    """
    name = (main_type_name or "").strip()
    if not name:
        return {"error": "main_type_name is required."}
    if len(name) > _TYPE_NAME_MAX:
        return {"error": f"main_type_name must be {_TYPE_NAME_MAX} characters or less (got {len(name)})."}

    type_code = _derive_type_code(name)
    args = {"main_type_name": name}

    gate = confirmation_gate(
        "create_collateral_type", args, confirmationToken,
        preview={
            "mainTypeName": name,
            "typeCode": type_code,
            "note": "typeCode is auto-derived and cannot be changed after creation.",
        },
        action_text=f"create collateral type '{name}' (typeCode: {type_code})",
    )
    if gate:
        return gate

    result = _post("/collateral/mainType", {"mainTypeName": name}, auth_token)
    if "error" in result:
        return result

    return {
        "success": True,
        "mainTypeId": result.get("mainTypeId") or result.get("main_type_id"),
        "mainTypeName": result.get("mainTypeName") or name,
        "typeCode": result.get("typeCode") or type_code,
        "message": f"Collateral type '{name}' created successfully.",
    }


# =============================================================================
# TOOL 2 -- create_collateral_subtype
# Endpoint: POST /collateral/subType
# Reference: mcp/crud/tools/crud/configuration.py -> create_collateral_subtype()
#
# Key improvements over reference:
#   - Full confirmation gate (reference writes immediately)
#   - recovery_rate made REQUIRED (DB NOT NULL, no default -- reference misses this)
#   - ltv+discount=100 pre-flight validation
#   - Auto-derives policy_discount if only ltv given
#   - maxLienLimit defaults to "1st" (matches reference service behavior)
#   - Automatic default sections creation after subtype creation
# =============================================================================
@mcp.tool()
def create_collateral_subtype(
    main_type_id: int,
    sub_type_name: str,
    ltv: float,
    recovery_rate: float,
    max_lien_limit: Optional[int] = None,
    policy_discount: Optional[float] = None,
    collateral_code: Optional[str] = None,
    sub_type_description: Optional[str] = None,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a new collateral subtype under an existing type.

    Shows a preview first -- NOTHING is written until the user confirms.
    Returns the new subTypeId on success. Default sections (Overview, Collateral Files,
    Pledged Loans) are added automatically after creation.

    Returns on success: {success, subTypeId, subTypeName, mainTypeId, ltv, policyDiscount,
                         recoveryRate, maxLienLimit, defaultSectionsCreated, message}
    Returns on first call: {requiresConfirmation, preview, confirmationToken, instructions}

    REQUIRED (confirmed by DB NOT NULL constraints):
    - main_type_id:   numeric type ID -- call list_collateral_types first to get it
    - sub_type_name:  display name <= 100 characters
    - ltv:            advance rate 0-100 (e.g. 75 = 75% advance rate)
    - recovery_rate:  expected recovery % 0-100 -- DB NOT NULL, no default (e.g. 68.0)

    OPTIONAL:
    - policy_discount: haircut 0-100. MUST equal 100-ltv. Auto-derived if omitted.
    - max_lien_limit:  catalogId from get_lien_position_catalog. Defaults to 1st (1000008).
    - collateral_code: short unique code <= 10 chars (globally unique across tenant)
    - sub_type_description: free-text description

    DB columns (coll.tb_sub_type):
    - loan_to_value     NOT NULL  <- ltv
    - policy_coll_discount        <- auto-derived as 100-ltv if omitted
    - max_lien_limit    NOT NULL  <- catalogId FK (default 1st=1000008)
    - recovery_rate     NOT NULL  <- REQUIRED, range 0-100
    - collateral_code             <- optional, globally unique in tenant

    POC Gateway: main_type_id, sub_type_name, ltv [REQUIRED]; rest in details dict.
    Our tool exposes all as named params for model clarity.

    Args:
        main_type_id:        Parent type numeric ID (from list_collateral_types)
        sub_type_name:       Display name <= 100 chars (e.g. "Multi-Family CRE")
        ltv:                 Advance rate 0-100 (e.g. 75)
        recovery_rate:       Expected recovery % 0-100 -- DB NOT NULL (e.g. 68.0)
        max_lien_limit:      Catalog ID for lien position (default 1000008="1st")
        policy_discount:     Haircut 0-100 (must equal 100-ltv). Auto-derived if omitted.
        collateral_code:     Short unique code <= 10 chars (optional)
        sub_type_description: Description text (optional)
        confirmationToken:   Returned by preview -- pass back to confirm
        auth_token:          Injected by AuthTokenHook -- do not supply this
    """
    name = (sub_type_name or "").strip()
    if not name:
        return {"error": "sub_type_name is required."}
    if not main_type_id:
        return {"error": "main_type_id is required -- call list_collateral_types first."}
    if len(name) > _SUBTYPE_NAME_MAX:
        return {"error": f"sub_type_name must be {_SUBTYPE_NAME_MAX} characters or less (got {len(name)})."}
    if collateral_code and len(str(collateral_code)) > _CODE_MAX:
        return {"error": f"collateral_code must be {_CODE_MAX} characters or less (globally unique). Got {len(str(collateral_code))}."}

    # recovery_rate is NOT NULL in coll.tb_sub_type with no default
    if recovery_rate is None:
        return {"error": "recovery_rate is required (DB NOT NULL, no default). Valid range: 0-100."}
    try:
        rr = round(float(recovery_rate), 2)
    except (TypeError, ValueError):
        return {"error": "recovery_rate must be a number between 0 and 100."}
    if rr < 0 or rr > 100:
        return {"error": f"recovery_rate must be between 0 and 100 (got {rr})."}

    # Auto-derive policy_discount if not provided
    if policy_discount is None:
        policy_discount = round(100 - float(ltv), 2)

    ltv_n, disc_n, err = _validate_ltv_discount(ltv, policy_discount)
    if err:
        return {"error": err}

    # Default to "1st" lien position -- matches reference service.py behavior
    effective_lien = max_lien_limit if max_lien_limit is not None else 1000008
    _LIEN_LABELS = {1000008: "1st", 1000009: "2nd", 1000010: "3rd", 1000011: "4th"}

    args = {
        "main_type_id": main_type_id,
        "sub_type_name": name,
        "ltv": ltv_n,
        "policy_discount": disc_n,
        "max_lien_limit": effective_lien,
        "recovery_rate": rr,
        "collateral_code": collateral_code,
        "sub_type_description": sub_type_description,
    }

    gate = confirmation_gate(
        "create_collateral_subtype", args, confirmationToken,
        preview={
            "parentTypeId": main_type_id,
            "subTypeName": name,
            "ltv": ltv_n,
            "policyDiscount": disc_n,
            "ltvPlusDiscount": f"{ltv_n} + {disc_n} = {round(ltv_n + disc_n, 2)}",
            "maxLienLimit": _LIEN_LABELS.get(effective_lien, str(effective_lien)),
            "maxLienLimitId": effective_lien,
            "recoveryRate": rr,
            "collateralCode": collateral_code,
            "description": sub_type_description,
            "defaultSections": ["Overview", "Collateral Files", "Pledged Loans"],
            "note": "maxLienLimit defaults to '1st' when not provided." if max_lien_limit is None else None,
        },
        action_text=f"create subtype '{name}' with LTV {ltv_n}% and recovery rate {rr}%",
    )
    if gate:
        return gate

    payload = {
        "mainTypeId": main_type_id,
        "subTypeName": name,
        "ltv": ltv_n,
        "policyCollateralDiscount": disc_n,
        "maxLienLimit": effective_lien,
        "recoveryRate": rr,
        "isActive": True,
    }
    if collateral_code:
        payload["collateralCode"] = collateral_code
    if sub_type_description:
        payload["subTypeDescription"] = sub_type_description

    result = _post("/collateral/subType", payload, auth_token)
    if "error" in result:
        return result

    sub_type_id = result.get("subTypeId") or result.get("sub_type_id")

    # Create default sections -- mirrors what the admin UI does after subtype creation
    sections_result = {"created": [], "errors": []}
    if sub_type_id:
        sections_result = _create_default_sections(f"/collateral/subtype/{sub_type_id}/section", auth_token)

    return {
        "success": True,
        "subTypeId": sub_type_id,
        "subTypeName": result.get("subTypeName") or name,
        "mainTypeId": main_type_id,
        "ltv": ltv_n,
        "policyDiscount": disc_n,
        "recoveryRate": rr,
        "maxLienLimit": _LIEN_LABELS.get(effective_lien, str(effective_lien)),
        "defaultSectionsCreated": sections_result.get("created", []),
        "defaultSectionErrors": sections_result.get("errors", []) or None,
        "message": f"Collateral subtype '{name}' created under type {main_type_id}.",
    }


# =============================================================================
# TOOL 3 -- create_collateral
# Endpoint: POST /collateral/records
# Reference: mcp/crud/tools/crud/collateral.py -> create_collateral()
#
# Key improvements over reference:
#   - Full confirmation gate with explicit preview
#   - owner_entity_id required at preview (not just at confirmed call)
#   - valuation_source_id and ownership_type_id exposed as named params
#   - Navigation URL in response
# =============================================================================
@mcp.tool()
def create_collateral(
    collateral_name: str,
    sub_type_id: int,
    owner_entity_id: str,
    owner_percent: Optional[float] = None,
    collateral_value: Optional[float] = None,
    ownership_type_id: Optional[int] = None,
    valuation_source_id: Optional[int] = None,
    valuation_date: Optional[str] = None,
    description: Optional[str] = None,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Create a new collateral record under an existing subtype.

    Shows a preview first -- NOTHING is written until the user confirms.
    Returns the new collateralId (XYZ...COL format) and a navigation URL on success.

    Returns on success: {success, collateralId, collateralName, subTypeId, message, navigationUrl}
    Returns on first call: {requiresConfirmation, preview, confirmationToken, instructions}

    REQUIRED:
    - collateral_name:   display name <= 300 chars (DB: coll.tb_collateral.collateral_name)
    - sub_type_id:       numeric subtype ID from get_collateral_subtypes -- PERMANENT after creation
    - owner_entity_id:   entity ID of borrower/owner (e.g. XYZ0082813I) -- LOS requires at least one owner

    OPTIONAL:
    - owner_percent:         ownership % 0-100 (defaults to 100 if owner_entity_id given)
    - collateral_value:      market value in dollars (must be >= 0)
    - ownership_type_id:     catalogId from get_collateral_catalogs("ownership_type")
                             e.g. 1000967=Sole Ownership, 1000964=Joint Tenancy
    - valuation_source_id:   catalogId from get_collateral_catalogs("valuation_source")
                             e.g. 1000000=Appraisal, 1000005=Internal Evaluation
    - valuation_date:        ISO format YYYY-MM-DD
    - description:           free-text description

    DB columns (coll.tb_collateral):
    - sub_type_id NOT NULL FK  <- PERMANENT, cannot change after creation
    - unique_id                <- auto-generated as XYZ...COL
    - valuation_source         <- FK to coll.tb_catalog(catalog_type='valuation_source')
    coll.tb_collateral_owner:
    - entity_id NOT NULL       <- owner_entity_id

    Args:
        collateral_name:    Display name <= 300 chars (e.g. "123 Main Street")
        sub_type_id:        Numeric subtype ID -- PERMANENT after creation
        owner_entity_id:    Entity ID of owner/borrower (e.g. XYZ0082813I) -- required by LOS
        owner_percent:      Ownership % 0-100 (defaults to 100)
        collateral_value:   Market value in dollars (optional, must be >= 0)
        ownership_type_id:  Catalog ID for ownership structure (from get_collateral_catalogs)
        valuation_source_id: Catalog ID for valuation method (from get_collateral_catalogs)
        valuation_date:     Valuation date YYYY-MM-DD (optional)
        description:        Description text (optional)
        confirmationToken:  Returned by preview -- pass back to confirm
        auth_token:         Injected by AuthTokenHook -- do not supply this
    """
    name = (collateral_name or "").strip()
    if not name:
        return {"error": "collateral_name is required."}
    if not sub_type_id:
        return {"error": "sub_type_id is required (from get_collateral_subtypes) -- PERMANENT after creation."}
    if not owner_entity_id:
        return {"error": "owner_entity_id is required. The LOS requires at least one owner. Provide the entity ID (e.g. XYZ0082813I)."}
    if len(name) > _COLL_NAME_MAX:
        return {"error": f"collateral_name must be {_COLL_NAME_MAX} characters or less (got {len(name)})."}
    if collateral_value is not None and collateral_value < 0:
        return {"error": "collateral_value must be 0 or greater."}

    if owner_percent is not None and not 0 <= owner_percent <= 100:
        return {"error": "owner_percent must be between 0 and 100."}

    args = {
        "collateral_name": name,
        "sub_type_id": sub_type_id,
        "owner_entity_id": owner_entity_id,
        "owner_percent": float(owner_percent if owner_percent is not None else 100),
        "collateral_value": collateral_value,
        "valuation_source_id": valuation_source_id,
        "ownership_type_id": ownership_type_id,
        "valuation_date": valuation_date,
        "description": description,
    }

    gate = confirmation_gate(
        "create_collateral", args, confirmationToken,
        preview={
            "collateralName": name,
            "subTypeId": sub_type_id,
            "ownerEntityId": owner_entity_id,
            "ownerPercent": owner_percent if owner_percent is not None else 100,
            "ownershipTypeId": ownership_type_id,
            "collateralValue": collateral_value,
            "valuationSourceId": valuation_source_id,
            "valuationDate": valuation_date,
            "description": description,
            "warning": "subTypeId is PERMANENT and cannot be changed after creation.",
        },
        action_text=f"create collateral '{name}' under subtype {sub_type_id}",
    )
    if gate:
        return gate

    subtype = _get(f"/collateral/subType/{sub_type_id}", auth_token, "collateral subtype")
    if isinstance(subtype, dict) and "error" in subtype:
        return subtype
    if not isinstance(subtype, dict) or not subtype.get("mainTypeCode"):
        return {"error": "Could not resolve the subtype's main type code. No create request was sent."}
    payload: dict = {
        "collateralName": name,
        "subTypeId": sub_type_id,
        "mainTypeCode": subtype["mainTypeCode"],
        "collateralValue": collateral_value,
        "valuationSource": valuation_source_id,
        "valuationDate": valuation_date,
        "description": description,
        "collateralCode": None,
        "address": {key: None for key in ("address1", "address2", "city", "state", "zipcode", "country", "county", "msa", "coordinates")},
        "rManager": None,
        "numberOfCopies": "",
    }
    if collateral_value is not None:
        payload["collateralValue"] = collateral_value
    if valuation_date:
        payload["valuationDate"] = valuation_date
    if valuation_source_id is not None:
        payload["valuationSource"] = valuation_source_id
    if description:
        payload["description"] = description
    owner_entry: dict = {
        "entityId": owner_entity_id,
        "ownerPercent": owner_percent if owner_percent is not None else 100,
        "isPrimaryOwner": True,
    }
    if ownership_type_id is not None:
        owner_entry["ownershipType"] = ownership_type_id
    payload["owner"] = [owner_entry]

    result = _post("/collateral/records", payload, auth_token)
    if "error" in result:
        return result

    if isinstance(result, list):
        result = result[0] if result else {}
    coll_id = result.get("collateralId") or result.get("collateralUniqueId") or result.get("unique_id")
    if not coll_id:
        return {"error": "LOS returned no new collateral ID. Check by name before retrying; the outcome is unknown.", "outcome_unknown": True, "retry_allowed": False}
    realm = result.get("realm", "")

    return {
        "success": True,
        "collateralId": coll_id,
        "collateralName": result.get("collateralName") or name,
        "subTypeId": sub_type_id,
        "message": f"Collateral '{name}' created successfully.",
        "navigationUrl": f"https://{realm}.cyncsoftware.com/collateral/{coll_id}" if coll_id and realm else None,
    }


# =============================================================================
# TOOL 4 -- update_collateral
# Endpoint: PUT /collateral/records
# Reference: mcp/crud/tools/crud/collateral.py -> update_collateral()
#            collateral_agent_src/src/service/crud/los_client.py -> update_record()
#
# Key rule: pass ONLY fields that change -- the LOS reads the current record and
# merges. Never re-send fields that aren't changing.
# =============================================================================
@mcp.tool()
def update_collateral(
    collateral_id: str,
    collateral_name: Optional[str] = None,
    collateral_value: Optional[float] = None,
    valuation_date: Optional[str] = None,
    valuation_source_id: Optional[int] = None,
    description: Optional[str] = None,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Update an existing collateral record -- only the fields you provide will change.

    Shows a preview first -- NOTHING is written until the user confirms.
    Pass ONLY the fields that need to change -- the LOS reads the current record
    and merges your changes. Never re-send unchanged fields.

    Returns on success: {success, collateralId, updatedFields, message}
    Returns on first call: {requiresConfirmation, preview{collateralId, fieldsToUpdate, note},
                            confirmationToken, instructions}

    Use when: user asks to update specific fields on an existing collateral record.
    Do NOT use to update subtype or type -- those are permanent after creation.
    Call get_collateral_snapshot first if you need to see current values.

    Rules:
    - collateral_id required (XYZ...COL format, e.g. XYZ0045836COL)
    - collateral_value must be 0 or positive if provided
    - valuation_date must be ISO format YYYY-MM-DD if provided
    - valuation_source_id: catalogId from get_collateral_catalogs("valuation_source")
      e.g. 1000000=Appraisal, 1000005=Internal Evaluation, 1000146=Tax Assessed Value
    - At least ONE field must be provided (empty update rejected)

    DB: coll.tb_collateral -- collateral_name, collateral_value, valuation_date,
        valuation_source (FK to coll.tb_catalog)
    Reference: collateral_agent_src/src/service/crud/los_client.py -> update_record()

    Args:
        collateral_id:      Collateral ID (XYZ...COL) -- required
        collateral_name:    New display name (optional, max 300 chars)
        collateral_value:   New market value in dollars (optional, must be >= 0)
        valuation_date:     New valuation date YYYY-MM-DD (optional)
        valuation_source_id: Catalog ID for valuation method (from get_collateral_catalogs)
        description:        New description text (optional)
        confirmationToken:  Returned by preview -- pass back to confirm
        auth_token:         Injected by AuthTokenHook -- do not supply this
    """
    if not collateral_id:
        return {"error": "collateral_id is required (format XYZ...COL, e.g. XYZ0045836COL)."}
    if collateral_value is not None and collateral_value < 0:
        return {"error": "collateral_value must be 0 or greater."}
    if collateral_name and len(collateral_name) > _COLL_NAME_MAX:
        return {"error": f"collateral_name must be {_COLL_NAME_MAX} characters or less."}

    changes: dict = {}
    if collateral_name is not None:
        changes["collateralName"] = collateral_name
    if collateral_value is not None:
        changes["collateralValue"] = collateral_value
    if valuation_date is not None:
        changes["valuationDate"] = valuation_date
    if valuation_source_id is not None:
        changes["valuationSource"] = valuation_source_id
    if description is not None:
        changes["description"] = description

    if not changes:
        return {"error": "No fields to update. Provide at least one of: collateral_name, collateral_value, valuation_date, valuation_source_id, description."}

    args = {"collateral_id": collateral_id, **changes}
    logger.info("update_collateral: %s fields=%s token_sent=%s", collateral_id, sorted(changes), bool(confirmationToken))

    gate = confirmation_gate(
        "update_collateral", args, confirmationToken,
        preview={
            "collateralId": collateral_id,
            "fieldsToUpdate": changes,
            "note": "Only the listed fields will be updated. All other fields remain unchanged.",
        },
        action_text=f"update collateral {collateral_id} with these changes",
    )
    if gate:
        return gate

    # GET the full current record first -- PUT is a full replace on the LOS side.
    # Sending only the changed fields would wipe every other field (name, owners, address, etc.)
    # Reference: collateral_agent_src/src/service/crud/cl_crud_tools.py -> _update_collateral()
    bare_token = _bare(auth_token)
    logger.info("update_collateral: GET current record for %s", collateral_id)
    current = _get_record(collateral_id, bare_token)
    if "error" in current:
        logger.warning("update_collateral: GET failed for %s: %s", collateral_id, current["error"])
        return {"error": f"Could not read collateral {collateral_id} before updating: {current['error']}"}
    if not current.get("collateralId"):
        logger.warning("update_collateral: record %s not found in GET response", collateral_id)
        return {"error": f"Collateral {collateral_id} not found -- cannot update."}

    # Merge: start from the full current record, overlay only the user's changed fields.
    payload = dict(current)
    payload.update(changes)

    # Ensure collateralValue is numeric -- Postgres returns it as a string from GET
    if "collateralValue" in payload:
        try:
            payload["collateralValue"] = float(payload["collateralValue"])
        except (ValueError, TypeError):
            pass

    logger.info("update_collateral: PUT %s with fields=%s", collateral_id, sorted(changes))
    result = _put("/collateral/records", payload, bare_token)
    if "error" in result:
        logger.warning("update_collateral: PUT failed for %s: %s", collateral_id, result["error"])
        return result

    logger.info("update_collateral: success for %s", collateral_id)
    return {
        "success": True,
        "collateralId": collateral_id,
        "updatedFields": list(changes.keys()),
        "message": f"Collateral {collateral_id} updated successfully.",
    }


# =============================================================================
# TOOL 5 -- delete_collateral
# Endpoint: DELETE /collateral/records/{collateralId}
# Reference: mcp/crud/tools/crud/collateral.py -> delete_collateral()
#            collateral_agent_src/src/service/crud/los_client.py -> delete_record()
#
# DESTRUCTIVE -- cannot be undone. The LOS refuses deletion when:
#   - Collateral is pledged to any in-process loan (unpledge first with delete_pledges)
#   - Collateral is on a booked loan (release first with release_collateral)
#   - A related loan is in the approval process
#
# DB: coll.tb_collateral -- soft delete (is_deleted = true)
# =============================================================================
@mcp.tool()
def delete_collateral(
    collateral_id: str,
    confirmationToken: str = "",
    auth_token: str = "",
) -> dict:
    """Permanently delete a collateral record. CANNOT be undone.

    Shows a preview first with a PERMANENT DELETE warning and prerequisites list.
    NOTHING is deleted until the user EXPLICITLY confirms.

    Returns on success: {success, collateralId, message}
    Returns on first call: {requiresConfirmation, preview{collateralId, action, warning,
                            prerequisites}, confirmationToken, instructions}

    Use only when user explicitly asks to delete a specific collateral record.
    Use get_collateral_snapshot FIRST to check pledges before attempting deletion.

    The LOS will REFUSE deletion with HTTP 400 if:
    - Collateral is pledged to any in-process loan -- must unpledge first
    - Collateral is on a booked loan -- must release first (release_collateral)
    - A related loan is in the approval process -- must wait

    If the LOS refuses, explain the reason and required steps clearly.

    Collateral ID format: alphanumeric ending in COL (e.g. XYZ0045836COL)
    DB: coll.tb_collateral -- soft delete flag (is_deleted = true, permanent from user perspective)
    Reference: collateral_agent_src/src/service/crud/los_client.py -> delete_record()

    Args:
        collateral_id:    Collateral ID to delete (XYZ...COL) -- PERMANENT
        confirmationToken: Returned by preview -- REQUIRED to confirm deletion
        auth_token:       Injected by AuthTokenHook -- do not supply this
    """
    if not collateral_id:
        return {"error": "collateral_id is required (format XYZ...COL, e.g. XYZ0045836COL)."}

    args = {"collateral_id": collateral_id}

    gate = confirmation_gate(
        "delete_collateral", args, confirmationToken,
        preview={
            "collateralId": collateral_id,
            "action": "PERMANENT DELETE",
            "warning": "This cannot be undone. The collateral record will be permanently removed from the system.",
            "prerequisites": [
                "Collateral must NOT be pledged to any in-process loan (check snapshot pledges)",
                "Collateral must NOT be on a booked loan",
                "No related loan can be in the approval process",
            ],
        },
        action_text=f"PERMANENTLY DELETE collateral {collateral_id} -- this cannot be undone",
    )
    if gate:
        return gate

    bare = _bare(auth_token)
    if not bare:
        return {"error": "No auth token -- cannot delete."}

    url = f"{_base_url()}/collateral/records/{collateral_id}"
    try:
        resp = httpx.delete(url, headers=_auth_headers(bare), timeout=TIMEOUT)
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time. The delete may or may not have happened -- check the record before retrying."}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API -- check VPN or network connection."}

    if resp.status_code in (200, 204):
        return {
            "success": True,
            "collateralId": collateral_id,
            "message": f"Collateral {collateral_id} permanently deleted.",
        }
    if resp.status_code == 400:
        return {
            "error": "LOS refused the deletion.",
            "detail": resp.text[:300] if resp.text else "The collateral may still be pledged to a loan.",
            "suggestion": "Call get_collateral_snapshot to check the pledges list. Unpledge from all in-process loans first, then try again.",
        }
    return _friendly_error(resp.status_code, context=collateral_id)
