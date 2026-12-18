"""One test per covenant tool. LOS is mocked - no network, no token, no writes.

    pytest tests -q
"""

import sys
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mcp"))

import server  # noqa: E402,F401  (registers every tool)
from tools import crud_tools, read_tools  # noqa: E402

TOKEN = "Bearer test-token"


def ok(json_body, status=200):
    return Mock(status_code=status, json=Mock(return_value=json_body))


def test_get_covenant_trims_fields_and_sends_bare_token():
    record = {"covenantId": "1027501", "covenantName": "Non-fin", "entityId": "XYZ0119427C", "secretField": "x"}
    with patch.object(read_tools.httpx, "get", return_value=ok(record)) as get:
        out = read_tools.get_covenant("1027501", auth_token=TOKEN)
    assert out == {"covenantId": "1027501", "covenantName": "Non-fin", "entityId": "XYZ0119427C"}
    assert get.call_args.kwargs["headers"]["Authorization"] == "test-token"   # LOS wants the bare JWT
    assert get.call_args.args[0].endswith("/covenant/covenants/1027501")


def test_get_covenant_empty_list_is_not_found():
    with patch.object(read_tools.httpx, "get", return_value=ok([])):
        assert read_tools.get_covenant("NOPE123", auth_token=TOKEN) == {"error": "Not found: NOPE123"}


def test_list_covenants_for_entity_counts_rows():
    rows = [{"covenantId": "1", "covenantName": "Cash"}, {"covenantId": "2", "covenantName": "Non-fin"}]
    with patch.object(read_tools.httpx, "get", return_value=ok(rows)) as get:
        out = read_tools.list_covenants_for_entity("XYZ0119427C", auth_token=TOKEN)
    assert out["count"] == 2 and out["covenants"][0]["covenantName"] == "Cash"
    assert get.call_args.kwargs["params"] == {"entityId": "XYZ0119427C"}


def test_get_covenant_comments_rejects_unique_id_without_calling_los():
    with patch.object(read_tools.httpx, "get") as get:
        out = read_tools.get_covenant_comments("XYZ1027501COV", auth_token=TOKEN)
    assert "numeric" in out["error"] and not get.called


def test_get_covenant_comments_skips_soft_deleted():
    body = {"comments": [{"commentId": "1", "comment": "ok"}, {"commentId": "2", "isSoftDelete": True}]}
    with patch.object(read_tools.httpx, "get", return_value=ok(body)):
        out = read_tools.get_covenant_comments("1027501", auth_token=TOKEN)
    assert out["count"] == 1 and out["comments"][0]["commentId"] == "1"


def test_get_covenant_catalog_types_and_values():
    rows = [{"catalogType": "covenant_frequency", "catalogId": "1000000", "catalogValue": "Weekly", "isActive": True},
            {"catalogType": "rule_type", "catalogId": "1000015", "catalogValue": "Range", "isActive": True}]
    with patch.object(read_tools.httpx, "get", return_value=ok(rows)):
        assert read_tools.get_covenant_catalog(auth_token=TOKEN) == {"catalog_types": {"covenant_frequency": 1, "rule_type": 1}}
        freq = read_tools.get_covenant_catalog("covenant_frequency", auth_token=TOKEN)
        assert freq["count"] == 1 and freq["values"][0]["catalogValue"] == "Weekly"
        assert "Not found" in read_tools.get_covenant_catalog("nope", auth_token=TOKEN)["error"]


def test_read_timeout_is_a_clear_error():
    with patch.object(read_tools.httpx, "get", side_effect=read_tools.httpx.TimeoutException("slow")):
        assert "did not answer" in read_tools.get_covenant("1027501", auth_token=TOKEN)["error"]


CREATE = dict(entity_id="XYZ0119427C", covenant_name="Bootcamp test", evaluation_frequency_id="1000001",
              evaluation_date="12/31/2026", as_of_date="12/17/2026", rule_type_id="1000015",
              minimum_value="1", maximum_value="5", custom_value="test")


def test_create_covenant_first_call_is_preview_and_never_posts():
    with patch.object(crud_tools.httpx, "post") as post:
        out = crud_tools.create_covenant(**CREATE, auth_token=TOKEN)
    assert out["requiresConfirmation"] is True and out["preview"]["covenant_name"] == "Bootcamp test"
    assert not post.called


