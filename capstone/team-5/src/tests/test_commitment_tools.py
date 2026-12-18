"""Offline tests for the team-5 commitment tools - LOS is mocked, nothing real is read or written.

    pytest tests -q
"""

import sys
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import pytest

STARTER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STARTER / "mcp"))

import server  # noqa: E402,F401  (registers every tool)
from tools import crud_tools as crud  # noqa: E402
from tools import read_tools as read  # noqa: E402

TOKEN = "Bearer test-jwt"
NUMBER = "XYZ0000044968COMM"


@pytest.fixture(autouse=True)
def base_url(monkeypatch):
    monkeypatch.setenv("LOS_API_BASE_URL", "https://los.example/")


def resp(status=200, body=None):
    r = Mock(status_code=status, content=b"{}" if body is not None else b"")
    r.json.return_value = body
    return r


def routes(table: dict):
    """A fake httpx.get that answers by URL path suffix."""
    def fake_get(url, headers=None, timeout=None):
        assert headers == {"Authorization": "test-jwt"}, "bare JWT, Bearer stripped"
        assert timeout == read.TIMEOUT_SECONDS
        for suffix, response in table.items():
            if url.split("?")[0].endswith(suffix) or suffix in url:
                return response
        return resp(404)
    return fake_get


STRUCTURE = {
    f"/debtstructure/record/{NUMBER}": resp(200, {"data": {"debtStructureId": 77}}),
    "/debtstructure/77/debtclass": resp(200, {"data": [
        {"debtClassId": 5, "debtClassName": "First Out", "rank": 1, "loans": [{"applicationNumber": "XYZ1"}]},
    ]}),
    "/loanproducts/catalog": resp(200, {"data": [
        {"catalogType": crud.LIEN, "catalogId": 11, "catalogValue": "First Lien Secured"},
        {"catalogType": crud.LIEN, "catalogId": 12, "catalogValue": "Second Lien Secured"},
        {"catalogType": crud.PAYMENT, "catalogId": 21, "catalogValue": "Pro-rata by Outstanding"},
        {"catalogType": crud.RECOVERY, "catalogId": 31, "catalogValue": "Pro-rata by Outstanding"},
        {"catalogType": crud.SUBORDINATION, "catalogId": 41, "catalogValue": "Not Applicable"},
    ]}),
}


# ---------------------------------------------------------------- read tools

def test_get_commitment_returns_unwrapped_record_and_encodes_id():
    with patch.object(read.httpx, "get", side_effect=routes({f"/loan/commitment/{NUMBER}":
                                                              resp(200, {"data": {"commitmentName": "Harbor"}})})):
        assert read.get_commitment(NUMBER, TOKEN) == {"commitmentName": "Harbor"}
    with patch.object(read.httpx, "get", return_value=resp(200, {"x": 1})) as get:
        read.get_commitment("A/../B?x=1", TOKEN)
        assert get.call_args.args[0] == "https://los.example/loan/commitment/A%2F..%2FB%3Fx%3D1"


def test_get_commitment_empty_200_is_not_found():
    with patch.object(read.httpx, "get", return_value=resp(200, {})):
        assert read.get_commitment("NOPE123", TOKEN) == {"error": "Not found: NOPE123"}


@pytest.mark.parametrize("status, words", [(401, "sign in again"), (403, "No permission"), (503, "busy")])
def test_read_errors_are_model_friendly(status, words):
    with patch.object(read.httpx, "get", return_value=resp(status)):
        assert words in read.get_commitment(NUMBER, TOKEN)["error"]


def test_read_timeout_and_missing_input():
    with patch.object(read.httpx, "get", side_effect=httpx.ReadTimeout("slow")):
        assert "did not answer in time" in read.get_commitment(NUMBER, TOKEN)["error"]
    assert "required" in read.get_commitment("  ", TOKEN)["error"]
    assert "sign in" in read.get_commitment(NUMBER, "")["error"]


def test_get_commitment_loans_counts():
    loans = [{"applicationNumber": "XYZ1"}, {"applicationNumber": "XYZ2"}]
    with patch.object(read.httpx, "get", side_effect=routes({f"{NUMBER}/loans": resp(200, {"data": loans})})):
        out = read.get_commitment_loans(NUMBER, TOKEN)
    assert out == {"commitmentNumber": NUMBER, "count": 2, "loans": loans}


