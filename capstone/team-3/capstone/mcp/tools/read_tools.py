"""Team 3 capstone - Loan domain read tools.

token_check (diagnostic), list_inprocess_loans / list_withdrawn_loans / list_declined_loans,
get_loan, get_loan_general_info, search_loans, get_loan_exceptions, get_loan_files,
get_loan_types, get_loan_products, search_borrowers,
search_relationship_managers, get_withdrawal_options.

Every tool:
- declares `auth_token: str = ""` (AuthTokenHook fills it; FastMCP drops arguments a tool doesn't declare)
- reads LOS_API_BASE_URL from the environment
- has a timeout and returns clear errors the model can act on (practice ex07 friendly_error)
- never logs the token
"""

import logging
import os
from typing import Optional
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


def _get(path: str, record_id: str, auth_token: str, params: Optional[dict] = None) -> dict | list:
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    url = f"{_base_url()}{path}"
    try:
        response = httpx.get(url, headers={"Authorization": token}, params=params, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time - try again shortly."}
    except httpx.HTTPError:
        return {"error": "Could not reach LOS - try again shortly."}
    logger.info("GET %s -> %s", path, response.status_code)
    if response.status_code != 200:
        return _friendly_error(response.status_code, record_id)
    return response.json()


def _post_search(path: str, body: dict, what: str, auth_token: str) -> dict | list:
    """POST that only reads: LOS list screens send their filters in a POST body."""
    token = _bare(auth_token)
    if not token:
        return {"error": "No user token reached this tool - ask the user to sign in again."}
    try:
        response = httpx.post(f"{_base_url()}{path}", json=body,
                              headers={"Authorization": token}, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return {"error": "LOS did not answer in time - try again shortly."}
    except httpx.HTTPError:
        return {"error": "Could not reach LOS - try again shortly."}
    logger.info("POST %s -> %s", path, response.status_code)
    if response.status_code != 200:
        return _friendly_error(response.status_code, what)
    return response.json()


@mcp.tool()
def token_check(auth_token: str = "") -> dict:
    """Diagnostic: report whether a user token reached this server (never returns the token).

    Use only when another tool says no token arrived.
    """
    token = _bare(auth_token)
    return {"token_received": bool(token), "token_length": len(token)}


def _rows(data: dict | list | None, *list_keys: str) -> list | dict:
    """The records in a LOS answer, or an error dict - an unexpected answer must never read as "there are none"."""
    if isinstance(data, dict):
        if "error" in data:
            return data
        data = next((data[key] for key in list_keys if key in data), data or [])
    if data is None:
        return []
    return data if isinstance(data, list) else {"error": "LOS returned the records in an unexpected format."}


def _matches(row: dict, filters: dict) -> bool:
    """LOS silently ignores a filter it doesn't support, so check every filter on the row itself."""
    borrowers = " ".join(str(b.get("entityIdName")) for b in row.get("borrowers") or [])
    return all(
        wanted.lower() in f"{row.get(key) or ''} {borrowers if key == 'borrowerNames' else ''}".lower()
        for key, wanted in filters.items()
    )


def _list_loans(loan_type: str, limit: int, auth_token: str, filters: Optional[dict] = None) -> dict:
    """One page of a LOS loan list screen, newest first. `filters` is {LOS column: text it must contain}."""
    filters = filters or {}
    limit = max(1, min(limit, 100))
    body = {
        "startRow": 0, "endRow": limit, "skip": 0, "take": limit,
        "rowGroupCols": [], "valueCols": [], "pivotCols": [], "pivotMode": False, "groupKeys": [],
        "filterModel": {key: {"filterType": "text", "type": "contains", "filter": text} for key, text in filters.items()},
        "sortModel": [{"sort": "desc", "colId": "createdAt"}], "additionalPayload": {},
    }
    data = _rows(_post_search(f"/loan/v3/loanrequests?type={loan_type}", body, f"{loan_type} loans", auth_token),
                 "rows", "loanRequests", "data")
    if isinstance(data, dict):
        return data
    loans = [
        {
            "applicationNumber": row.get("applicationNumber"),
            **({"bookedLoanNumber": row.get("bookedLoanNumber"), "originalLoanAmount": row.get("originalLoanAmount")}
               if loan_type == "existing" else {}),
            "loanName": row.get("loanName"),
            "borrowers": [b.get("entityIdName") for b in row.get("borrowers") or []],
            "proposedLoanAmount": row.get("proposedLoanAmount"),
            "currency": row.get("currency"),
            "status": row.get("loanStatus") or row.get("bookedLoanStatus") or row.get("bookedLoanStatusRef"),
            "stage": row.get("stage"),
            "relationshipManagerName": row.get("relationshipManagerName"),
            "createdAt": row.get("createdAt"),
        }
        for row in data if _matches(row, filters)
    ]
    return {"returned": len(loans), "mayHaveMore": len(data) >= limit, "loans": loans}


@mcp.tool()
def list_inprocess_loans(limit: int = 20, auth_token: str = "") -> dict:
    """List in-process loan applications (not yet booked), newest first.

    Use when the user asks which loans are in process, or for recent applications. `limit` is how many to
    return (1-100). `returned` is how many are in this answer. If it equals `limit` there may be more, so say
    "at least <returned>" - never give it as the total.
    Do not use for withdrawn or declined loans (use list_withdrawn_loans or list_declined_loans), to find loans by
    borrower, name, stage or manager or to find booked loans (use search_loans), or to look up one application
    number (use get_loan).
    """
    return _list_loans("inprocess", limit, auth_token)


@mcp.tool()
def list_withdrawn_loans(limit: int = 20, auth_token: str = "") -> dict:
    """List withdrawn loan applications, most recently created first (not by the date they were withdrawn).

    Use when the user asks about loans the borrower or bank withdrew. `limit` is how many to return (1-100).
    `returned` is how many are in this answer. If it equals `limit` there may be more, so say
    "at least <returned>" - never give it as the total.
    It cannot filter by borrower or name, and search_loans does not cover these loans.
    Do not use to withdraw a loan (use withdraw_loan), or to look up one loan by its application number (use get_loan).
    """
    return _list_loans("withdrawn", limit, auth_token)


@mcp.tool()
def list_declined_loans(limit: int = 20, auth_token: str = "") -> dict:
    """List declined loan applications, most recently created first (not by the date they were declined).

    Use when the user asks about loans that were declined or rejected. `limit` is how many to return (1-100).
    `returned` is how many are in this answer. If it equals `limit` there may be more, so say
    "at least <returned>" - never give it as the total.
    It cannot filter by borrower or name, and search_loans does not cover these loans.
    Do not use to decline a loan, or to look up one loan by its application number (use get_loan).
    """
    return _list_loans("declined", limit, auth_token)


@mcp.tool()
def get_loan(application_number: str, auth_token: str = "") -> dict:
    """Get the main details of one in-process loan by its application number.

    application_number looks like XYZ0000044800 or LOSD000024037. It is not a booked loan number such as 147852369.

    Returns loan name, borrower, proposed amount, currency, status, stage, relationship manager, application date,
    loan type and loan product, or an error if the loan is not found.
    Use when the user gives an application number. If they give only a name or borrower, use search_loans first.
    For maturity and expiry dates use get_loan_general_info, for documents get_loan_files, for issues
    get_loan_exceptions.
    """
    if not application_number:
        return {"error": "application_number is required. Ask the user for the application number."}

    data = _get(f"/loan/v2/loanrequests/{quote(application_number, safe='')}", application_number, auth_token)
    if data == []:  # LOS answers an unknown number with 200 and an empty list, not a 404
        return _friendly_error(404, application_number)
    if not isinstance(data, dict):
        return {"error": "LOS returned the loan in an unexpected format."}
    if "error" in data:
        return data

    # Return the essential fields the model needs
    return {
        "applicationNumber": data.get("applicationNumber"),
        "loanName": data.get("loanName"),
        "borrowerName": data.get("borrowerName"),
        "proposedLoanAmount": data.get("proposedLoanAmount"),
        "currency": data.get("currency"),
        "loanStatus": data.get("loanStatus"),
        "stage": data.get("stage"),
        "relationshipManager": data.get("relationshipManager"),
        "applicationDate": data.get("applicationDate"),
        "loanType": data.get("loanType"),
        "loanProduct": data.get("loanProduct"),
    }


# General field -> LOS catalog that names its value (the record stores only the catalog id)
_GENERAL_CATALOGS = {
    "creditFacilityType": "credit_facility_type", "advisement": "advisement", "fedCallCode": "fed_call_code",
}


@mcp.tool()
def get_loan_general_info(application_number: str, auth_token: str = "") -> dict:
    """Get the General section of an in-process loan.

    application_number is the loan application number (format: XYZ0000044800, LOSD000024037).

    Returns Credit Facility Type, Advisement, FED Call Code, maturity date, expiry date and Loan Number.
    Use when the user asks about a loan's maturity or general settings. Not for booked (existing) loans.
    If a `note` says names could not be read, the first three fields are internal ids - don't show them as names.
    """
    if not application_number:
        return {"error": "application_number is required. Ask the user for the application number."}

    data = _get(f"/loan/v2/loanrequests/transactiondetails/{quote(application_number, safe='')}",
                application_number, auth_token, params={"type": "general"})
    if isinstance(data, dict) and "error" in data:
        return data
    if data == []:
        return _friendly_error(404, application_number)
    details = data.get("transactionDetails") if isinstance(data, dict) else None
    if not isinstance(details, dict):
        return {"error": "LOS returned the general information in an unexpected format."}

    result = {
        "applicationNumber": application_number,
        **{field: details.get(field) for field in _GENERAL_CATALOGS},
        "maturityDate": details.get("maturityDate"),
        "expiryDate": details.get("expiryDate"),
        "loanNumber": details.get("bookedLoanNumber"),
    }
    if any(result[field] is not None for field in _GENERAL_CATALOGS):
        catalog = _get("/loan/loanrequests/catalog", "catalog", auth_token,
                       params={"catalogType": ",".join(_GENERAL_CATALOGS.values()), "type": "lolc"})
        if not isinstance(catalog, dict) or "error" in catalog:
            return {**result, "note": "The names of the dropdown values could not be read."}
        for field, catalog_type in _GENERAL_CATALOGS.items():
            names = {str(c.get("catalogId")): c.get("catalogValue") for c in catalog.get(catalog_type) or []}
            result[field] = names.get(str(result[field]), result[field])
    return result


@mcp.tool()
def search_loans(
    loan_type: str = "inprocess",
    loan_name: str = "",
    borrower_name: str = "",
    stage: str = "",
    loan_status: str = "",
    relationship_manager_name: str = "",
    limit: int = 20,
    auth_token: str = "",
) -> dict:
    """Search loans by the filters on the loan list screens, newest first.

    loan_type: 'inprocess' (applications, default) or 'existing' (booked loans). To search both, call twice.

    Optional filters, all partial matches, combined with AND:
    - loan_name, borrower_name, relationship_manager_name
    - stage, loan_status: in-process loans only
    `limit` is how many to return (1-100).

    Use when the user asks to find loans by borrower, name, stage or relationship manager.
    If `mayHaveMore` is true there may be other matches, so never give `returned` as the total.
    Do not use for withdrawn or declined loans (use list_withdrawn_loans or list_declined_loans), or to look up one
    loan by its application number (use get_loan).
    """
    if loan_type not in ("inprocess", "existing"):
        return {"error": "loan_type must be 'inprocess' or 'existing'. To search both, call once for each."}
    if loan_type == "existing" and (stage or loan_status):
        return {"error": "stage and loan_status filters work only for in-process loans."}
    filters = {
        "loanName": loan_name, "borrowerNames": borrower_name, "stage": stage, "loanStatus": loan_status,
        "relationshipManagerName": relationship_manager_name,
    }
    return _list_loans(loan_type, limit, auth_token, {key: text for key, text in filters.items() if text})


_EXCEPTION_FIELDS = (
    "exceptionLoanId", "exceptionType", "exceptionSubtype", "customException", "severity", "status",
    "exceptionDescription", "dueDate", "relationshipManager",
)


@mcp.tool()
def get_loan_exceptions(
    loan_type: str,
    loan_identifier: str,
    auth_token: str = "",
) -> dict:
    """List the exceptions recorded on a loan.

    Both are required, and loan_identifier depends on loan_type:
    - 'inprocess': the application number (e.g., XYZ0000032918)
    - 'existing': the booked loan number (e.g., 147852369)
    The wrong kind of number can look like a loan with no exceptions, so ask the user if you are unsure.

    Returns each exception's type, subtype, severity, status and description. A field LOS left empty is
    missing from the answer. Resolved and waived exceptions can be included, so check `status`.
    Use when the user asks about exceptions, policy violations or outstanding issues on a loan.
    """
    if loan_type == "inprocess":
        name, label = "applicationNumber", "application number"
    elif loan_type == "existing":
        name, label = "loanNumber", "booked loan number"
    else:
        return {"error": "loan_type is required: 'inprocess' or 'existing'."}
    if not loan_identifier:
        return {"error": f"loan_identifier is required: the {label}. Ask the user for it."}

    rows = _rows(_get("/exception/exceptions", loan_identifier, auth_token,
                      params={"loanType": loan_type, name: loan_identifier}), "exceptions", "data")
    if isinstance(rows, dict):
        return rows
    return {"count": len(rows),
            "exceptions": [{f: row[f] for f in _EXCEPTION_FIELDS if row.get(f) is not None} for row in rows]}


_FILE_FIELDS = ("fileName", "fileDescription", "documentType", "categoryName", "status", "uploadedAt", "createdBy")


@mcp.tool()
def get_loan_files(
    loan_identifier: str,
    search_text: str = "",
    auth_token: str = "",
) -> dict:
    """List the files on a loan's Documents tab.

    loan_identifier is required:
    - in-process loans: the application number (e.g., XYZ0000036910)
    - booked (existing) loans: the booked loan number
    search_text (optional): keep only files whose name, document type or category contains this text.

    Returns file name, document type, category, status, upload date and uploader, not the file's content.
    Use when the user asks about documents, files or attachments on a loan.
    """
    if not loan_identifier:
        return {"error": "loan_identifier is required: the application number, or the booked loan number for a "
                         "booked loan. Ask the user for it."}

    rows = _rows(_get("/filemanager/efm/files", loan_identifier, auth_token,
                      params={"recordIds": loan_identifier, "isDisplayLos": "true"}), "rows", "data")
    if isinstance(rows, dict):
        return rows
    files = [
        {f: row[f] for f in _FILE_FIELDS if row.get(f) is not None} for row in rows
        if any(search_text.lower() in str(row.get(f) or "").lower() for f in ("fileName", "documentType", "categoryName"))
    ]
    return {"count": len(files), "totalFilesOnLoan": len(rows), "files": files}


def _loan_catalog(auth_token: str) -> list | dict:
    """Active rows of every level: level1 = loan type, level2 = loan product, level3 = loan structure.

    LOS returns all levels in one flat list even when asked for level1; parentCatalogId links them.
    """
    rows = _rows(_get("/loan/customloantype/catalog", "loan types", auth_token,
                      params={"catalogType": "level1", "type": "lolc"}), "data")
    return rows if isinstance(rows, dict) else [row for row in rows if row.get("isActive") is not False]


def _children(rows: list, parent_id: Optional[int] = None) -> list:
    """The choices under one catalog row (or the loan types, when no parent is given)."""
    return [
        {"id": row.get("catalogId"), "name": str(row.get("catalogValue") or "").strip(),
         "contains": [str(r.get("catalogValue")) for r in rows if r.get("parentCatalogId") == row.get("catalogId")]}
        for row in rows
        if (row.get("parentCatalogId") == parent_id if parent_id is not None else row.get("catalogType") == "level1")
    ]


def _pick(options: list, label: str, text: str, parent: str = "", show_all: bool = False) -> dict:
    """The one option whose id or full name is `text`, else an error with the choices - never a guess.

    Names repeat in LOS (several loan types share one name), so a repeated name must be settled by id.
    """
    wanted = text.strip().casefold()
    found = ([o for o in options if str(o["id"]).casefold() == wanted]
             or [o for o in options if o["name"].casefold() == wanted])
    if wanted and len(found) == 1:
        return found[0]
    under = f" under '{parent}'" if parent else ""
    if not wanted:
        problem = f"{label} is required{under}."
    elif found:
        problem = f"{len(found)} {label} entries are named '{text}'{under}."
    else:
        problem = f"No {label} is named '{text}'{under}."
    choices = found or [o for o in options if wanted in o["name"].casefold()] or (options if parent or show_all else [])
    if not choices:
        return {"error": f"{problem} Check the name with the user."}
    allowed = ", ".join(f"{o['name']} (id {o['id']})" for o in choices[:20])
    more = f", and {len(choices) - 20} more" if len(choices) > 20 else ""
    return {"error": f"{problem} Choose one of: {allowed}{more}. Show these to the user and use the id they pick.",
            "choices": choices[:20], "totalChoices": len(choices)}


@mcp.tool()
def get_loan_types(auth_token: str = "") -> dict:
    """List the active loan types set up in LOS (for example Commercial Real Estate), with their catalog ids.

    Use when the user asks which loan types exist, or to choose the loan type before creating a loan.
    There can be hundreds: show the user only those close to what they asked for, not the whole list.
    Several loan types can share one name: show the id with each, and use get_loan_products to tell them apart.
    Returns only the top level: for the loan products under one type, use get_loan_products. Do not use to
    find the type of one loan (use get_loan).
    """
    rows = _loan_catalog(auth_token)
    if isinstance(rows, dict):
        return rows
    types = [{"loanTypeId": t["id"], "loanType": t["name"]} for t in _children(rows)]
    return {"count": len(types), "loanTypes": types}


@mcp.tool()
def get_loan_products(loan_type: str, auth_token: str = "") -> dict:
    """List the loan products allowed under one loan type, with the loan structures under each product.

    loan_type is required: a loanTypeId (preferred) or the full loan type name from get_loan_types.

    Use after the loan type is chosen, to choose the loan product for a new loan. A product is valid only under
    its own loan type. If `loanStructures` is not empty, the new loan also needs one of them: tell the user which are
    allowed.
    """
    rows = _loan_catalog(auth_token)
    if isinstance(rows, dict):
        return rows
    chosen = _pick(_children(rows), "loan type", loan_type)
    if "error" in chosen:
        return chosen
    products = [
        {"loanProductId": p["id"], "loanProduct": p["name"],
         "loanStructures": [{"loanStructureId": s["id"], "loanStructure": s["name"]} for s in _children(rows, p["id"])]}
        for p in _children(rows, chosen["id"])
    ]
    return {"loanTypeId": chosen["id"], "loanType": chosen["name"], "count": len(products), "loanProducts": products}


def _borrowers(name: str, auth_token: str) -> list | dict:
    """Relationships whose full name contains `name`, as LOS returns them."""
    name = name.strip()
    body = {
        "sortModel": [{"sort": "asc", "colId": "fullName"}],
        "filterModel": {"fullName": {"filterType": "text", "type": "contains", "filter": name}},
        "skip": 0, "take": 1000,
    }
    rows = _rows(_post_search("/relationship/entity/api/entity/v4/nonliaisonsentities", body, name, auth_token),
                 "rows", "data")
    return rows if isinstance(rows, dict) else [row for row in rows if _matches(row, {"fullName": name})]


# Names repeat in LOS, so show enough to tell two borrowers with the same name apart.
_BORROWER_FIELDS = ("entityId", "fullName", "entityType", "statusName", "relationshipManager", "cityName", "stateName",
                    "phone", "coreUniqueId")


@mcp.tool()
def search_borrowers(borrower_name: str, limit: int = 20, auth_token: str = "") -> dict:
    """Search the relationships in LOS that can be the borrower on a loan, by full or part of the name.

    Use before create_loan_record, to find the borrower and let the user confirm which one they mean, or when
    the user asks whether a borrower exists. `limit` is how many to return (1-100); `totalFound` is how many matched.
    Several borrowers can share one name: show the user the other details (status, city, relationship manager) too.
    Pass the chosen borrower's fullName and entityId to create_loan_record. An entityId is not a loan number.
    Do not use to find a borrower's loans (use search_loans).
    """
    if not borrower_name.strip():
        return {"error": "borrower_name is required: all or part of the name. Ask the user for it."}
    rows = _borrowers(borrower_name, auth_token)
    if isinstance(rows, dict):
        return rows
    return {"totalFound": len(rows),
            "borrowers": [{f: row.get(f) for f in _BORROWER_FIELDS} for row in rows[:max(1, min(limit, 100))]]}


def _users(name: str, auth_token: str) -> list | dict:
    """LOS users whose full name contains `name`."""
    name = name.strip()
    body = {"filterModel": {"fullName": {"filterType": "text", "type": "contains", "filter": name}}}
    rows = _rows(_post_search("/admin/api/admin/v2/users/names", body, name, auth_token), "rows", "data")
    return rows if isinstance(rows, dict) else [row for row in rows if _matches(row, {"fullName": name})]


@mcp.tool()
def search_relationship_managers(name: str, limit: int = 20, auth_token: str = "") -> dict:
    """Search the LOS users who can be the relationship manager on a loan, by full or part of the name.

    Use before create_loan_record, to find the relationship manager and let the user confirm which one they mean.
    `limit` is how many to return (1-100); `totalFound` is how many matched.
    Pass the chosen user's fullName and relationshipManagerId to create_loan_record.
    Do not use to find borrowers (use search_borrowers) or a manager's loans (use search_loans).
    """
    if not name.strip():
        return {"error": "name is required: all or part of the relationship manager's name. Ask the user for it."}
    rows = _users(name, auth_token)
    if isinstance(rows, dict):
        return rows
    return {"totalFound": len(rows),
            "relationshipManagers": [{"relationshipManagerId": row.get("id"), "fullName": row.get("fullName")}
                                     for row in rows[:max(1, min(limit, 100))]]}


def _withdrawal_choices(auth_token: str) -> dict:
    """{"withdrawal_reason": [...], "withdrawal_received_from": [...]} as id/name options, or an error dict."""
    keys = ("withdrawal_reason", "withdrawal_received_from")
    data = _get("/loan/loanrequests/catalog", "withdrawal options", auth_token,
                params={"catalogType": ",".join(keys), "type": "lolc"})
    if isinstance(data, dict) and "error" in data:
        return data
    if not isinstance(data, dict) or not all(data.get(key) for key in keys):
        return {"error": "LOS returned the withdrawal options in an unexpected format."}
    return {key: [{"id": row.get("catalogId"), "name": str(row.get("catalogValue") or "").strip()}
                  for row in data[key] if row.get("isActive") is not False] for key in keys}


@mcp.tool()
def get_withdrawal_options(auth_token: str = "") -> dict:
    """List the allowed values for withdrawing a loan: the reasons, and how the withdrawal request was received.

    Use before withdraw_loan, to show the user both lists and let them choose, or when the user asks which
    withdrawal reasons exist. This does not withdraw anything.
    Do not use to find why one loan was withdrawn.
    """
    choices = _withdrawal_choices(auth_token)
    if "error" in choices:
        return choices
    return {
        "withdrawalReasons": [{"withdrawalReasonId": c["id"], "withdrawalReason": c["name"]}
                              for c in choices["withdrawal_reason"]],
        "receivedFrom": [{"receivedFromId": c["id"], "receivedFrom": c["name"]}
                         for c in choices["withdrawal_received_from"]],
    }
