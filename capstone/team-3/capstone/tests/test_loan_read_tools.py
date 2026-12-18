"""Offline tests for the loan read tools (httpx is mocked - no LOS calls)."""

import sys
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp"))

from tools import read_tools  # noqa: E402


def _call(status=200, body=None, **kwargs):
    with patch.object(read_tools.httpx, "post", return_value=Mock(status_code=status, json=lambda: body)) as post:
        return read_tools.list_inprocess_loans(auth_token="Bearer abc", **kwargs), post


def test_list_inprocess_loans_calls_los_and_trims_rows(monkeypatch):
    monkeypatch.setenv("LOS_API_BASE_URL", "https://los.test/")
    # Field names as LOS really sends them (checked 2026-12-16); values are made up.
    row = {"applicationNumber": "XYZ1", "loanName": "Acme", "loanStatus": "In-Process", "currency": "USD",
           "borrowers": [{"entityId": "E1", "entityIdName": "Acme Ltd"}], "loanTeamUsers": ["x"]}
    result, post = _call(body=[row], limit=500)

    assert post.call_args.args[0] == "https://los.test/loan/v3/loanrequests?type=inprocess"
    assert post.call_args.kwargs["headers"] == {"Authorization": "abc"}
    assert post.call_args.kwargs["json"]["take"] == 100  # capped
    assert result["returned"] == 1
    assert result["loans"][0]["borrowers"] == ["Acme Ltd"]
    assert result["loans"][0]["status"] == "In-Process"
    assert "loanTeamUsers" not in result["loans"][0]


def test_list_inprocess_loans_empty_is_not_an_error():
    assert _call(body=[])[0] == {"returned": 0, "mayHaveMore": False, "loans": []}


def test_list_inprocess_loans_unexpected_shape_is_an_error():
    assert "unexpected format" in _call(body={"message": "ok"})[0]["error"]


def test_list_inprocess_loans_expired_token():
    assert "sign in again" in _call(status=401)[0]["error"]


def test_list_inprocess_loans_without_token_never_calls_los():
    with patch.object(read_tools.httpx, "post") as post:
        assert "sign in" in read_tools.list_inprocess_loans()["error"]
    post.assert_not_called()


def test_list_inprocess_loans_los_unreachable():
    with patch.object(read_tools.httpx, "post", side_effect=httpx.ConnectError("down")):
        assert "Could not reach LOS" in read_tools.list_inprocess_loans(auth_token="abc")["error"]


@pytest.mark.parametrize("tool, loan_type", [
    (read_tools.list_inprocess_loans, "inprocess"),
    (read_tools.list_withdrawn_loans, "withdrawn"),
    (read_tools.list_declined_loans, "declined"),
])
def test_each_list_tool_asks_for_its_own_type(tool, loan_type):
    with patch.object(read_tools.httpx, "post", return_value=Mock(status_code=200, json=lambda: [])) as post:
        assert tool(limit=5, auth_token="abc") == {"returned": 0, "mayHaveMore": False, "loans": []}
    assert post.call_args.args[0].endswith(f"/loan/v3/loanrequests?type={loan_type}")
    assert post.call_args.kwargs["json"]["take"] == 5


# Shapes below follow the real loan / exception agents' tests in the service repo; values are made up.
def _get_call(tool, *bodies, **kwargs):
    replies = [Mock(status_code=200, json=lambda b=b: b) for b in bodies]
    with patch.dict("os.environ", {"LOS_API_BASE_URL": "https://los.test"}), \
            patch.object(read_tools.httpx, "get", side_effect=replies) as get:
        return tool(auth_token="abc", **kwargs), get


def test_general_info_reads_transaction_details_and_names_dropdowns():
    general = {"transactionDetails": {"creditFacilityType": 1, "advisement": 99, "maturityDate": "2030-05-01",
                                      "bookedLoanNumber": "B1"}}
    catalog = {"credit_facility_type": [{"catalogId": 1, "catalogValue": "Term Loan"}]}
    result, get = _get_call(read_tools.get_loan_general_info, general, catalog, application_number="L/1")

    assert get.call_args_list[0].args[0] == "https://los.test/loan/v2/loanrequests/transactiondetails/L%2F1"
    assert get.call_args_list[0].kwargs["params"] == {"type": "general"}
    assert result["creditFacilityType"] == "Term Loan"
    assert result["advisement"] == 99  # not in the catalog: id kept
    assert result["fedCallCode"] is None
    assert (result["maturityDate"], result["loanNumber"]) == ("2030-05-01", "B1")


def test_general_info_still_answers_when_the_catalog_fails():
    result, _ = _get_call(read_tools.get_loan_general_info, {"transactionDetails": {"creditFacilityType": 1}},
                          {"error": "x"}, application_number="L1")
    assert result["creditFacilityType"] == 1 and "note" in result


def test_general_info_unexpected_shape_is_an_error():
    assert "unexpected format" in _get_call(read_tools.get_loan_general_info, {}, application_number="L1")[0]["error"]