def test_get_commitment_loans_reads_the_real_los_shape():
    # Real /loans response (fake values): the commitment record with the loans inside "loans".
    body = {"commApplicationNumber": NUMBER, "commitmentName": "Demo", "loans": [
        {"loanRequestId": 1, "applicationNumber": "XYZ1", "loanName": "Term A", "proposedLoanAmount": 500000}]}
    with patch.object(read.httpx, "get", side_effect=routes({f"{NUMBER}/loans": resp(200, body)})):
        out = read.get_commitment_loans(NUMBER, TOKEN)
    assert out["count"] == 1 and out["loans"][0]["applicationNumber"] == "XYZ1"


def test_get_commitment_borrowers_reads_the_real_los_shape_and_drops_layout_data():
    # Real /borrowers response (fake values).
    body = {"borrowers": [{"entityId": "E1", "relationshipName": "Demo LLC", "isPrimary": True}],
            "guarantors": [{"entityId": "E2", "relationshipName": "J. Doe"}], "bsMetaData": [{"borrowerStructureId": 1}]}
    with patch.object(read.httpx, "get", side_effect=routes({f"{NUMBER}/borrowers": resp(200, body)})):
        out = read.get_commitment_borrowers(NUMBER, TOKEN)
    assert out["count"] == 2 and out["borrowers"][0]["relationshipName"] == "Demo LLC"
    assert out["guarantors"][0]["entityId"] == "E2" and "bsMetaData" not in out


def test_get_commitment_borrowers_counts_and_passes_errors():
    parties = [{"entityName": "Harbor Foods", "isPrimaryBorrower": True}]
    with patch.object(read.httpx, "get", side_effect=routes({f"{NUMBER}/borrowers": resp(200, parties)})):
        assert read.get_commitment_borrowers(NUMBER, TOKEN)["count"] == 1
    with patch.object(read.httpx, "get", return_value=resp(401)):
        assert "sign in again" in read.get_commitment_borrowers(NUMBER, TOKEN)["error"]


def test_debt_structure_with_and_without_classes():
    with patch.object(read.httpx, "get", side_effect=routes(STRUCTURE)):
        out = read.get_commitment_debt_structure(NUMBER, TOKEN)
    assert out["debtStructureId"] == 77 and out["debtClasses"][0]["debtClassName"] == "First Out"
    with patch.object(read.httpx, "get", return_value=resp(200, {"data": {}})):
        out = read.get_commitment_debt_structure(NUMBER, TOKEN)
    assert out["debtStructureId"] is None and "no debt structure" in out["message"]


# ---------------------------------------------------------------- update_commitment

