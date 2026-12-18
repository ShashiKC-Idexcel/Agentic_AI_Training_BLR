"""Team 2 Capstone -- Collateral read tools.

Three read tools that cover the type/subtype taxonomy and lien position catalog.
Every tool:
  - declares auth_token: str = "" (AuthTokenHook fills it; FastMCP drops undeclared args)
  - reads LOS_API_BASE_URL from env
  - has a timeout with friendly error messages
  - returns only the fields the model needs (not raw API payloads)
  - never logs the token

Reference: collateral_agent_src/mcp/crud/tools/crud/lookups.py
           collateral_agent_src/src/service/admin/service.py
"""

import logging
import os

import httpx

from mcp_instance import mcp

logger = logging.getLogger(__name__)
TIMEOUT = 30  # Matches the production collateral HTTP client; no automatic mutation retries.
TIMEOUT_SECONDS = TIMEOUT  # alias used by services/

# Ready-made error dicts the service layer re-uses across tools
NO_TOKEN_ERROR = {"error": "No user token reached this tool -- ask the user to sign in again."}
NOT_CONFIGURED_ERROR = {"error": "LOS_API_BASE_URL is not configured -- check the runtime environment."}


def _first(record, *keys):
    return next((record[k] for k in keys if record.get(k) is not None), None)


def _base_url() -> str:
    return os.environ.get("LOS_API_BASE_URL", "").rstrip("/")


def _bare(token: str) -> str:
    """Strip Bearer prefix -- LOS API expects the bare JWT."""
    token = (token or "").strip()
    return token[len("Bearer "):].strip() if token.startswith("Bearer ") else token


def _auth_headers(token: str) -> dict:
    return {"Authorization": token, "Accept": "application/json", "Content-Type": "application/json"}


def _friendly_error(status: int, context: str = "") -> dict:
    """Convert HTTP error codes into actionable messages.
    Reference: collateral_agent_src/src/service/common/coll_utils.py
    """
    messages = {
        401: "Token expired -- ask the user to sign in again.",
        403: "Access denied -- you do not have permission for this operation.",
        404: f"Not found{': ' + context if context else ''}.",
        500: "LOS API returned an internal error -- try again shortly.",
    }
    return {"error": messages.get(status, f"Unexpected LOS error (HTTP {status}).")}


def _get(path: str, token: str, context: str = "") -> dict | list:
    """Shared GET helper -- returns parsed JSON or error dict."""
    bare = _bare(token)
    if not bare:
        return NO_TOKEN_ERROR
    if not _base_url():
        return NOT_CONFIGURED_ERROR
    url = f"{_base_url()}{path}"
    try:
        resp = httpx.get(url, headers=_auth_headers(bare), timeout=TIMEOUT)
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time -- try again shortly."}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API -- check VPN or network connection."}
    logger.info("GET %s -> %s", path, resp.status_code)
    if resp.status_code != 200:
        return _friendly_error(resp.status_code, context)
    return resp.json()


def _post(path: str, body: dict, token: str, context: str = "") -> dict | list:
    """Shared POST helper -- returns parsed JSON or error dict."""
    bare = _bare(token)
    if not bare:
        return NO_TOKEN_ERROR
    if not _base_url():
        return NOT_CONFIGURED_ERROR
    url = f"{_base_url()}{path}"
    try:
        resp = httpx.post(url, json=body, headers=_auth_headers(bare), timeout=TIMEOUT)
    except httpx.TimeoutException:
        return {"error": "LOS did not respond in time -- try again shortly."}
    except httpx.ConnectError:
        return {"error": "Cannot reach the LOS API -- check VPN or network connection."}
    logger.info("POST %s -> %s", path, resp.status_code)
    if resp.status_code not in (200, 201):
        return _friendly_error(resp.status_code, context)
    return resp.json()


def _json_body(method: str, path: str, response: "httpx.Response") -> dict:
    """Extract JSON body from a successful response, returning {} on empty 204."""
    try:
        return response.json() if response.text else {}
    except Exception:
        logger.warning("%s %s: could not parse JSON response", method, path)
        return {}


