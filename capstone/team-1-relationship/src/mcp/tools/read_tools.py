"""Your capstone's read tools. One diagnostic tool plus a template - add your domain's read tools.

Every tool:
- declares `auth_token: str = ""` (AuthTokenHook fills it; FastMCP drops arguments a tool doesn't declare)
- reads LOS_API_BASE_URL from the environment
- has a timeout and returns clear errors the model can act on (practice ex07 friendly_error)
- never logs the token
"""

import logging
import os

import re
from urllib.parse import quote, unquote

import httpx

from mcp_instance import mcp

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 10


# LOS_API_BASE_URL is the shared host. Each domain adds its own service prefix.
SERVICE_PREFIX = "/relationship"


def _base_url() -> str:
    return os.environ.get("LOS_API_BASE_URL", "").rstrip("/") + SERVICE_PREFIX


def _bare(token: str) -> str:
    token = (token or "").strip()
    return token[len("Bearer "):].strip() if token.startswith("Bearer ") else token


def _friendly_error(status: int, record_id: str) -> dict:
    messages = {
        401: "Token expired or invalid - ask the user to sign in again.",
        403: "No permission to read this record.",
        404: f"Not found: {record_id}",
    }
    if status in messages:
        return {"error": messages[status]}
    if status == 429 or status >= 500:
        return {"error": "LOS is busy or unavailable - try again shortly."}
    return {"error": f"Unexpected LOS error (HTTP {status})."}


