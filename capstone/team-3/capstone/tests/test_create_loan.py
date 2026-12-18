"""Offline tests for create_loan_record and its lookup tools (httpx is mocked - no LOS calls)."""

import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp"))

import server  # noqa: E402,F401  (registers every tool)
from mcp_instance import mcp  # noqa: E402
from tools import crud_tools, read_tools  # noqa: E402


def _row(catalog_id, name, level, parent=None, active=True):
    return {"catalogId": catalog_id, "catalogValue": name, "catalogType": f"level{level}",
            "parentCatalogId": parent, "isActive": active}


# Shaped like the real catalog: one flat list, and loan type names that repeat.
CATALOG = [
    _row(1, "Agriculture", 1), _row(2, "SBA Loan", 1), _row(3, "SBA Loan", 1),
    _row(10, "Poultry", 2, 1), _row(11, "Cattle", 2, 1), _row(12, "Old", 2, 1, active=False),
    _row(20, "SBA 504", 2, 2), _row(30, "SBA 7(a)", 2, 3),
    _row(100, "Term", 3, 11), _row(101, "Revolving", 3, 11),
]
BORROWERS = [{"entityId": "E1", "fullName": "Acme Ltd", "entityType": "Business"},
             {"entityId": "E2", "fullName": "Acme Ltd Holdings", "entityType": "Business"}]
# `id` is the user id LOS wants; `_id` is only the search index key.
USERS = [{"_id": "6b22", "id": 77, "fullName": "jane r"}, {"_id": "6b23", "id": 78, "fullName": "Jane Roe"}]
GOOD = {"loan_name": "New barn", "borrower_name": "acme ltd", "relationship_manager_name": "Jane R",
        "application_date": "12/17/2026", "proposed_loan_amount": 250000,
        "loan_type": "Agriculture", "loan_product": "Poultry", "auth_token": "abc"}


@pytest.fixture
def los(monkeypatch):
    """Fake LOS. `los.created` holds the bodies sent to the create endpoint."""
    fake = Mock(created=[], borrowers=BORROWERS, users=USERS, status=200, answer={"applicationNumber": "XYZ1"}, down=False)

    def post(url, json, **_):
        if url == "https://los.test/relationship/entity/api/entity/v4/nonliaisonsentities":
            fake.searched = json
            return Mock(status_code=200, json=lambda: fake.borrowers)
        if url == "https://los.test/admin/api/admin/v2/users/names":
            fake.searched = json
            return Mock(status_code=200, json=lambda: fake.users)
        assert url == "https://los.test/loan/v2/loanrequests?iscommitment=false"
        fake.created.append(json)
        if fake.down:
            raise httpx.ReadError("cut off")
        return Mock(status_code=fake.status, json=lambda: fake.answer, text="Not valid data.")

    monkeypatch.setenv("LOS_API_BASE_URL", "https://los.test")
    monkeypatch.setattr(read_tools.httpx, "get", lambda *a, **k: Mock(status_code=200, json=lambda: CATALOG))
    monkeypatch.setattr(read_tools.httpx, "post", post)
    return fake


def _confirmed(**changes):
    args = {**GOOD, **changes}
    return crud_tools.create_loan_record(
        **args, confirmationToken=crud_tools.create_loan_record(**args)["confirmationToken"])


def test_form_requires_the_ui_fields():
    tool = next(t for t in asyncio.run(mcp.list_tools()) if t.name == "create_loan_record")
    assert set(tool.inputSchema["required"]) == {
        "loan_name", "borrower_name", "relationship_manager_name", "application_date",
        "proposed_loan_amount", "loan_type", "loan_product"}


def test_first_call_only_previews_then_confirm_creates(los):
    first = crud_tools.create_loan_record(**GOOD)
    assert first["requiresConfirmation"] and first["preview"]["borrower"] == "Acme Ltd"
    assert (first["preview"]["relationshipManager"], first["preview"]["relationshipManagerId"]) == ("jane r", 77)
    assert los.created == []

    assert _confirmed()["applicationNumber"] == "XYZ1"
    loan = los.created[0]["loans"][0]
    assert (loan["level1"], loan["level2"], loan["level3"], loan["relationshipManager"]) == (1, 10, None, 77)
    assert loan["borrowers"] == [{"entityId": "E1", "contacts": [], "isPrimary": True}]
    assert loan["proposedLoanAmount"] == 250000
    assert re.fullmatch(r"12/17/2026, \d\d:\d\d:\d\d\.\d{3} [AP]M", loan["applicationDate"])


def test_changed_details_need_a_new_confirmation(los):
    token = crud_tools.create_loan_record(**GOOD)["confirmationToken"]
    again = crud_tools.create_loan_record(**{**GOOD, "loan_name": "Other"}, confirmationToken=token)
    assert again["requiresConfirmation"] and los.created == []


@pytest.mark.parametrize("changes, text, ids", [
    ({"loan_product": "SBA 504"}, "No loan product", [10, 11]),             # product of another loan type
    ({"loan_product": "Old"}, "No loan product", [10, 11]),                 # inactive product
    ({"loan_type": "SBA Loan"}, "2 loan type entries", [2, 3]),             # repeated name
    ({"loan_product": "Cattle"}, "loan structure is required", [100, 101]),  # product with structures
    ({"borrower_name": "Acme"}, "No borrower", ["E1", "E2"]),               # only part of a name
    ({"relationship_manager_name": "Jane"}, "No relationship manager", [77, 78]),
])
def test_anything_unclear_returns_choices_and_creates_nothing(los, changes, text, ids):
    result = crud_tools.create_loan_record(**{**GOOD, **changes})
    assert text in result["error"] and [c["id"] for c in result["choices"]] == ids
    assert los.created == []


