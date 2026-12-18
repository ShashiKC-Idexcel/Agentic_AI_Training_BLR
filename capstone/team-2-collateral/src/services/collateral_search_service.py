"""Collateral search service: lists collateral records from the LOS (read-only).

Endpoint (collateral-service):
- POST /collateral/v2/records   the search grid; filterModel narrows by name, sortModel orders rows

The tool layer (tools/search_tools.py) only declares the MCP tool and calls list_records().
Never logs the token.
"""

import logging

from tools.read_tools import _post

logger = logging.getLogger(__name__)

MAX_LIMIT = 50
MAX_NAME_LEN = 100

SUMMARY_KEYS = (
    "collateralId", "collateralName", "collateralValue", "collateralStatus",
    "mainTypeName", "subTypeName", "ownerNames", "modifiedAt",
)


def _rows(data) -> list:
    """LOS wraps rows differently per endpoint."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("rows", "data", "items", "result", "response"):
            if isinstance(data.get(key), list):
                return data[key]
            if isinstance(data.get(key), dict) and isinstance(data[key].get("rows"), list):
                return data[key]["rows"]
    return []


def search_body(name: str, limit: int) -> dict:
    """The grid request: newest modified first, optionally filtered by partial name."""
    return {
        "startRow": 0,
        "endRow": limit,
        "skip": 0,
        "take": limit,
        "rowGroupCols": [],
        "valueCols": [],
        "pivotCols": [],
        "pivotMode": False,
        "groupKeys": [],
        "filterModel": (
            {"collateralName": {"filterType": "text", "type": "contains", "filter": name}}
            if name else {}
        ),
        "sortModel": [{"sort": "desc", "colId": "modifiedAt"}],
        "additionalPayload": {},
    }


def list_records(collateral_name: str, limit, auth_token: str) -> dict:
    """Summaries of up to `limit` collaterals, or {"error": ...} the model can act on."""
    try:
        limit = max(1, min(int(limit), MAX_LIMIT))
    except (TypeError, ValueError):
        return {"error": "limit must be a whole number."}

    name = (collateral_name or "").strip()
    if len(name) > MAX_NAME_LEN:
        return {"error": f"collateral_name is too long (max {MAX_NAME_LEN} characters)."}

    logger.info("list_records name=%r limit=%d", name, limit)
    data = _post("/collateral/v2/records", search_body(name, limit), auth_token, name or "collaterals")

    if isinstance(data, dict) and "error" in data and not _rows(data):
        return data

    items = [
        {k: r.get(k) for k in SUMMARY_KEYS}
        for r in _rows(data)
        if isinstance(r, dict) and r.get("collateralId")
    ]
    items = items[:limit]

    if not items:
        return {"collaterals": [], "count": 0, "message": "No collateral records found."}

    return {
        "collaterals": items,
        "count": len(items),
        "metadata": {"source": "LOS API", "count_scope": "returned page only", "tenant_total_known": False, "supported_filters": ["collateral_name"], "limit": limit},
        "message": f"Showing up to {limit}; narrow with collateral_name if the one you want is missing.",
    }