# =============================================================================
# TOOL 1 -- list_collateral_types
# Endpoint: GET /collateral/mainType
# Reference: service/admin/service.py -> list_collateral_types()
#
# Better than reference:
#   - Returns is_base flag so the model knows which types can't be deleted
#   - Sorts system types first (is_base=true), then custom types alphabetically
#   - Returns count + clear empty message
# =============================================================================
@mcp.tool()
def list_collateral_types(auth_token: str = "", name_filter: str = "", limit: int = 50, offset: int = 0) -> dict:
    """List collateral types from the real tenant API, with optional name filter and paging.

    Default returns at most 50. Use name_filter to resolve a name; use offset for subsequent
    pages. count is matching total; returned_count is this page. Never claim a page is all types.

    Returns each type's ID, name, typeCode, and whether it is a system base type.
    System base types (is_base=true) cannot be deleted -- only custom types can.

    Use this tool FIRST before creating a subtype -- you need the mainTypeId.
    Use when: user asks what types exist, wants to create a subtype, or needs a type ID.

    Do NOT use to look up subtypes -- use get_collateral_subtypes for that.

    DB source: coll.tb_main_type (is_deleted=false, is_active=true)
    """
    if not 1 <= limit <= 200 or offset < 0:
        return {"error": "limit must be 1-200 and offset must be nonnegative."}
    data = _get("/collateral/mainType", auth_token, "collateral types")
    if isinstance(data, dict) and "error" in data:
        return data

    items = data if isinstance(data, list) else (data.get("data") or data.get("types") or [])

    # Sort: system types first, then custom, both alphabetical
    base_types = sorted(
        [t for t in items if t.get("isBase") or t.get("is_base")],
        key=lambda t: t.get("mainTypeName") or t.get("main_type_name") or ""
    )
    custom_types = sorted(
        [t for t in items if not (t.get("isBase") or t.get("is_base"))],
        key=lambda t: t.get("mainTypeName") or t.get("main_type_name") or ""
    )
    all_types = base_types + custom_types
    if name_filter.strip():
        all_types = [t for t in all_types if name_filter.strip().casefold() in (t.get("mainTypeName") or t.get("main_type_name") or "").casefold()]
    page = all_types[offset:offset + limit]

    return {
        "count": len(all_types),
        "returned_count": len(page),
        "metadata": {"source": "LOS API", "entity": "collateral_types", "offset": offset, "limit": limit, "has_more": offset + len(page) < len(all_types), "next_offset": offset + len(page) if offset + len(page) < len(all_types) else None},
        "system_types_count": sum(bool(t.get("isBase") or t.get("is_base")) for t in all_types),
        "custom_types_count": sum(not (t.get("isBase") or t.get("is_base")) for t in all_types),
        "types": [
            {
                "mainTypeId": t.get("mainTypeId") or t.get("main_type_id"),
                "mainTypeName": t.get("mainTypeName") or t.get("main_type_name"),
                "typeCode": t.get("typeCode") or t.get("type_code"),
                "isBase": bool(t.get("isBase") or t.get("is_base")),
                "isActive": bool(t.get("isActive", True)),
            }
            for t in page
        ],
    }