def test_update_commitment_previews_then_writes_only_with_token():
    with patch.object(crud.httpx, "request") as write:
        first = crud.update_commitment(NUMBER, proposed_commitment_amount=3000000, auth_token=TOKEN)
        assert first["requiresConfirmation"] is True
        assert first["preview"]["changes"] == {"proposedCommitmentAmount": 3000000}
        write.assert_not_called()

        write.return_value = resp(200, {"ok": True})
        done = crud.update_commitment(NUMBER, proposed_commitment_amount=3000000,
                                      confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert done["status"] == "updated"
    method, url = write.call_args.args
    assert (method, url) == ("PUT", f"https://los.example/loan/commitment/{NUMBER}")
    assert write.call_args.kwargs["json"] == {"proposedCommitmentAmount": 3000000}
    assert write.call_args.kwargs["timeout"] == crud.WRITE_TIMEOUT_SECONDS == 90      # writes wait longer than reads


def test_update_commitment_changed_value_needs_new_confirmation():
    first = crud.update_commitment(NUMBER, commitment_name="Harbor", auth_token=TOKEN)
    with patch.object(crud.httpx, "request") as write:
        again = crud.update_commitment(NUMBER, commitment_name="Harbor Foods",
                                       confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert again["requiresConfirmation"] is True and "does not match" in again["instructions"]
    write.assert_not_called()


@pytest.mark.parametrize("kwargs, words", [
    ({}, "No change given"),
    ({"proposed_commitment_amount": -5}, "positive"),
    ({"expiry_date": "2026-01-31"}, "MM/DD/YYYY"),
    ({"currency": "DOLLARS"}, "3-letter"),
])
def test_update_commitment_validates_before_preview(kwargs, words):
    assert words in crud.update_commitment(NUMBER, auth_token=TOKEN, **kwargs)["error"]


def test_update_commitment_timeout_says_may_or_may_not_have_saved():
    first = crud.update_commitment(NUMBER, currency="usd", auth_token=TOKEN)
    assert first["preview"]["changes"] == {"currency": "USD"}
    with patch.object(crud.httpx, "request", side_effect=httpx.ReadTimeout("slow")):
        out = crud.update_commitment(NUMBER, currency="usd", confirmationToken=first["confirmationToken"],
                                     auth_token=TOKEN)
    assert "may or may not have been saved" in out["error"]


# ---------------------------------------------------------------- create_debt_class

CREATE = dict(commitment_number=NUMBER, class_name="Last Out", rank=2, default_lien_type="second lien",
              payment_sharing_basis="Pro-rata by Outstanding", recovery_sharing_basis="31")


def test_create_debt_class_resolves_catalog_names_then_writes_after_confirm():
    with patch.object(read.httpx, "get", side_effect=routes(STRUCTURE)), \
         patch.object(crud.httpx, "request", return_value=resp(201, {"data": {"debtClassId": 6}})) as write:
        first = crud.create_debt_class(**CREATE, auth_token=TOKEN)
        assert first["requiresConfirmation"] is True
        assert first["preview"]["default_lien_type"] == "Second Lien Secured"
        write.assert_not_called()

        done = crud.create_debt_class(**CREATE, confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert done["status"] == "created"
    method, url = write.call_args.args
    assert (method, url) == ("POST", "https://los.example/loanproducts/debtstructure/77/debtclass")
    assert write.call_args.kwargs["json"] == {
        "debt_class_name": "Last Out", "rank": 2, "default_lien_type": 12, "payment_sharing_basis": 21,
        "recovery_sharing_basis": 31, "subordination_rule": None, "notes": None,
    }


def test_create_debt_class_unknown_or_ambiguous_catalog_lists_choices():
    with patch.object(read.httpx, "get", side_effect=routes(STRUCTURE)):
        unknown = crud.create_debt_class(**{**CREATE, "default_lien_type": "Unsecured"}, auth_token=TOKEN)
        ambiguous = crud.create_debt_class(**{**CREATE, "default_lien_type": "Lien"}, auth_token=TOKEN)
    assert "not a known value" in unknown["error"] and "First Lien Secured" in unknown["error"]
    assert "more than one value" in ambiguous["error"]


def test_create_debt_class_warns_on_duplicate_rank_and_refuses_without_structure():
    with patch.object(read.httpx, "get", side_effect=routes(STRUCTURE)):
        first = crud.create_debt_class(**{**CREATE, "rank": 1}, auth_token=TOKEN)
    assert "pari passu" in first["preview"]["note"]
    with patch.object(read.httpx, "get", return_value=resp(200, {"data": {}})):
        out = crud.create_debt_class(**CREATE, auth_token=TOKEN)
    assert "no debt structure" in out["error"]
    assert "positive whole number" in crud.create_debt_class(**{**CREATE, "rank": 0}, auth_token=TOKEN)["error"]


# ---------------------------------------------------------------- delete_debt_class

def test_delete_debt_class_warns_about_linked_loans_and_deletes_after_confirm():
    with patch.object(read.httpx, "get", side_effect=routes(STRUCTURE)), \
         patch.object(crud.httpx, "request", return_value=resp(204)) as write:
        first = crud.delete_debt_class(NUMBER, "5", auth_token=TOKEN)
        assert "1 loan(s)" in first["preview"]["warning"]
        write.assert_not_called()
        done = crud.delete_debt_class(NUMBER, "5", confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert done["status"] == "deleted"
    assert write.call_args.args == ("DELETE", "https://los.example/loanproducts/debtstructure/77/debtclass/5")


def test_delete_debt_class_unknown_id_never_previews():
    with patch.object(read.httpx, "get", side_effect=routes(STRUCTURE)):
        out = crud.delete_debt_class(NUMBER, "999", auth_token=TOKEN)
    assert "Not found" in out["error"] and "requiresConfirmation" not in out


def test_write_401_is_model_friendly():
    first = crud.update_commitment(NUMBER, commitment_name="Harbor", auth_token=TOKEN)
    with patch.object(crud.httpx, "request", return_value=resp(401)):
        out = crud.update_commitment(NUMBER, commitment_name="Harbor",
                                     confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert "sign in again" in out["error"]


def test_eval_presets_cover_reads_and_both_write_scenarios():
    import json
    presets = json.loads((STARTER / "eval_configs" / "commitment_agent.json").read_text())["presets"]
    enabled = [p for p in presets if p["enabled"]]
    assert len(enabled) >= 5
    writes = [p for p in enabled if "turns" in p]
    assert len(writes) >= 2, "need confirm and change-before-confirm write scenarios"
    assert any("change" in p["name"] for p in writes)
    assert all(p.get("expected") or all(t.get("expected") for t in p.get("turns", [])) for p in presets)


def test_eval_scoring_proves_each_check():
    sys.path.insert(0, str(STARTER))
    import run_evals as ev

    turn = {"tools": ["update_commitment"], "statuses": {"update_commitment": ["preview"]},
            "text": "Here is the preview for XYZ1", "errors": []}
    checks = {"tools_called": ["update_commitment"], "tools_not_called": ["delete_debt_class"],
              "tool_status": {"update_commitment": "updated"}, "text_any": ["<C>"]}
    results = dict(ev.score(checks, turn, "local", {"C": "XYZ1"}))
    assert results["calls update_commitment"] == "PASS"
    assert results["does not call delete_debt_class"] == "PASS"
    assert results["update_commitment -> updated"] == "FAIL"           # it was only a preview
    assert results["answer mentions one of ['xyz1']"] == "PASS"
    assert dict(ev.score({"no_tools": True}, turn, "local", {}))["no tool call"] == "FAIL"
    assert dict(ev.score({"no_tools": True}, turn, "deployed", {}))["no tool call"] == "n/a"


# ---------------------------------------------------------------- create_commitment

NEW = dict(commitment_name="devtest", proposed_commitment_amount=1000, borrower_entity_id="xyz0096241c",
           relationship_manager_id=809, application_date="12/01/2026")


def test_create_commitment_previews_then_posts_the_ui_body_and_hides_the_internal_id():
    with patch.object(crud.httpx, "request") as write:
        first = crud.create_commitment(**NEW, auth_token=TOKEN)
        assert first["requiresConfirmation"] is True
        assert first["preview"]["primaryBorrowerEntityId"] == "XYZ0096241C"
        write.assert_not_called()

        write.return_value = resp(201, {"commitmentId": "1045080", "commitmentNumber": "XYZ0000045076COMM", "loans": []})
        done = crud.create_commitment(**NEW, confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert done == {"status": "created", "commitmentNumber": "XYZ0000045076COMM"}      # no commitmentId
    method, url = write.call_args.args
    assert (method, url) == ("POST", "https://los.example/loan/v2/loanrequests?iscommitment=true")
    assert write.call_args.kwargs["json"] == {           # the body the LOS UI sends
        "applicationDate": "12/01/2026, 05:30:00.000 AM",
        "borrowers": [{"entityId": "XYZ0096241C", "isPrimary": True}],
        "commConversionRate": 1, "commitmentName": "devtest", "currency": "USD", "isDebtStructure": False,
        "loans": [], "proposedCommitmentAmount": 1000, "relationshipManager": 809,
    }


def test_create_commitment_changed_value_needs_new_confirmation():
    first = crud.create_commitment(**NEW, auth_token=TOKEN)
    with patch.object(crud.httpx, "request") as write:
        again = crud.create_commitment(**{**NEW, "proposed_commitment_amount": 2000},
                                       confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert again["requiresConfirmation"] is True and "does not match" in again["instructions"]
    write.assert_not_called()


@pytest.mark.parametrize("change, words", [
    ({"commitment_name": " "}, "commitment_name is required"),
    ({"commitment_name": "x" * 101}, "at most 100 characters"),
    ({"proposed_commitment_amount": 0}, "positive"),
    ({"borrower_entity_id": "Acme Farms"}, "entity ID"),
    ({"borrower_entity_id": "XYZ0000045076COMM"}, "entity ID"),
    ({"relationship_manager_id": 0}, "user ID"),
    ({"application_date": "2026-12-01"}, "MM/DD/YYYY"),
    ({"currency": "EUR"}, "Only USD"),
])
def test_create_commitment_validates_before_preview(change, words):
    assert words in crud.create_commitment(**{**NEW, **change}, auth_token=TOKEN)["error"]


def test_create_commitment_201_without_a_number_is_reported():
    first = crud.create_commitment(**NEW, auth_token=TOKEN)
    with patch.object(crud.httpx, "request", return_value=resp(201, {})):
        out = crud.create_commitment(**NEW, confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert "no commitment number" in out["error"]