def _get(path: str, record_id: str, auth_token: str) -> dict:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    url = f"{_base_url()}{path}"
    try:
        response = httpx.get(url, headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time - try again shortly."}
    logger.info("GET %s -> %s", path, response.status_code)
    if response.status_code != 200:
        return _friendly_error(response.status_code, record_id)
    return response.json()


@mcp.tool()
def token_check(auth_token: str = "") -> dict:
    """Diagnostic: report whether a user token reached this server (never returns the token).

    Use only when another tool says no token arrived.
    """
    token = _bare(auth_token)
    return {"token_received": bool(token), "token_length": len(token)}

MAX_NOTE_CHARS = 500

@mcp.tool()
def get_relationship_notes(relationship_id: str, auth_token: str = "") -> dict:
    """List the notes saved on one relationship, using its relationship ID.

    Use when the user asks to see, find or review notes for a relationship and has given the
    relationship ID. Each note has a relationshipNoteId, which other note tools need.
    Do not use to search for a relationship by name, and do not pass a note ID or contact ID here.
    """
    if not relationship_id:
        return {"error": "relationship_id is required."}
    data = _get(f"/relationships/{relationship_id}/requests/notes", relationship_id, auth_token)
    if isinstance(data, dict) and "error" in data:
        return data
    notes = data if isinstance(data, list) else data.get("data", [])
    return {
        "relationshipId": relationship_id,
        "count": len(notes),
        "notes": [
            {
                "relationshipNoteId": n.get("relationshipNoteId"),
                "title": n.get("title"),
                "notes": (n.get("notes") or "")[:MAX_NOTE_CHARS],
                "notesTruncated": len(n.get("notes") or "") > MAX_NOTE_CHARS,
                "notesType": n.get("notesType"),
                "notesTypeValue": n.get("notesTypeValue"),
                "createdAt": n.get("createdAt"),
                "createdBy": n.get("createdBy"),
            }
            for n in notes
        ],
    }


@mcp.tool()
def list_relationship_profiles(auth_token: str = "") -> dict:
    """List the relationship profiles (e.g. Customer, Borrower, Guarantor) a relationship can have.

    Use when the user has not said which profile to use for create_relationship / update_relationship,
    or names one the other tools did not accept.
    """
    from tools.crud_tools import fetch_relationship_profiles  # the lookup lives with the write tools that use it

    profiles = fetch_relationship_profiles(auth_token)
    if isinstance(profiles, dict):
        return profiles
    return {"profiles": [p["name"] for p in profiles]}

@mcp.tool()
def search_relationships(name: str = "", relationship_type: str = "", limit: int = 25, auth_token: str = "") -> dict:
    """Find relationships, newest first. Returns ID, name, type, status, profile and relationship manager.

    Use when the user wants to see or find relationships, or gives a name but not a relationship ID.
    Then use get_relationship with the ID for full details.
    - name: part of the name to look for, e.g. 'capstone' (optional)
    - relationship_type: 'commercial' or 'individual' (optional)
    - limit: how many to return, 1-100 (default 25)
    """
    # The LOS grid API: filters go in filterModel, one entry per column, all "contains" text filters.
    filters = {}
    if name:
        filters["fullName"] = {"filterType": "text", "type": "contains", "filter": name}
    if relationship_type:
        filters["entityType"] = {"filterType": "text", "type": "contains", "filter": relationship_type[:3].lower()}

    limit = max(1, min(int(limit or 25), 100))
    body = {
        "startRow": 0, "endRow": limit, "skip": 0, "take": limit,
        "rowGroupCols": [], "valueCols": [], "pivotCols": [], "pivotMode": False, "groupKeys": [],
        "filterModel": filters,
        "sortModel": [{"sort": "desc", "colId": "createdAt"}],
        "additionalPayload": {},
    }

    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    path = "/entity/api/entity/v4/nonliaisonsentities"
    try:
        response = httpx.post(f"{_base_url()}{path}", json=body, headers={"Authorization": token},
                              timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time - try again shortly."}
    logger.info("POST %s -> %s", path, response.status_code)
    if response.status_code != 200:
        return _friendly_error(response.status_code, name or "relationships")

    data = response.json()
    rows = data.get("data", []) if isinstance(data, dict) else data
    relationships = [
        {
            "relationshipId": row.get("entityId"),
            "name": row.get("fullName") or row.get("businessname"),
            "type": (row.get("entityType") or "").title(),
            "status": row.get("statusName"),
            "profiles": row.get("allProfiles"),
            "relationshipManager": row.get("relationshipManager"),
            "createdAt": row.get("createdAt"),
        }
        for row in rows
    ]
    return {"count": len(relationships), "relationships": relationships}


@mcp.tool()
def get_relationship(relationship_id: str, auth_token: str = "") -> dict:
    """Get one relationship by its ID, e.g. 'XYZ0119613C': name, type, status, profiles, contact and address.

    Use when the user gives a relationship ID, or after search_relationships to show its details.
    """
    if not relationship_id:
        return {"error": "relationship_id is required."}
    data = _get(f"/relationships/{quote(relationship_id)}", relationship_id, auth_token)
    if "error" in data:
        return data

    # The record is large (custom field definitions, foreign addresses, KYB...); keep what a user asks about.
    is_commercial = (data.get("entityTypeConfig") or {}).get("configCode") == "COMMERCIAL"
    name = data.get("businessName") if is_commercial else " ".join(
        p for p in (data.get("firstName"), data.get("lastName")) if p)
    return {
        "relationshipId": data.get("entityId"),
        "name": name,
        "type": (data.get("entityTypeConfig") or {}).get("configValue"),
        "status": (data.get("entityStatus") or {}).get("configValue"),
        "active": data.get("status"),
        "profiles": [((p.get("profileId") or {}).get("configValue")) for p in data.get("entityProfiles") or []
                     if not p.get("isDeleted")],
        "email": data.get("businessEmail") if is_commercial else data.get("emailAddress"),
        "phone": data.get("businessContactNumber"),
        "address": data.get("address"),
        "city": data.get("city"),
        "zipCode": data.get("zipCode"),
        "industry": data.get("industry"),
        "website": data.get("website"),
        "totalExposure": data.get("totalExposure"),
        "createdAt": data.get("createdAt"),
    }
 
