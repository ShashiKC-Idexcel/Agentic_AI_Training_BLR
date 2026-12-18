"""Commitment read tools (team-5 capstone): one commitment, its loans, its borrowers, its debt structure.

Every tool:
- declares `auth_token: str = ""` (AuthTokenHook fills it; FastMCP drops arguments a tool doesn't declare)
- reads LOS_API_BASE_URL from the environment
- has a timeout and returns clear errors the model can act on (practice ex07 friendly_error)
- never logs the token

Endpoints are the ones loan_agent_src/src/service/record/commitment_read_tools.py uses.
"""

import logging
import os
from urllib.parse import quote

import httpx

from mcp_instance import mcp

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 10


def _base_url() -> str:
    return os.environ.get("LOS_API_BASE_URL", "").rstrip("/")


def _bare(token: str) -> str:
    token = (token or "").strip()
    return token[len("Bearer "):].strip() if token.startswith("Bearer ") else token


def _seg(value: str) -> str:
    """One URL path segment: a user-supplied ID can never add '/' or '?' to the path."""
    return quote(str(value).strip(), safe="")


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


def _unwrap(raw):
    """LOS often wraps the payload as {"data": ...}; return the inner value."""
    if isinstance(raw, dict) and isinstance(raw.get("data"), (dict, list)):
        return raw["data"]
    return raw


def _get(path: str, record_id: str, auth_token: str) -> dict:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    url = f"{_base_url()}{path}"
    try:
        response = httpx.get(url, headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time - try again shortly."}
    except httpx.HTTPError:
        return {"error": "Could not reach LOS - try again shortly."}
    logger.info("GET %s -> %s", path, response.status_code)
    if response.status_code != 200:
        return _friendly_error(response.status_code, record_id)
    try:
        return response.json()
    except ValueError:
        return {"error": "LOS returned an unreadable response."}


def _required(value: str, what: str) -> dict | None:
    if not (value or "").strip():
        return {"error": f"{what} is required - ask the user for it."}
    return None


@mcp.tool()
def token_check(auth_token: str = "") -> dict:
    """Diagnostic: report whether a user token reached this server (never returns the token).

    Use only when another tool says no token arrived.
    """
    token = _bare(auth_token)
    return {"token_received": bool(token), "token_length": len(token)}


@mcp.tool()
def get_commitment(commitment_number: str, auth_token: str = "") -> dict:
    """Return one commitment (credit facility): name, proposed amount, currency, application, expiry and
    maturity dates, current stage, relationship manager, portfolio manager and borrower information.

    commitment_number is the commitment application number the user gave (e.g. XYZ0001234 or one
    ending in COMM). Pass it exactly as given. Use when the user asks about a commitment's details,
    stage, amount or dates. Do not use for a loan application number, an entity / relationship ID or
    a bare internal numeric ID.
    """
    if missing := _required(commitment_number, "Commitment number"):
        return missing
    data = _unwrap(_get(f"/loan/commitment/{_seg(commitment_number)}", commitment_number, auth_token))
    if not data:  # LOS answers 200 with an empty body for an unknown commitment
        return _friendly_error(404, commitment_number)
    return data


@mcp.tool()
def get_commitment_loans(commitment_number: str, auth_token: str = "") -> dict:
    """List the loan requests under one commitment: application numbers, loan names, proposed amounts,
    stages and borrowers.

    commitment_number is the commitment application number (e.g. XYZ0001234COMM). Use when the user asks
    which loans are under a commitment or how many there are. Do not use for the commitment's own details
    (get_commitment) or for one loan by its application number.
    """
    if missing := _required(commitment_number, "Commitment number"):
        return missing
    data = _unwrap(_get(f"/loan/commitment/{_seg(commitment_number)}/loans", commitment_number, auth_token))
    if isinstance(data, dict) and "error" in data:
        return data
    # LOS returns the commitment record with the loans in its "loans" list (a bare list is accepted too).
    loans = data.get("loans") if isinstance(data, dict) else data
    loans = loans if isinstance(loans, list) else []
    return {"commitmentNumber": commitment_number, "count": len(loans), "loans": loans}


@mcp.tool()
def get_commitment_borrowers(commitment_number: str, auth_token: str = "") -> dict:
    """List the borrowers, guarantors and other related entities on one commitment, with entity names,
    entity types, primary-borrower flags and guarantee details.

    commitment_number is the commitment application number (e.g. XYZ0001234COMM). Use when the user asks
    who the borrowers, guarantors or obligors of a commitment are. Do not pass an entity ID here.
    """
    if missing := _required(commitment_number, "Commitment number"):
        return missing
    data = _unwrap(_get(f"/loan/commitment/{_seg(commitment_number)}/borrowers", commitment_number, auth_token))
    if isinstance(data, dict) and "error" in data:
        return data
    # LOS returns {"borrowers": [...], "guarantors": [...], "bsMetaData": [...]}; bsMetaData is UI layout data,
    # not something the model needs, so it is dropped. A bare list is accepted as borrowers only.
    if isinstance(data, dict):
        borrowers = data.get("borrowers") if isinstance(data.get("borrowers"), list) else []
        guarantors = data.get("guarantors") if isinstance(data.get("guarantors"), list) else []
    else:
        borrowers, guarantors = (data if isinstance(data, list) else []), []
    return {"commitmentNumber": commitment_number, "count": len(borrowers) + len(guarantors),
            "borrowers": borrowers, "guarantors": guarantors}


def debt_structure(commitment_number: str, auth_token: str) -> dict:
    """Shared by the read tool and the debt-class write tools: debtStructureId + debt classes."""
    record = _unwrap(_get(f"/loanproducts/debtstructure/record/{_seg(commitment_number)}",
                          commitment_number, auth_token))
    if isinstance(record, dict) and "error" in record:
        return record
    debt_structure_id = record.get("debtStructureId") if isinstance(record, dict) else None
    if not debt_structure_id:
        return {
            "commitmentNumber": commitment_number,
            "debtStructureId": None,
            "debtClasses": [],
            "message": "This commitment has no debt structure. Debt classes can only be added to a "
                       "commitment created with structured debt switched on.",
        }
    classes = _unwrap(_get(f"/loanproducts/debtstructure/{_seg(debt_structure_id)}/debtclass",
                           commitment_number, auth_token))
    if isinstance(classes, dict) and "error" in classes:
        return classes
    return {
        "commitmentNumber": commitment_number,
        "debtStructureId": debt_structure_id,
        "debtClasses": classes if isinstance(classes, list) else [],
    }


@mcp.tool()
def get_commitment_debt_structure(commitment_number: str, auth_token: str = "") -> dict:
    """Return a commitment's debt structure and its debt classes (tranches): class id, name, rank,
    default lien type, payment and recovery sharing basis, subordination rule, notes and linked loans.

    commitment_number is the commitment application number (e.g. XYZ0001234COMM). Use when the user asks
    about debt classes, tranches, First Out / Last Out, lien or class rank, and before creating a debt
    class. If the commitment has no debt structure the result says so with an empty list.
    """
    if missing := _required(commitment_number, "Commitment number"):
        return missing
    return debt_structure(commitment_number, auth_token)
