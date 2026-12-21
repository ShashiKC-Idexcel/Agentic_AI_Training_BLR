"""Unit tests for team-6 Tickler read and CRUD tools (all HTTP calls mocked)."""

import sys
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import pytest

STARTER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STARTER / "mcp"))

from tools import crud_tools, read_tools  # noqa: E402


@pytest.fixture(autouse=True)
def _set_los_base_url(monkeypatch):
    monkeypatch.setenv("LOS_API_BASE_URL", "https://losdevapi.cyncsoftware.com/loan/v2/loanrequests/")


def _mock_response(status_code: int, json_data):
    resp = Mock(status_code=status_code)
    resp.json.return_value = json_data
    return resp


def test_list_ticklers_passes_filters():
    with patch.object(read_tools.httpx, "request", return_value=_mock_response(200, [{"ticklerId": "T-1"}])) as req:
        res = read_tools.list_ticklers(loan_number="LN-100", status="Past Due", auth_token="Bearer tok")
    assert res == [{"ticklerId": "T-1"}]
    _, kwargs = req.call_args
    assert req.call_args.args == ("GET", "https://losdevapi.cyncsoftware.com/covenant/ticklers")
    assert kwargs["params"] == {"loanNumber": "LN-100", "status": "Past Due"}
    assert kwargs["headers"] == {"Authorization": "tok"}


def test_get_tickler_requires_id_and_fetches_record():
    assert "required" in read_tools.get_tickler("", auth_token="tok")["error"]
    with patch.object(read_tools.httpx, "request", return_value=_mock_response(200, {"ticklerId": "T-1"})) as req:
        res = read_tools.get_tickler("T-1", auth_token="tok")
    assert res["ticklerId"] == "T-1"
    assert req.call_args.args == ("GET", "https://losdevapi.cyncsoftware.com/covenant/ticklers/T-1")


def test_browse_ticklers_posts_filter_body():
    body = {"allHistory": True, "page": 1}
    with patch.object(read_tools.httpx, "request", return_value=_mock_response(200, {"rows": []})) as req:
        res = read_tools.browse_ticklers(filter_body=body, auth_token="tok")
    assert res == {"rows": []}
    assert req.call_args.args == ("POST", "https://losdevapi.cyncsoftware.com/covenant/V2/ticklers")
    assert req.call_args.kwargs["json"] == body


def test_get_tickler_comments_requires_evaluation_id():
    assert "required" in read_tools.get_tickler_comments("", auth_token="tok")["error"]
    with patch.object(read_tools.httpx, "request", return_value=_mock_response(200, [{"comment": "ok"}])) as req:
        res = read_tools.get_tickler_comments("EV-9", auth_token="tok")
    assert res == [{"comment": "ok"}]
    assert req.call_args.args == (
        "GET",
        "https://losdevapi.cyncsoftware.com/covenant/ticklers/evaluations/EV-9/comments",
    )


def test_create_tickler_preview_then_confirm():
    payload = {"ticklerName": "Annual Financials", "entityId": "XYZ0096239C", "dueDate": "2026-12-31"}
    with patch.object(crud_tools.httpx, "request") as req:
        preview = crud_tools.create_tickler(payload=payload, auth_token="tok")
        assert preview["requiresConfirmation"] is True
        req.assert_not_called()

        req.return_value = _mock_response(201, {"ticklerId": "T-99"})
        saved = crud_tools.create_tickler(
            payload=payload,
            confirmationToken=preview["confirmationToken"],
            auth_token="tok",
        )
    assert saved == {"ticklerId": "T-99"}
    assert req.call_args.args == ("POST", "https://losdevapi.cyncsoftware.com/covenant/ticklers")
    sent = req.call_args.kwargs["json"]
    assert sent["entityList"] == [{"entityId": "XYZ0096239C"}]
    assert sent["evaluationDate"] == "12/31/2026"
    assert sent["asOfDate"] == "12/31/2026"


def test_update_tickler_preview_then_confirm():
    assert "required" in crud_tools.update_tickler("", {"ticklerName": "X"}, auth_token="tok")["error"]
    payload = {"evaluationFrequency": "Monthly"}
    existing = {"ticklerId": "T-1", "ticklerName": "Orig", "evaluationFrequency": "Bi-Weekly"}
    with patch.object(
        crud_tools.httpx,
        "request",
        side_effect=[_mock_response(200, existing), _mock_response(200, {"ok": True})],
    ) as req:
        preview = crud_tools.update_tickler("T-1", payload, auth_token="tok")
        assert preview["requiresConfirmation"] is True
        res = crud_tools.update_tickler("T-1", payload, confirmationToken=preview["confirmationToken"], auth_token="tok")
    assert res == {"ok": True}
    assert req.call_args_list[0].args == ("GET", "https://losdevapi.cyncsoftware.com/covenant/ticklers/T-1")
    assert req.call_args_list[1].args == ("PUT", "https://losdevapi.cyncsoftware.com/covenant/ticklers/T-1")
    assert req.call_args_list[1].kwargs["json"] == {
        "ticklerId": "T-1",
        "ticklerName": "Orig",
        "evaluationFrequency": "Monthly",
    }


def test_update_tickler_token_bound_to_target_id():
    payload = {"ticklerId": "T-1", "ticklerName": "Reviewed"}
    preview = crud_tools.update_tickler("T-1", payload, auth_token="tok")
    with patch.object(crud_tools.httpx, "request") as req:
        res = crud_tools.update_tickler("T-2", payload, confirmationToken=preview["confirmationToken"], auth_token="tok")
    assert res["requiresConfirmation"] is True
    assert res["confirmationToken"] != preview["confirmationToken"]
    req.assert_not_called()


def test_update_tickler_evaluation_comment_preview_and_confirm():
    assert "required" in crud_tools.update_tickler_evaluation_comment("", "EV-1", "hi", auth_token="tok")["error"]
    with patch.object(crud_tools.httpx, "request", return_value=_mock_response(200, {"updated": True})) as req:
        preview = crud_tools.update_tickler_evaluation_comment("T-1", "EV-1", "Reviewed", auth_token="tok")
        assert preview["requiresConfirmation"] is True
        res = crud_tools.update_tickler_evaluation_comment(
            "T-1", "EV-1", "Reviewed", confirmationToken=preview["confirmationToken"], auth_token="tok"
        )
    assert res == {"updated": True}
    assert req.call_args.args == (
        "PUT",
        "https://losdevapi.cyncsoftware.com/covenant/ticklers/T-1/evaluations/EV-1/comment",
    )


def test_delete_tickler_preview_confirm_and_timeout_message():
    assert "required" in crud_tools.delete_tickler("", auth_token="tok")["error"]
    preview = crud_tools.delete_tickler("T-1", auth_token="tok")
    assert preview["requiresConfirmation"] is True

    with patch.object(crud_tools.httpx, "request", side_effect=httpx.TimeoutException("timed out")):
        res = crud_tools.delete_tickler("T-1", confirmationToken=preview["confirmationToken"], auth_token="tok")
    assert "may or may not have been saved" in res["error"]