def test_create_covenant_posts_only_with_matching_token():
    first = crud_tools.create_covenant(**CREATE, auth_token=TOKEN)
    with patch.object(crud_tools.httpx, "post", return_value=ok([{"covenantId": "999"}], 201)) as post:
        out = crud_tools.create_covenant(**CREATE, confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert post.call_count == 1 and out == [{"covenantId": "999"}]
    body = post.call_args.kwargs["json"]
    assert body["covenantType"] == "Non-Financial" and body["entityList"] == [{"entityId": "XYZ0119427C"}]
    assert body["rules"][0]["ruleType"] == "1000015"


def test_create_covenant_changed_args_need_new_confirmation():
    first = crud_tools.create_covenant(**CREATE, auth_token=TOKEN)
    changed = {**CREATE, "covenant_name": "Changed name"}
    with patch.object(crud_tools.httpx, "post") as post:
        out = crud_tools.create_covenant(**changed, confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert out["requiresConfirmation"] is True and not post.called


def test_create_covenant_missing_values_are_asked_for():
    out = crud_tools.create_covenant(entity_id="XYZ0119427C", covenant_name="", evaluation_frequency_id="",
                                     evaluation_date="", as_of_date="", rule_type_id="", auth_token=TOKEN)
    assert "Missing required values" in out["error"]


def test_create_covenant_timeout_says_may_or_may_not_have_saved():
    first = crud_tools.create_covenant(**CREATE, auth_token=TOKEN)
    with patch.object(crud_tools.httpx, "post", side_effect=crud_tools.httpx.TimeoutException("slow")):
        out = crud_tools.create_covenant(**CREATE, confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert "may or may not have been saved" in out["error"]


RECORD = {
    "covenantId": "1027501", "covenantName": "Non-fin", "entityId": "XYZ0119427C", "relationshipName": "Comm 108740",
    "nextEvaluationDate": "2026-12-21T00:00:00.000Z", "asOfDate": "2026-11-09T00:00:00.000Z", "frequencyId": "1000001",
    "frequencyValue": "Bi-Weekly", "covenantDescription": "old desc", "covenantNotes": None,
    "rules": [{"covenantRuleId": "55", "ruleTypeId": "1000015", "ruleType": "Range", "minimumValue": "1",
               "maximumValue": "5", "isMinValueInclusive": True, "isDeleted": False},
              {"covenantRuleId": "56", "ruleTypeId": "1000016", "isDeleted": True}],
}


def test_update_covenant_first_call_is_preview_and_never_puts():
    with patch.object(read_tools.httpx, "get", return_value=ok(RECORD)), patch.object(crud_tools.httpx, "put") as put:
        out = crud_tools.update_covenant("1027501", description="new desc", auth_token=TOKEN)
    assert out["requiresConfirmation"] is True and not put.called
    assert out["preview"]["changes"]["covenantDescription"] == {"current": "old desc", "new": "new desc"}


def test_update_covenant_keeps_live_rules_and_schedule():
    with patch.object(read_tools.httpx, "get", return_value=ok(RECORD)):
        first = crud_tools.update_covenant("1027501", description="new desc", auth_token=TOKEN)
    with patch.object(read_tools.httpx, "get", return_value=ok(RECORD)), \
         patch.object(crud_tools.httpx, "put", return_value=Mock(status_code=200)) as put:
        out = crud_tools.update_covenant("1027501", description="new desc",
                                         confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert out == {"status": "updated", "covenantId": "1027501"}
    body = put.call_args.kwargs["json"]
    assert body["covenantDescription"] == "new desc"
    assert [r["covenantRuleId"] for r in body["rules"]] == ["55"]          # live rule kept, deleted one not resent
    assert body["evaluationDate"] == "12/21/2026" and body["asOfDate"] == "11/09/2026"   # schedule not rewound
    assert body["evaluationFrequency"] == "1000001" and body["associatedLoanList"] == []


def test_update_covenant_changed_value_needs_new_confirmation():
    with patch.object(read_tools.httpx, "get", return_value=ok(RECORD)):
        first = crud_tools.update_covenant("1027501", description="new desc", auth_token=TOKEN)
    with patch.object(read_tools.httpx, "get", return_value=ok(RECORD)), patch.object(crud_tools.httpx, "put") as put:
        out = crud_tools.update_covenant("1027501", description="other desc",
                                         confirmationToken=first["confirmationToken"], auth_token=TOKEN)
    assert out["requiresConfirmation"] is True and not put.called


def test_update_covenant_needs_a_change_and_valid_dates():
    assert "at least one field" in crud_tools.update_covenant("1027501", auth_token=TOKEN)["error"]
    assert "MM/DD/YYYY" in crud_tools.update_covenant("1027501", next_evaluation_date="soon", auth_token=TOKEN)["error"]


def test_update_covenant_unknown_id_is_not_found():
    with patch.object(read_tools.httpx, "get", return_value=ok([])):
        assert crud_tools.update_covenant("NOPE123", notes="x", auth_token=TOKEN) == {"error": "Not found: NOPE123"}