def test_search_sends_filter_model_and_drops_rows_los_did_not_filter():
    rows = [{"applicationNumber": "A1", "borrowers": [{"entityIdName": "Acme Ltd"}]},
            {"applicationNumber": "A2", "borrowers": [{"entityIdName": "Other"}]}]
    with patch.object(read_tools.httpx, "post", return_value=Mock(status_code=200, json=lambda: rows)) as post:
        result = read_tools.search_loans(borrower_name="acme", limit=2, auth_token="abc")
    assert post.call_args.args[0].endswith("/loan/v3/loanrequests?type=inprocess")
    assert post.call_args.kwargs["json"]["filterModel"] == {
        "borrowerNames": {"filterType": "text", "type": "contains", "filter": "acme"}}
    assert [loan["applicationNumber"] for loan in result["loans"]] == ["A1"]
    assert result["mayHaveMore"] is True


def test_search_existing_returns_booked_fields():
    row = {"bookedLoanNumber": "B1", "originalLoanAmount": 5, "bookedLoanStatus": "Active"}
    with patch.object(read_tools.httpx, "post", return_value=Mock(status_code=200, json=lambda: [row])):
        loan = read_tools.search_loans("existing", auth_token="abc")["loans"][0]
    assert (loan["bookedLoanNumber"], loan["originalLoanAmount"], loan["status"]) == ("B1", 5, "Active")


@pytest.mark.parametrize("kwargs", [{"loan_type": "both"}, {"loan_type": "existing", "stage": "Approval"}])
def test_search_rejects_what_los_cannot_filter(kwargs):
    assert "error" in read_tools.search_loans(auth_token="abc", **kwargs)


@pytest.mark.parametrize("kwargs, params", [
    ({"loan_type": "inprocess", "loan_identifier": "A1"}, {"loanType": "inprocess", "applicationNumber": "A1"}),
    ({"loan_type": "existing", "loan_identifier": "B1"}, {"loanType": "existing", "loanNumber": "B1"}),
])
def test_exceptions_call(kwargs, params):
    row = {"exceptionType": "Documentation", "severity": "Critical", "customException": None}
    result, get = _get_call(read_tools.get_loan_exceptions, [row], **kwargs)
    assert get.call_args.args[0] == "https://los.test/exception/exceptions"
    assert get.call_args.kwargs["params"] == params
    assert result == {"count": 1, "exceptions": [{"exceptionType": "Documentation", "severity": "Critical"}]}


def test_exceptions_none_and_unexpected_are_different():
    ask = {"loan_type": "inprocess", "loan_identifier": "A1"}
    assert _get_call(read_tools.get_loan_exceptions, [], **ask)[0]["count"] == 0
    assert "unexpected format" in _get_call(read_tools.get_loan_exceptions, {"message": "ok"}, **ask)[0]["error"]
    assert "application number" in read_tools.get_loan_exceptions("inprocess", "", auth_token="abc")["error"]


@pytest.mark.parametrize("name, required", [
    ("get_loan_exceptions", ["loan_type", "loan_identifier"]),
    ("get_loan_files", ["loan_identifier"]),
])
def test_form_marks_needed_inputs_required(name, required):
    assert read_tools.mcp._tool_manager.get_tool(name).parameters["required"] == required


def test_files_call_filters_and_hides_storage_fields():
    rows = [{"fileName": "Tax Return.pdf", "categoryName": "Financials", "s3Key": "secret"}, {"fileName": "Note.pdf"}]
    result, get = _get_call(read_tools.get_loan_files, rows, loan_identifier="A1", search_text="tax")
    assert get.call_args.args[0] == "https://los.test/filemanager/efm/files"
    assert get.call_args.kwargs["params"] == {"recordIds": "A1", "isDisplayLos": "true"}
    assert result == {"count": 1, "totalFilesOnLoan": 2,
                      "files": [{"fileName": "Tax Return.pdf", "categoryName": "Financials"}]}


def test_files_needs_a_number():
    assert "loan_identifier is required" in read_tools.get_loan_files("", auth_token="abc")["error"]


def test_get_reports_los_unreachable():
    with patch.object(read_tools.httpx, "get", side_effect=httpx.ConnectError("down")):
        assert "Could not reach LOS" in read_tools.get_loan("A1", auth_token="abc")["error"]


@pytest.mark.parametrize("tool", [read_tools.get_loan, read_tools.get_loan_general_info])
def test_unknown_application_number_is_not_found(tool):
    # LOS really answers get_loan with a list here (seen 2026-12-17), not a 404.
    assert _get_call(tool, [], application_number="NOPE")[0] == {"error": "Not found: NOPE"}
    assert "unexpected format" in _get_call(tool, [{"x": 1}], application_number="NOPE")[0]["error"]


def test_loan_types_keeps_only_active_level1():
    rows = [{"catalogId": 1, "catalogValue": "Agriculture", "catalogType": "level1", "isActive": True},
            {"catalogId": 2, "catalogValue": "Poultry", "catalogType": "level2", "parentCatalogId": 1, "isActive": True},
            {"catalogId": 3, "catalogValue": "Old", "catalogType": "level1", "isActive": False}]
    result, get = _get_call(read_tools.get_loan_types, rows)
    assert get.call_args.args[0] == "https://los.test/loan/customloantype/catalog"
    assert get.call_args.kwargs["params"] == {"catalogType": "level1", "type": "lolc"}
    assert result == {"count": 1, "loanTypes": [{"loanTypeId": 1, "loanType": "Agriculture"}]}
