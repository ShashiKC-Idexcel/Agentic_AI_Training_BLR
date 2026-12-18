"""Your capstone's write (CRUD) tools - one example create tool behind a confirmation gate.

Rules for every write tool:
- It NEVER writes on the first call. The first call returns a preview plus a confirmation token;
  the agent shows the preview, ends its turn, and only after the user says yes calls again with
  the same arguments and the token.
- The token is bound to the exact arguments, so changing anything needs a fresh confirmation.
- Same token/error/timeout rules as read_tools.py.

This is the same idea as the real gate (collateral_agent_src/src/service/crud/cl_crud_tools.py
`_confirmation_gate`): the token is bound to the arguments, the conversation (session_id) and the turn that
issued it (request_id), so it is rejected if used before the user has actually replied. The real gate also
binds the user ID; this starter has no user ID in the payload, so the session stands in for it.

Production splits read and CRUD into two MCP servers (e.g. loan_agent_src/mcp/read and mcp/crud) so a
read-only client can attach without write tools. relationship_agent_src keeps both on one server in
tools/read and tools/crud - the layout this starter uses.
"""

import hashlib
import hmac
import json
import logging
import os
from typing import Literal, Optional
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field

from mcp_instance import mcp
from tools.read_tools import TIMEOUT_SECONDS, _bare, _base_url, _friendly_error
from tools.relationship_payload import build_commercial_create_body, build_individual_create_body, build_put_body

logger = logging.getLogger(__name__)

# Lets tokens from one deployment fail on another. Not a secret store - see the real gate.
_GATE_SALT = os.environ.get("SERVICE_NAME", "bootcamp-capstone")


def _digest(text: str) -> str:
    return hashlib.sha256(f"{_GATE_SALT}|{text}".encode()).hexdigest()


def _turn_hash(request_id: str) -> str:
    """Short stable id of the user message (turn) a tool call belongs to; "" when there is no turn."""
    return _digest(f"turn:{request_id}")[:12] if request_id else ""


def confirmation_token(kind: str, args: dict, session_id: str = "", turn_hash: str = "") -> str:
    """A token bound to the action kind, its exact arguments, the conversation and the turn that issued it.

    Format: "<turn_hash>.<digest>". The turn hash is readable so the gate can check the token is used on a
    LATER turn than the one that issued it; the digest makes it impossible to change either part.
    """
    canonical = json.dumps({"kind": kind, "args": args, "session": session_id, "turn": turn_hash},
                           sort_keys=True, default=str)
    return f"{turn_hash}.{_digest(canonical)[:16]}"


def _token_valid(token: str, kind: str, args: dict, session_id: str, request_id: str) -> bool:
    issued_turn, _, _ = (token or "").partition(".")
    if request_id and issued_turn == _turn_hash(request_id):
        return False  # same turn that issued it: the user has not replied yet
    if request_id and not issued_turn:
        return False  # a token without a turn is never accepted on the agent path
    return hmac.compare_digest(token, confirmation_token(kind, args, session_id, issued_turn))


def confirmation_gate(kind: str, args: dict, token: str, preview: dict, action_text: str,
                      session_id: str = "", request_id: str = "") -> dict | None:
    """Return a preview to show the user, or None when the write may proceed.

    On the deployed agent, AuthTokenHook injects session_id and request_id (one request_id per user message,
    set in agent/main.py). A token is then valid only in the same conversation, for the same arguments, and on
    a later turn than the one that issued it - so the model cannot preview and confirm in one turn on the
    user's behalf. This is the same idea as collateral_agent_src's _confirmation_gate.

    Without a request_id (MCP Inspector, local tests) there is no turn to check, so the token is bound to
    the arguments (and session, if given) only.
    """
    if token and _token_valid(token, kind, args, session_id, request_id):
        return None
    return {
        "requiresConfirmation": True,
        "preview": preview,
        "confirmationToken": confirmation_token(kind, args, session_id, _turn_hash(request_id)),
        "instructions": (
            f"Nothing has been saved yet. Show the user these details, ask them to confirm they want to "
            f"{action_text}, and END YOUR TURN. Only after they confirm, call this tool again with the same "
            "arguments plus this confirmationToken - it is rejected if used before the user has replied. If they "
            "change anything, call again with the change to get a new preview. Never tell the user this is done "
            "before the tool says so."
            + (" The confirmationToken you sent is not valid for these details or was used before the user "
               "replied." if token else "")
        ),
    }