@pytest.mark.parametrize("changes, text", [
    ({"loan_name": " "}, "loan_name"), ({"proposed_loan_amount": 0}, "above 0"), ({"application_date": "02/30/2026"}, "not a date"),
    ({"loan_structure": "Term"}, "no loan structures"), ({"loan_type": "Zzz"}, "Check the name"),
    ({"auth_token": ""}, "sign in"),
    ({"relationship_manager_name": ""}, "relationship_manager_name"),
])
def test_bad_input_is_a_clear_error(los, changes, text):
    assert text in crud_tools.create_loan_record(**{**GOOD, **changes})["error"]


def test_ids_settle_repeated_names(los):
    los.borrowers = [{"entityId": "E1", "fullName": "Acme Ltd"}, {"entityId": "E9", "fullName": "Acme Ltd"}]
    assert len(crud_tools.create_loan_record(**GOOD)["choices"]) == 2
    _confirmed(loan_type="3", loan_product="30", borrower_entity_id="E9")
    _confirmed(loan_product="Cattle", loan_structure="Term", borrower_entity_id="E9")
    first, second = (body["loans"][0] for body in los.created)
    assert (first["level1"], first["level2"], first["borrowers"][0]["entityId"]) == (3, 30, "E9")
    assert (second["level2"], second["level3"]) == (11, 100)


def test_never_claims_success_without_an_application_number(los):
    los.answer = {"loans": [{"applicationNumber": "XYZ2"}]}
    assert _confirmed()["applicationNumber"] == "XYZ2"
    los.answer = {"message": "ok"}
    assert "may not have been created" in _confirmed()["error"]


def test_failed_create_says_whether_it_may_have_saved(los):
    los.status = 400
    assert "Not valid data." in _confirmed()["error"]
    los.status = 502
    assert "HTTP 502" in _confirmed()["error"] and "may or may not" in _confirmed()["error"]
    los.down = True
    assert "ReadError" in _confirmed()["error"] and "may or may not" in _confirmed()["error"]


def test_loan_products_are_only_those_under_the_type(los):
    result = read_tools.get_loan_products("agriculture", auth_token="abc")
    assert [(p["loanProductId"], [x["loanStructure"] for x in p["loanStructures"]]) for p in result["loanProducts"]] == [
        (10, []), (11, ["Term", "Revolving"])]
    assert [c["id"] for c in read_tools.get_loan_products("SBA Loan", auth_token="abc")["choices"]] == [2, 3]


def test_search_borrowers_sends_the_ui_search_and_trims_rows(los):
    los.borrowers = [{**BORROWERS[0], "taxId": "secret"}, BORROWERS[1], {"entityId": "E5", "fullName": "Other"}]
    result = read_tools.search_borrowers(" acme ", limit=1, auth_token="abc")
    assert los.searched == {
        "sortModel": [{"sort": "asc", "colId": "fullName"}],
        "filterModel": {"fullName": {"filterType": "text", "type": "contains", "filter": "acme"}},
        "skip": 0, "take": 1000,
    }
    assert result["totalFound"] == 2  # "Other" does not match, even if LOS sends it
    assert [b["entityId"] for b in result["borrowers"]] == ["E1"] and "taxId" not in result["borrowers"][0]
    assert read_tools.search_borrowers("nobody", auth_token="abc") == {"totalFound": 0, "borrowers": []}
    assert "required" in read_tools.search_borrowers(" ", auth_token="abc")["error"]


def test_create_rejects_an_entity_id_that_is_not_that_borrower(los):
    assert "No borrower" in crud_tools.create_loan_record(**GOOD, borrower_entity_id="E404")["error"]
    assert los.created == []


def test_same_name_borrowers_come_with_details_to_tell_them_apart(los):
    # As LOS really answers for one name (seen 2026-12-17): same fullName, one without a phone.
    los.borrowers = [
        {"entityId": "E1", "fullName": "Acme Ltd", "statusName": "Active", "cityName": "Richmond", "phone": "1"},
        {"entityId": "E2", "fullName": "Acme Ltd", "statusName": "Prospect", "cityName": None, "phone": None}]
    for shown in (read_tools.search_borrowers("acme", auth_token="abc")["borrowers"],
                  crud_tools.create_loan_record(**GOOD)["choices"]):
        assert [b["statusName"] for b in shown] == ["Active", "Prospect"]


def test_search_relationship_managers(los):
    result = read_tools.search_relationship_managers("jane", auth_token="abc")
    assert los.searched == {"filterModel": {"fullName": {"filterType": "text", "type": "contains", "filter": "jane"}}}
    assert result == {"totalFound": 2, "relationshipManagers": [
        {"relationshipManagerId": 77, "fullName": "jane r"}, {"relationshipManagerId": 78, "fullName": "Jane Roe"}]}
    assert "required" in read_tools.search_relationship_managers("", auth_token="abc")["error"]


def test_same_name_managers_are_settled_by_id(los):
    los.users = [{"id": 77, "fullName": "Jane R"}, {"id": 79, "fullName": "Jane R"}]
    assert [c["id"] for c in crud_tools.create_loan_record(**GOOD)["choices"]] == [77, 79]
    _confirmed(relationship_manager_id="79")
    assert los.created[0]["loans"][0]["relationshipManager"] == 79


def test_missing_structure_names_the_allowed_ones(los):
    error = crud_tools.create_loan_record(**{**GOOD, "loan_product": "Cattle"})["error"]
    assert "Choose one of: Term (id 100), Revolving (id 101)." in error


def test_today_is_accepted_and_shown_as_a_date(los):
    preview = crud_tools.create_loan_record(**{**GOOD, "application_date": "Today"})["preview"]
    assert preview["applicationDate"] == datetime.now().strftime("%m/%d/%Y")