# =============================================================================
# TOOL 2 -- get_collateral_subtypes
# Endpoint: GET /collateral/mainType/{id}/subTypes
# Reference: service/admin/los_client.py -> get_subtypes_by_main_type()
#            mcp/crud/tools/crud/lookups.py -> get_collateral_subtypes()
#
# Better than reference:
#   - Returns LTV + discount explicitly (shows the 100-sum relationship)
#   - Shows lien position as human-readable string, not catalog ID
#   - Returns is_base flag for each subtype
#   - Explicit "do not use when" guidance
# =============================================================================
@mcp.tool()
def get_collateral_subtypes(main_type_id: int, auth_token: str = "") -> dict:
    """List all active subtypes under a collateral type, with their policy parameters.

    Returns each subtype's ID, name, LTV (advance rate), policy discount (haircut),
    max lien limit (resolved to human-readable: 1st/2nd/3rd/4th), recovery rate,
    collateral code, available sections, and whether it is a system type.

    Use to: resolve subtype name to subTypeId before creating a collateral,
    check LTV/discount rules, see what subtypes are available under a type.

    mainTypeId is a plain number (from list_collateral_types), e.g. 1000012.
    Do NOT pass a collateral record ID or application number here.

    DB source: coll.tb_sub_type joined with coll.tb_catalog for lien position labels.
    Lien positions: 1000008=1st, 1000009=2nd, 1000010=3rd, 1000011=4th
    """
    if not main_type_id:
        return {"error": "mainTypeId is required -- call list_collateral_types first to get it."}

    data = _get(f"/collateral/mainType/{main_type_id}/subTypes", auth_token, f"type {main_type_id}")
    if isinstance(data, dict) and "error" in data:
        return data

    items = data if isinstance(data, list) else (data.get("data") or data.get("subTypes") or [])

    if not items:
        return {
            "main_type_id": main_type_id,
            "count": 0,
            "subtypes": [],
            "note": "No active subtypes found for this type.",
        }

    # Lien position catalog -- resolve numeric FK to human-readable value
    # DB: coll.tb_catalog WHERE catalog_type='lien_position'
    # Known values (from live DB): 1000008=1st, 1000009=2nd, 1000010=3rd, 1000011=4th
    _LIEN_CATALOG = {
        1000008: "1st", 1000009: "2nd", 1000010: "3rd", 1000011: "4th",
        "1000008": "1st", "1000009": "2nd", "1000010": "3rd", "1000011": "4th",
    }

    return {
        "main_type_id": main_type_id,
        "count": len(items),
        "subtypes": [
            {
                "subTypeId": st.get("subTypeId") or st.get("sub_type_id"),
                "subTypeName": st.get("subTypeName") or st.get("sub_type_name"),
                "ltv": _first(st, "ltv", "loanToValue", "loan_to_value"),
                "policyDiscount": _first(st, "policyCollateralDiscount", "policy_coll_discount"),
                "ltvPlusDiscount": f"{st.get('ltv', 0)} + {st.get('policyCollateralDiscount', 0)} = {round((st.get('ltv') or 0) + (st.get('policyCollateralDiscount') or 0), 1)}",
                # Resolve numeric catalog FK to human-readable lien position
                "maxLienLimit": _LIEN_CATALOG.get(
                    st.get("maxLienLimit") or st.get("max_lien_limit"),
                    st.get("maxLienLimit") or st.get("max_lien_limit")  # fallback: return as-is if not in map
                ),
                "maxLienLimitId": st.get("maxLienLimit") or st.get("max_lien_limit"),
                "recoveryRate": _first(st, "recoveryRate", "recovery_rate"),
                "collateralCode": st.get("collateralCode") or st.get("collateral_code"),
                "isBase": bool(st.get("isBase") or st.get("is_base")),
                "sections": st.get("sections") or st.get("components") or [],
            }
            for st in items
        ],
    }


# =============================================================================
# TOOL 3 -- get_lien_position_catalog
# Endpoint: GET /collateral/catalogs?catalogType=lien_position
# Reference: service/admin/service.py -> get_collateral_catalogs()
#
# Better than reference:
#   - Returns human-readable lien values with both catalogId AND display value
#   - Explicit note that maxLienLimit must use the catalogId (number), not the string
#   - Shows the 4 known values from live DB (1st/2nd/3rd/4th)
#
# DB source: coll.tb_catalog WHERE catalog_type='lien_position'
# Live values: 1000008="1st", 1000009="2nd", 1000010="3rd", 1000011="4th"
# =============================================================================
@mcp.tool()
def get_lien_position_catalog(auth_token: str = "") -> dict:
    """Get the valid lien position values for collateral subtype configuration.

    Returns the 4 lien positions: 1st, 2nd, 3rd, 4th -- each with its catalogId.
    The maxLienLimit field when creating/updating a subtype must use the catalogId (a number).

    Use this tool BEFORE creating a subtype to get the correct catalogId for maxLienLimit.
    Example: to set maxLienLimit to "1st", pass the catalogId 1000008.

    DB source: coll.tb_catalog WHERE catalog_type='lien_position'
    Live values: 1000008=1st, 1000009=2nd, 1000010=3rd, 1000011=4th
    """
    data = _get("/collateral/catalogs?catalogType=lien_position", auth_token, "lien position catalog")
    if isinstance(data, dict) and "error" in data:
        return data

    items = data if isinstance(data, list) else (data.get("lienPosition") or data.get("data") or [])

    return {
        "lien_positions": [
            {
                "catalogId": item.get("catalogId"),
                "value": item.get("catalogValue") or item.get("catalogvalue"),
                "usage": f"Pass catalogId {item.get('catalogId')} as maxLienLimit to set '{item.get('catalogValue')}' lien position.",
            }
            for item in items
            if item.get("catalogId")
        ],
        "note": "maxLienLimit in create/update subtype must be one of these catalogId values (a number, not the string).",
        "quick_reference": {
            "1st": 1000008,
            "2nd": 1000009,
            "3rd": 1000010,
            "4th": 1000011,
        },
    }