# Paths are relative to _base_url(), which already ends in the /relationship service prefix.
RELATIONSHIPS_PATH = "/relationships"
LOOKUP_PATH = "/entity/api/entity/v2/lookup/configType"


# -----------------------------------------------------------------------------------------------------
# Tool inputs (the "schema" the model fills in). Field descriptions are sent to the model, so they say
# what is required and where valid values come from. Production does the same with RelationshipParams.
# -----------------------------------------------------------------------------------------------------
class CreateRelationshipParams(BaseModel):
    """What the user gives to create a relationship. Commercial needs business_name; individual needs
    first_name and last_name. Nothing else is required - never ask for status, core unique ID or profile."""

    relationship_type: Literal["commercial", "individual"] = Field(
        default="commercial",
        description="'commercial' (default, a business) or 'individual' (a person). Use 'individual' only when "
                    "the user says the relationship is an individual/person.")
    business_name: Optional[str] = Field(
        default=None, description="Commercial only - REQUIRED for commercial: the business name.")
    first_name: Optional[str] = Field(
        default=None, description="Individual only - REQUIRED for individual: the person's first name.")
    last_name: Optional[str] = Field(
        default=None, description="Individual only - REQUIRED for individual: the person's last name.")
    profile: str = Field(
        default="Customer",
        description="Profile name. Defaults to 'Customer' - do not ask for it. Set it only when the user names "
                    "a profile (e.g. 'Borrower', 'Guarantor').")


class UpdateRelationshipParams(BaseModel):
    """The fields to change on an existing commercial relationship. Leave out what stays the same."""

    relationship_id: str = Field(description="Relationship (entity) ID, e.g. 'XYZ0119607C'. Required.")
    business_name: Optional[str] = Field(default=None, description="New business name.")
    profile: Optional[str] = Field(default=None, description="New profile by name, e.g. 'Customer'.")
    status: Optional[bool] = Field(default=None, description="true = Active, false = Inactive.")
    core_unique_id: Optional[str] = Field(default=None, description="New core system unique ID.")


