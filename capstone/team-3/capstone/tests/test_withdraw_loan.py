"""Offline tests for withdraw_loan and get_withdrawal_options (httpx is mocked - no LOS calls)."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp"))

import server  # noqa: E402,F401  (registers every tool)
from mcp_instance import mcp  # noqa: E402
from tools import crud_tools, read_tools  # noqa: E402

CATALOG = {  # trimmed from the real answer (2026-12-17)
    "withdrawal_reason": [
        {"catalogId": 1000671, "catalogValue": "Application withdrawn by the applicant", "isActive": True},
        {"catalogId": 1000672, "catalogValue": "Other (Describe Below)", "isActive": True},
        {"catalogId": 9, "catalogValue": "Retired", "isActive": False}],
    "withdrawal_received_from": [
        {"catalogId": 1000673, "catalogValue": "Phone", "isActive": True},
        {"catalogId": 1000674, "catalogValue": "E-mail", "isActive": True}],
}
GOOD = {"application_number": "XYZ1", "withdrawal_reason": "1000672", "withdrawal_date": "12/17/2026",
        "received_from": "phone", "withdrawal_notes": "Test", "auth_token": "Bearer abc"}


@pytest.fixture
def los(monkeypatch):
    fake = Mock(puts=[], catalog=CATALOG, loan={"applicationNumber": "XYZ1", "loanName": "Barn", "borrowerName": "Acme"},
                status=200, answer={"newApplicationNumber": "XYZ1_WD"}, down=False)

    def get(url, params=None, **_):
        if url.endswith("/loan/loanrequests/catalog"):
            assert params == {"catalogType": "withdrawal_reason,withdrawal_received_from", "type": "lolc"}
            return Mock(status_code=200, json=lambda: fake.catalog)
        return Mock(status_code=200, json=lambda: fake.loan)

    def put(url, json, headers, timeout):
        assert timeout == 60  # 10 seconds was too short: LOS saved a loan after we had given up
        fake.puts.append((url, json, headers))
        if fake.down:
            raise httpx.ReadTimeout("slow")
        return Mock(status_code=fake.status, json=lambda: fake.answer, text="Not valid data.")

    monkeypatch.setenv("LOS_API_BASE_URL", "https://los.test")
    monkeypatch.setattr(read_tools.httpx, "get", get)
    monkeypatch.setattr(read_tools.httpx, "put", put)
    return fake


def _confirmed():
    return crud_tools.withdraw_loan(**GOOD, confirmationToken=crud_tools.withdraw_loan(**GOOD)["confirmationToken"])


def test_form_requires_every_ui_field():
    tool = next(t for t in asyncio.run(mcp.list_tools()) if t.name == "withdraw_loan")
    assert set(tool.inputSchema["required"]) == {
        "application_number", "withdrawal_reason", "withdrawal_date", "received_from", "withdrawal_notes"}


def test_options_lists_only_active_values(los):
    result = read_tools.get_withdrawal_options(auth_token="abc")
    assert [r["withdrawalReasonId"] for r in result["withdrawalReasons"]] == [1000671, 1000672]
    assert result["receivedFrom"][0] == {"receivedFromId": 1000673, "receivedFrom": "Phone"}
    los.catalog = {}
    assert "unexpected format" in read_tools.get_withdrawal_options(auth_token="abc")["error"]


def test_previews_first_then_sends_what_the_screen_sends(los):
    preview = crud_tools.withdraw_loan(**GOOD)["preview"]
    assert (preview["loanName"], preview["reasonForWithdrawal"], preview["requestReceivedBy"]) == (
        "Barn", "Other (Describe Below)", "Phone")
    assert los.puts == []

    assert _confirmed()["newApplicationNumber"] == "XYZ1_WD"
    assert los.puts == [("https://los.test/loan/v2/loanrequests/XYZ1/withdraw", {
        "withdrawalReason": 1000672, "withdrawalDate": "12/17/2026, 05:30:00.000 AM", "receivedFrom": 1000673,
        "withdrawalNotes": "Test"}, {"Authorization": "abc"})]


def test_token_for_one_loan_cannot_withdraw_another(los):
    token = crud_tools.withdraw_loan(**GOOD)["confirmationToken"]
    again = crud_tools.withdraw_loan(**{**GOOD, "application_number": "XYZ2"}, confirmationToken=token)
    assert again["requiresConfirmation"] and los.puts == []


@pytest.mark.parametrize("changes, text", [
    ({"withdrawal_notes": " "}, "withdrawal_notes"), ({"withdrawal_date": "soon"}, "not a date"),
    ({"withdrawal_reason": "Bored"}, "Choose one of: Application withdrawn by the applicant (id 1000671), Other"),
    ({"withdrawal_reason": "Retired"}, "No withdrawal reason"), ({"received_from": "Fax"}, "Phone (id 1000673)"),
    ({"auth_token": ""}, "sign in"),
])
def test_bad_input_is_a_clear_error(los, changes, text):
    assert text in crud_tools.withdraw_loan(**{**GOOD, **changes})["error"]
    assert los.puts == []


def test_unknown_loan_is_not_withdrawn(los):
    los.loan = []
    assert crud_tools.withdraw_loan(**GOOD) == {"error": "Not found: XYZ1"}


def test_failed_withdraw_never_claims_success(los):
    los.answer = {}
    assert "may not have been withdrawn" in _confirmed()["error"]
    los.status = 400
    assert "Not valid data." in _confirmed()["error"]
    los.down = True
    error = _confirmed()["error"]
    assert "within 60 seconds" in error and "may or may not" in error