@mcp.tool()
def get_collateral_catalogs(catalog_type: str = "all", auth_token: str = "") -> dict:
    """Get catalog values for collateral fields that require specific catalog IDs.

    Returns human-readable values and their catalogIds for use in create/update operations.

    Supported catalog_type values:
    - "valuation_source"     -- 14 values (Appraisal, Blue Book, AVM, etc.) for create_collateral
    - "lien_type"            -- 8 values (Deed of Trust, UCC, Mortgage, Pledge, etc.) for pledges
    - "ownership_type"       -- 8 values (Sole Ownership, Joint Tenancy, etc.) for collateral owners
    - "collateral_secures_type" -- 5 values (This Loan Only, All Obligations, etc.)
    - "property_status"      -- 3 values (Owner-Occupied, Income Producing, For Sale) for CRE
    - "property_class"       -- 5 values (AA/Trophy, A, B, C, D) for CRE
    - "lien_position"        -- 4 values (1st, 2nd, 3rd, 4th) -- same as get_lien_position_catalog
    - "all"                  -- returns all of the above in one call (default)

    Use when: creating a collateral record and need catalog values for optional fields,
    or when the user asks what options are available for a field.

    DB source: coll.tb_catalog -- joined at the service layer when creating records
    """
    # Static catalog data sourced from live DB (coll.tb_catalog)
    # This avoids an API call for catalog data that rarely changes
    _STATIC_CATALOGS = {
        "lien_position": {
            "description": "Lien position for collateral subtype maxLienLimit",
            "usage": "Pass catalogId as maxLienLimit when creating/updating a subtype",
            "values": [
                {"catalogId": 1000008, "value": "1st"},
                {"catalogId": 1000009, "value": "2nd"},
                {"catalogId": 1000010, "value": "3rd"},
                {"catalogId": 1000011, "value": "4th"},
            ],
        },
        "lien_type": {
            "description": "Lien type for collateral pledges",
            "usage": "Pass catalogId as lienType when creating a pledge",
            "values": [
                {"catalogId": 1000150, "value": "Deed of Trust (DOT)"},
                {"catalogId": 1000151, "value": "UCC"},
                {"catalogId": 1000152, "value": "Mortgage"},
                {"catalogId": 1000153, "value": "Pledge"},
                {"catalogId": 1000269, "value": "Title"},
                {"catalogId": 1000951, "value": "Purchase Money"},
                {"catalogId": 1000952, "value": "Security Interest"},
                {"catalogId": 1000953, "value": "PMSI UCC"},
            ],
        },
        "valuation_source": {
            "description": "Method used to determine collateral value",
            "usage": "Pass catalogId as valuationSource when creating/updating a collateral record",
            "values": [
                {"catalogId": 1000000, "value": "Appraisal"},
                {"catalogId": 1000001, "value": "Blue Book / NADA Book"},
                {"catalogId": 1000002, "value": "Discounted Cash Flow Analysis"},
                {"catalogId": 1000004, "value": "Invoices / Contracts"},
                {"catalogId": 1000005, "value": "Internal Evaluation"},
                {"catalogId": 1000007, "value": "Purchase Order"},
                {"catalogId": 1000143, "value": "Third-Party External Evaluation"},
                {"catalogId": 1000145, "value": "Direct Capitalization (Direct CAP)"},
                {"catalogId": 1000146, "value": "Tax Assessed Value (TAV)"},
                {"catalogId": 1000148, "value": "Loan Officer Initial Valuation Estimate"},
                {"catalogId": 1000260, "value": "Account Statements"},
                {"catalogId": 1000261, "value": "Financial Statements"},
                {"catalogId": 1002320, "value": "AVM (Procision)"},
                {"catalogId": 1002419, "value": "AVM (Procision Premier)"},
            ],
        },
        "ownership_type": {
            "description": "Legal ownership structure for collateral owners",
            "usage": "Pass catalogId as ownershipType in the owner array when creating collateral",
            "values": [
                {"catalogId": 1000964, "value": "Joint Tenancy"},
                {"catalogId": 1000965, "value": "Cooperative Ownership"},
                {"catalogId": 1000966, "value": "Tenancy By Entirety (TBE)"},
                {"catalogId": 1000967, "value": "Sole Ownership"},
                {"catalogId": 1000968, "value": "Community Property"},
                {"catalogId": 1001030, "value": "Endowments and Foundations"},
                {"catalogId": 1001031, "value": "Intellectual Property"},
                {"catalogId": 1001032, "value": "Joint Ownership"},
            ],
        },
        "collateral_secures_type": {
            "description": "What obligations the collateral secures",
            "usage": "Pass catalogId as collateralSecuresType when creating collateral",
            "values": [
                {"catalogId": 1003320, "value": "This Loan Only"},
                {"catalogId": 1003321, "value": "All Obligations"},
                {"catalogId": 1003322, "value": "Specific Obligations"},
                {"catalogId": 1003323, "value": "Guaranty"},
                {"catalogId": 1003324, "value": "Related Loans"},
            ],
        },
        "property_status": {
            "description": "Current use/status of CRE collateral",
            "usage": "Pass catalogId as propertyStatus when creating CRE collateral",
            "values": [
                {"catalogId": 1001198, "value": "Owner-Occupied"},
                {"catalogId": 1001199, "value": "Income Producing"},
                {"catalogId": 1001200, "value": "For Sale"},
            ],
        },
        "property_class": {
            "description": "Quality classification of CRE property",
            "usage": "Pass catalogId as propertyClass when creating CRE collateral",
            "values": [
                {"catalogId": 1001231, "value": "AA (Trophy)"},
                {"catalogId": 1001232, "value": "A"},
                {"catalogId": 1001233, "value": "B"},
                {"catalogId": 1001234, "value": "C"},
                {"catalogId": 1001235, "value": "D"},
            ],
        },
    }

    if catalog_type == "all":
        return {"catalogs": _STATIC_CATALOGS, "metadata": {"source": "reference_catalog_snapshot", "live": False, "warning": "Static catalog IDs have not been verified for this tenant in this call."}}
    elif catalog_type in _STATIC_CATALOGS:
        return {catalog_type: _STATIC_CATALOGS[catalog_type], "metadata": {"source": "reference_catalog_snapshot", "live": False}}
    else:
        supported = list(_STATIC_CATALOGS.keys()) + ["all"]
        return {
            "error": f"Unknown catalog_type '{catalog_type}'.",
            "supported": supported,
        }