# -----------------------------------------------------------------------------------------------------
# HTTP helper - every call to LOS goes through here (production: clients/api_client.api_call).
# It never raises: on any failure it returns {"error": "..."} so a tool can just `return` it.
# -----------------------------------------------------------------------------------------------------
def _send(method: str, path: str, auth_token: str, body: dict | None = None, record_id: str = ""):
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}

    try:
        response = httpx.request(method, f"{_base_url()}{path}", json=body,
                                 headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        if method == "GET":
            return {"error": "LOS did not answer in time - try again shortly."}
        # A POST/PUT that timed out may still have been saved - never retry it blindly.
        return {"error": "LOS did not answer in time. The change may or may not have been saved - check before retrying."}

    # Log the method, path and status only - never the token or the body.
    logger.info("%s %s -> %s", method, path.split("?")[0], response.status_code)

    # 400/409/422 = LOS refused the data (e.g. duplicate name). Pass its reason on so the model can tell the user.
    if response.status_code in (400, 409, 422):
        try:
            data = response.json()
            reason = data.get("message") or data.get("error") if isinstance(data, dict) else data
        except ValueError:
            reason = response.text
        return {"error": f"LOS rejected the request: {str(reason or response.status_code)[:200]}"}

    if response.status_code not in (200, 201):
        return _friendly_error(response.status_code, record_id)

    try:
        return response.json()
    except ValueError:
        return {}  # some PUTs answer 200 with an empty body


def _is_error(result) -> bool:
    return isinstance(result, dict) and "error" in result


# -----------------------------------------------------------------------------------------------------
# Profile lookup: the API stores a profile as a configId (1300003), the user says a name ("Customer").
# Response (doc.tx): [{"config_id": 1300003, "config_value": "Customer", "config_code": "PROFILE_CUSTOMER", ...}]
# Production reads the same lookup as {"data": [{"configId", "configValue"}]} - both shapes are accepted.
# -----------------------------------------------------------------------------------------------------
def fetch_relationship_profiles(auth_token: str):
    """[{configId, name}, ...] or {"error": ...}. Also used by read_tools.list_relationship_profiles."""
    data = _send("GET", f"{LOOKUP_PATH}/relationship_profile", auth_token, record_id="relationship_profile")
    if _is_error(data):
        return data
    rows = data.get("data", []) if isinstance(data, dict) else data
    return [
        {"configId": row.get("config_id", row.get("configId")),
         "name": row.get("config_value", row.get("configValue"))}
        for row in rows or [] if isinstance(row, dict)
    ]


def _profile_config_id(profile_name: str, auth_token: str):
    """'Customer' -> (1300003, None). Unknown name -> (None, error listing the valid names)."""
    profiles = fetch_relationship_profiles(auth_token)
    if _is_error(profiles):
        return None, profiles
    for profile in profiles:
        if str(profile["name"] or "").strip().lower() == profile_name.strip().lower():
            return profile["configId"], None
    return None, {"error": f"Unknown profile '{profile_name}'. Ask the user to pick one of the valid profiles.",
                  "validProfiles": [p["name"] for p in profiles]}


# -----------------------------------------------------------------------------------------------------
# Duplicate-name check (production: check_relationship_name_available, which the model must call first).
# Here the create tool runs it itself, so it can't be skipped.
# -----------------------------------------------------------------------------------------------------
def _existing_relationships(name: str, auth_token: str):
    """Relationships that already use this name: [] when the name is free, or {"error": ...}."""
    result = _send("GET", f"{RELATIONSHIPS_PATH}/nameSearch?relationshipName={quote(name)}", auth_token,
                   record_id=name)
    if _is_error(result):
        return result
    return result.get("data", []) if isinstance(result, dict) else (result or [])


# =====================================================================================================
# CREATE
# =====================================================================================================
@mcp.tool()
def create_relationship(params: CreateRelationshipParams, confirmationToken: str = "", auth_token: str = "",
                        session_id: str = "", request_id: str = "") -> dict:
    """Create a new Relationship. Commercial (a business) is the default and needs only business_name.
    Use relationship_type='individual' only when the user says it is a person; it needs first_name and last_name.
    Profile defaults to Customer, status is always Active and core unique ID is left empty - never ask the
    user about these. Shows a preview first; writes only after the user confirms.

    Use only when the user explicitly asks to create a Relationship. Do not use to update an existing one
    (use update_relationship).
    """
    # Step 1 - Check the required fields. They depend on the kind of relationship
    #          (production: _build_create_request).
    #            commercial -> business_name
    #            individual -> first_name + last_name   (its display name is "First Last")
    rel_type = params.relationship_type
    if rel_type == "individual":
        first_name = (params.first_name or "").strip()
        last_name = (params.last_name or "").strip()
        if not first_name or not last_name:
            return {"error": "first_name and last_name are required for an individual relationship - "
                             "ask the user for the missing one."}
        display_name = f"{first_name} {last_name}"
    else:
        display_name = (params.business_name or "").strip()
        if not display_name:
            return {"error": "business_name is required for a commercial relationship - ask the user for it."}

    # Step 2 - Stop if a relationship with this name already exists.
    existing = _existing_relationships(display_name, auth_token)
    if _is_error(existing):
        return existing
    if existing:
        return {"error": f"A relationship named '{display_name}' already exists. Ask the user whether they meant "
                         "that one or want a different name. Nothing was created.",
                "matches": existing[:5]}

    # Step 3 - Profile name -> configId ('Customer' -> 1300003 unless the user named another profile).
    #          Done before the preview so a wrong name fails early, with the list of valid names.
    profile_id, error = _profile_config_id(params.profile, auth_token)
    if error:
        return error

    # Step 4 - Confirmation gate. First call: return this preview, write nothing.
    #          Second call (user said yes, same arguments + token): continue to the POST.
    #          Status and core unique ID are not in the preview: they are always Active / empty on create.
    preview = {"relationshipType": rel_type.capitalize(), "name": display_name, "profile": params.profile.strip()}
    gate = confirmation_gate("create_relationship", preview, confirmationToken, preview=preview,
                             action_text=f"create the {rel_type} Relationship '{display_name}'",
                             session_id=session_id, request_id=request_id)
    if gate:
        return gate

    # Step 5 - Build the POST body: the full form the page sends, with every other field empty.
    #          Commercial and individual have different forms (businessName vs firstName/lastName).
    if rel_type == "individual":
        body = build_individual_create_body(first_name, last_name, profile_id)
    else:
        body = build_commercial_create_body(display_name, profile_id)

    # Step 6 - Create it. The kind goes in the query string (?relationshipType=commercial|individual), not the body.
    result = _send("POST", f"{RELATIONSHIPS_PATH}?relationshipType={rel_type}", auth_token,
                   body=body, record_id=display_name)
    if _is_error(result):
        return result

    # Step 7 - Return the new entityId. Field name differs between versions, so check each
    #          (production: _extract_entity_id).
    entity_id = ""
    if isinstance(result, dict):
        entity_id = str(result.get("entityId") or result.get("id") or result.get("relationshipId") or "")
    return {"success": True, "entityId": entity_id,
            "message": f"{rel_type.capitalize()} relationship '{display_name}' created (profile "
                       f"{params.profile.strip()}, status Active)."}


# =====================================================================================================
# UPDATE
# =====================================================================================================
@mcp.tool()
def update_relationship(params: UpdateRelationshipParams, confirmationToken: str = "", auth_token: str = "",
                        session_id: str = "", request_id: str = "") -> dict:
    """Update an existing COMMERCIAL Relationship: business name, profile, status (Active/Inactive) and/or
    core unique ID. Pass only the fields to change. Shows a preview first; writes only after the user confirms.

    Use only when the user explicitly asks to update a Relationship and gives its relationship ID
    (e.g. 'XYZ0119607C'). Do not use to create a new one (use create_relationship).
    """
    # Step 1 - Check the relationship ID.
    relationship_id = (params.relationship_id or "").strip()
    if not relationship_id:
        return {"error": "relationship_id is required - ask the user which relationship to update."}

    # Step 2 - Collect only the fields the user wants to change.
    #          `changes` uses the API's field names (goes into the PUT);
    #          `shown` is the same thing in words (goes into the preview).
    changes, shown = {}, {}
    if params.business_name is not None:
        if not params.business_name.strip():
            return {"error": "business_name cannot be blank."}
        changes["businessName"] = shown["businessName"] = params.business_name.strip()
    if params.core_unique_id is not None:
        changes["coreUniqueId"] = shown["coreUniqueId"] = params.core_unique_id.strip()
    if params.status is not None:
        changes["status"] = params.status
        shown["status"] = "Active" if params.status else "Inactive"
    new_profile_id = None
    if params.profile is not None:
        new_profile_id, error = _profile_config_id(params.profile, auth_token)
        if error:
            return error
        shown["profile"] = params.profile.strip()
    if not shown:
        return {"error": "Nothing to update - ask the user which field to change "
                         "(business name, profile, status or core unique ID)."}

    # Step 3 - Read the current record. PUT replaces the whole record, so we need everything that is
    #          already there to send it back unchanged.
    current = _send("GET", f"{RELATIONSHIPS_PATH}/{relationship_id}", auth_token, record_id=relationship_id)
    if _is_error(current):
        return current
    if not isinstance(current, dict) or not current:
        return {"error": f"Not found: {relationship_id}"}

    # Step 4 - Safety checks: stop before the PUT when it would lose data we cannot send back.
    if current.get("firstName"):
        # Individual relationships have a different PUT body (firstName/lastName/SSN...).
        return {"error": "This is an individual relationship. This tool updates commercial relationships only."}
    if current.get("ein"):
        # The PUT keeps an EIN only when it is sent ENCRYPTED with the tenant's public key (production does
        # that in apply_secure_value). We can't, and sending it empty erases it - so refuse.
        return {"error": "This relationship has an EIN stored. Updating it here would erase the EIN, "
                         "so nothing was changed. Update it in the Relationship page instead."}
    current_profiles = current.get("entityProfiles") or []
    if new_profile_id is not None and len(current_profiles) > 1:
        # We replace the profile list with one entry; with several, one would be dropped.
        return {"error": "This relationship has more than one profile. Changing it here could drop one, "
                         "so nothing was changed. Update it in the Relationship page instead."}

    # Step 5 - Confirmation gate (same as create): preview first, PUT only after the user says yes.
    preview = {"relationshipId": relationship_id, "currentBusinessName": current.get("businessName"),
               "changes": shown}
    gate = confirmation_gate("update_relationship", {"relationshipId": relationship_id, **shown},
                             confirmationToken, preview=preview,
                             action_text=f"update the Relationship '{relationship_id}'",
                             session_id=session_id, request_id=request_id)
    if gate:
        return gate

    # Step 6 - Profile change: keep the existing entityProfileId so the API updates that profile row
    #          instead of adding a second one.
    if new_profile_id is not None:
        existing = current_profiles[0] if current_profiles else {}
        changes["entityProfiles"] = [{"entityProfileId": existing.get("entityProfileId"),
                                      "profileId": {"configId": new_profile_id}}]

    # Step 7 - Merge our changes onto the current record and PUT the whole thing back.
    #          build_put_body also reshapes fields the GET returns differently from what the PUT accepts
    #          (state/country ids, businessType, naics...) - echoing them back as-is would blank them.
    body = build_put_body(relationship_id, current, changes)
    result = _send("PUT", f"{RELATIONSHIPS_PATH}/{relationship_id}", auth_token, body=body,
                   record_id=relationship_id)
    if _is_error(result):
        return result

    # Step 8 - Read the record back. The PUT answers 200 even when it stored nothing, so check that
    #          (a) our changes are there and (b) no other field we sent back came out empty.
    saved = _send("GET", f"{RELATIONSHIPS_PATH}/{relationship_id}", auth_token, record_id=relationship_id)
    if _is_error(saved) or not isinstance(saved, dict):
        return {"success": True, "relationshipId": relationship_id,
                "message": "The update was sent, but the record could not be read back to confirm it - "
                           "check it in the Relationship page."}

    not_saved = [field for field in ("businessName", "coreUniqueId", "status")
                 if field in changes and saved.get(field) != changes[field]]
    if new_profile_id is not None:
        saved_profile_ids = [(p.get("profileId") or {}).get("configId")
                             for p in saved.get("entityProfiles") or [] if isinstance(p, dict)]
        if new_profile_id not in saved_profile_ids:
            not_saved.append("profile")

    fields_to_keep = ("businessName", "coreUniqueId", "dba", "address", "city", "state", "zipCode", "country",
                      "naics", "businessType", "entityStatus", "businessEmail", "businessContactNumber",
                      "website", "notes", "relationshipManagerEmail")
    erased = [field for field in fields_to_keep
              if field not in changes
              and current.get(field) not in (None, "", [])
              and saved.get(field) in (None, "", [])]

    if not_saved or erased:
        return {"error": "The update did not fully save - tell the user exactly what is listed here.",
                "relationshipId": relationship_id, "notSaved": not_saved, "erased": erased}

    # Step 9 - Done.
    return {"success": True, "relationshipId": relationship_id,
            "message": f"Relationship '{relationship_id}' updated.", "updated": shown}

 