# =============================================================================
# TOOL 5 -- get_collateral_snapshot  (Teammate: View Collateral)
# Endpoint: GET /collateral/{collateralId}/snapshot
# Reference: collateral_agent_src/src/service/crud/los_client.py -> get_snapshot()
#
# Returns full snapshot: overview, owners, valuation, pledges, component details.
# DB source: coll.tb_collateral JOIN tb_collateral_owner, pledge data from tb_pledge
# =============================================================================
@mcp.tool()
def get_collateral_snapshot(collateral_id: str, auth_token: str = "") -> dict:
    """Get the full snapshot of one collateral record by its collateral ID.

    Returns: name, type/subtype, value, valuation date/source, status, address,
    owners (with ownership %), and existing pledges (LTV, equity, amount pledged).

    Use when: the user asks to VIEW a specific collateral record by ID.
    Collateral ID format: alphanumeric ending in COL (e.g. XYZ0027727COL, XYZ0045836COL).

    Do NOT use:
    - To search by name -- use list_collaterals instead
    - After get_loan_pledges -- it already contains full per-record detail
    - For entity/borrower collateral listing -- use a separate entity tool

    DB: coll.tb_collateral.unique_id = collateral_id (XYZ...COL format)
    """
    data = _get(f"/collateral/{collateral_id}/snapshot", auth_token, collateral_id)
    if isinstance(data, dict) and "error" in data:
        return data

    info = data.get("collateralInformation") or data
    overview = info.get("overview") or info
    owners_raw = overview.get("collateralOwner") or []
    pledges_raw = info.get("pledges") or []

    return {
        "collateral_id": overview.get("collateralId") or collateral_id,
        "name": overview.get("collateralName"),
        "type": overview.get("mainTypeName"),
        "sub_type": overview.get("subTypeName"),
        "value": overview.get("collateralValue"),
        "status": overview.get("collateralStatus"),
        "valuation_date": overview.get("valuationDate"),
        "valuation_source": overview.get("valuationSource"),
        "address": overview.get("address"),
        "created_at": overview.get("createdAt"),
        "modified_at": overview.get("modifiedAt"),
        "owners": [
            {
                "name": o.get("ownerName"),
                "entity_id": o.get("entityId"),
                "percent": o.get("ownerPercent"),
                "is_primary": o.get("isPrimaryOwner"),
            }
            for o in (owners_raw if isinstance(owners_raw, list) else [owners_raw])
        ],
        "pledges": [
            {
                "loan": p.get("loanName"),
                "amount_pledged": p.get("amountPledged"),
                "proposed_ltv": p.get("proposedLtv"),
                "available_equity": p.get("availableEquity"),
                "is_active": p.get("isActive"),
            }
            for p in pledges_raw
        ],
        "pledge_count": len(pledges_raw),
    }
