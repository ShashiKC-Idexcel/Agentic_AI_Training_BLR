"""One test group per tool - LOS is faked at the httpx level, so no network and no real token.

    pytest tests -q

FakeLOS answers only the exact URLs a test registers. Any other call fails the test with the URL it tried,
so a wrong path (e.g. a doubled /relationship prefix) shows up as "unexpected LOS call: GET <url>".
Write tools are checked for the confirmation gate: the first call must write nothing.
"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import quote

import httpx
import pytest

CAPSTONE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CAPSTONE / "mcp"))

import server  # noqa: E402,F401  (registers every tool)
from mcp_instance import mcp  # noqa: E402
from tools import crud_tools, read_tools, relationship_note_crud  # noqa: E402
from tools.crud_tools import CreateRelationshipParams, UpdateRelationshipParams  # noqa: E402
from tools.relationship_payload import build_commercial_create_body, build_individual_create_body  # noqa: E402

BASE = "https://los.example"
API = f"{BASE}/relationship"  # LOS_API_BASE_URL + the relationship service prefix, added once
TOKEN = "Bearer test-jwt"
SENT_HEADERS = {"Authorization": "test-jwt"}  # "Bearer " is stripped before the call

REL_ID = "XYZ0000001C"
NOTE_ID = "1000041"
REL_URL = f"{API}/relationships/{REL_ID}"
NOTES_URL = f"{API}/relationships/{REL_ID}/requests/notes"
SEARCH_URL = f"{API}/entity/api/entity/v4/nonliaisonsentities"
LOOKUP_URL = f"{API}/entity/api/entity/v2/lookup/configType"
PROFILES = [{"config_id": 1300003, "config_value": "Customer"}, {"config_id": 1300004, "config_value": "Borrower"}]
NOTE_TYPES = [{"config_id": 81, "config_value": "General"}, {"config_id": 82, "config_value": "Internal"}]


# ------------------------------------------------------------------------------------------------
# Fake LOS
# ------------------------------------------------------------------------------------------------
class FakeLOS:
    """Answers registered (method, url) pairs in order; records every call."""

    def __init__(self):
        self.routes = {}
        self.calls = []

    def on(self, method, url, status=200, body=None):
        self.routes.setdefault((method, url), []).append((status, body))
        return self

    def request(self, method, url, json=None, headers=None, timeout=None, **_):
        self.calls.append(SimpleNamespace(method=method, url=url, json=json, headers=headers, timeout=timeout))
        answers = self.routes.get((method, url))
        if not answers:
            raise AssertionError(f"unexpected LOS call: {method} {url}")
        status, body = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(status, Exception):
            raise status
        response = Mock(status_code=status, text="", content=b"" if body is None else b"{}")
        response.json = Mock(return_value=body) if body is not None else Mock(side_effect=ValueError("no body"))
        return response

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, json=None, **kwargs):
        return self.request("POST", url, json=json, **kwargs)

    def writes(self):
        return [c for c in self.calls if c.method != "GET"]


@pytest.fixture
def los(monkeypatch):
    monkeypatch.setenv("LOS_API_BASE_URL", BASE + "/")  # the trailing slash must be stripped
    fake = FakeLOS()
    monkeypatch.setattr(httpx, "request", fake.request)
    monkeypatch.setattr(httpx, "get", fake.get)
    monkeypatch.setattr(httpx, "post", fake.post)
    return fake


def confirm(first_result: dict) -> str:
    """The first call of a write tool must be a preview; return its token for the confirm call."""
    assert first_result["requiresConfirmation"] is True, first_result
    assert "Nothing has been saved" in first_result["instructions"]
    return first_result["confirmationToken"]


# ------------------------------------------------------------------------------------------------
# Every write tool goes through the gate
# ------------------------------------------------------------------------------------------------
WRITE_TOOLS = {"create_relationship", "update_relationship", "create_relationship_note",
               "update_relationship_note", "delete_relationship_note"}


def test_write_tools_registered_and_take_a_confirmation_token():
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert WRITE_TOOLS <= set(tools)
    for name in WRITE_TOOLS:
        props = tools[name].inputSchema["properties"]
        # session_id / request_id must be declared, or FastMCP drops them and the gate can't bind to the turn
        for arg in ("confirmationToken", "auth_token", "session_id", "request_id"):
            assert arg in props, f"{name} does not declare {arg}"


# ------------------------------------------------------------------------------------------------
# The turn-bound gate (deployed path: AuthTokenHook injects session_id + one request_id per user message)
# ------------------------------------------------------------------------------------------------
ARGS = {"name": "Acme Farms"}


def _gate(token="", session_id="S-1", request_id="turn-1", args=ARGS):
    return crud_tools.confirmation_gate("create_relationship", args, token, preview=args, action_text="create it",
                                        session_id=session_id, request_id=request_id)


def test_gate_rejects_a_token_in_the_same_turn_that_issued_it():
    token = confirm(_gate(request_id="turn-1"))
    # the model tries to confirm on the user's behalf, before the user has replied
    again = _gate(token, request_id="turn-1")
    assert again["requiresConfirmation"] is True
    assert "before the user" in again["instructions"]


def test_gate_accepts_the_token_on_a_later_turn():
    token = confirm(_gate(request_id="turn-1"))
    assert _gate(token, request_id="turn-2") is None


def test_gate_rejects_a_token_from_another_conversation():
    token = confirm(_gate(session_id="S-1", request_id="turn-1"))
    assert _gate(token, session_id="S-2", request_id="turn-2")["requiresConfirmation"] is True


def test_gate_rejects_a_token_for_changed_details_on_a_later_turn():
    token = confirm(_gate(request_id="turn-1"))
    assert _gate(token, request_id="turn-2", args={"name": "Acme Farms Ltd"})["requiresConfirmation"] is True


@pytest.mark.parametrize("forged", ["", "abc", ".deadbeefdeadbeef", "123456789abc.deadbeefdeadbeef"])
def test_gate_rejects_made_up_tokens(forged):
    assert _gate(forged, request_id="turn-2")["requiresConfirmation"] is True


def test_gate_rejects_a_turnless_token_on_the_agent_path():
    # a token issued without a turn (e.g. local Inspector) must not confirm a write on the deployed agent
    token = confirm(_gate(session_id="S-1", request_id=""))
    assert _gate(token, session_id="S-1", request_id="turn-2")["requiresConfirmation"] is True


def test_write_tool_end_to_end_needs_a_second_turn(los):
    los.on("DELETE", f"{NOTES_URL}/{NOTE_ID}", body={"message": "Note successfully deleted."})
    first = relationship_note_crud.delete_relationship_note(REL_ID, NOTE_ID, auth_token=TOKEN,
                                                            session_id="S-1", request_id="turn-1")
    token = confirm(first)
    same_turn = relationship_note_crud.delete_relationship_note(REL_ID, NOTE_ID, confirmationToken=token,
                                                                auth_token=TOKEN, session_id="S-1",
                                                                request_id="turn-1")
    assert same_turn["requiresConfirmation"] is True
    assert los.calls == []  # nothing deleted in the issuing turn
    done = relationship_note_crud.delete_relationship_note(REL_ID, NOTE_ID, confirmationToken=token,
                                                           auth_token=TOKEN, session_id="S-1",
                                                           request_id="turn-2")
    assert done["success"] is True
    assert [c.method for c in los.calls] == ["DELETE"]


# ------------------------------------------------------------------------------------------------
# token_check
# ------------------------------------------------------------------------------------------------
def test_token_check_reports_without_returning_the_token():
    result = read_tools.token_check(auth_token=TOKEN)
    assert result == {"token_received": True, "token_length": len("test-jwt")}
    assert "test-jwt" not in str(result)


def test_token_check_without_token():
    assert read_tools.token_check(auth_token="") == {"token_received": False, "token_length": 0}


# ------------------------------------------------------------------------------------------------
# get_relationship_notes
# ------------------------------------------------------------------------------------------------
def test_notes_calls_the_right_url_with_the_bare_token(los):
    los.on("GET", NOTES_URL, body=[{"relationshipNoteId": NOTE_ID, "title": "Call", "notes": "<p>hi</p>",
                                    "notesType": "81", "notesTypeValue": "General"}])
    result = read_tools.get_relationship_notes(REL_ID, auth_token=TOKEN)
    assert result["count"] == 1
    assert result["notes"][0]["relationshipNoteId"] == NOTE_ID
    assert result["notes"][0]["notesTruncated"] is False
    assert los.calls[0].headers == SENT_HEADERS
    assert los.calls[0].timeout == read_tools.TIMEOUT_SECONDS


def test_notes_long_text_is_cut(los):
    los.on("GET", NOTES_URL, body={"data": [{"relationshipNoteId": NOTE_ID, "notes": "x" * 2000}]})
    note = read_tools.get_relationship_notes(REL_ID, auth_token=TOKEN)["notes"][0]
    assert len(note["notes"]) == read_tools.MAX_NOTE_CHARS
    assert note["notesTruncated"] is True


def test_notes_requires_a_relationship_id(los):
    assert "required" in read_tools.get_relationship_notes("", auth_token=TOKEN)["error"]
    assert los.calls == []


def test_notes_without_token_does_not_call_los(los):
    assert "sign in" in read_tools.get_relationship_notes(REL_ID, auth_token="")["error"]
    assert los.calls == []


@pytest.mark.parametrize("status, expected", [(401, "sign in again"), (403, "No permission"),
                                              (404, f"Not found: {REL_ID}"), (500, "busy or unavailable")])
def test_notes_maps_los_errors(los, status, expected):
    los.on("GET", NOTES_URL, status=status)
    assert expected in read_tools.get_relationship_notes(REL_ID, auth_token=TOKEN)["error"]


def test_notes_timeout(los):
    los.on("GET", NOTES_URL, status=httpx.ReadTimeout("slow"))
    assert "did not answer in time" in read_tools.get_relationship_notes(REL_ID, auth_token=TOKEN)["error"]


# ------------------------------------------------------------------------------------------------
# get_relationship
# ------------------------------------------------------------------------------------------------
def test_get_relationship_commercial(los):
    los.on("GET", REL_URL, body={
        "entityId": REL_ID, "businessName": "Acme Farms",
        "entityTypeConfig": {"configCode": "COMMERCIAL", "configValue": "Commercial"},
        "entityStatus": {"configValue": "Active"}, "status": True,
        "entityProfiles": [{"profileId": {"configValue": "Customer"}},
                           {"profileId": {"configValue": "Borrower"}, "isDeleted": True}],
        "businessEmail": "ops@acme.example", "customFields": [{"big": "payload"}],
    })
    result = read_tools.get_relationship(REL_ID, auth_token=TOKEN)
    assert result["name"] == "Acme Farms"
    assert result["profiles"] == ["Customer"]  # deleted profiles are left out
    assert result["email"] == "ops@acme.example"
    assert "customFields" not in result  # only the fields a user asks about


def test_get_relationship_individual_name(los):
    los.on("GET", REL_URL, body={"entityId": REL_ID, "firstName": "Jane", "lastName": "Doe",
                                 "entityTypeConfig": {"configCode": "INDIVIDUAL"}, "emailAddress": "jane@x.example"})
    result = read_tools.get_relationship(REL_ID, auth_token=TOKEN)
    assert result["name"] == "Jane Doe"
    assert result["email"] == "jane@x.example"


def test_get_relationship_passes_errors_through(los):
    los.on("GET", REL_URL, status=404)
    assert read_tools.get_relationship(REL_ID, auth_token=TOKEN) == {"error": f"Not found: {REL_ID}"}


# ------------------------------------------------------------------------------------------------
# search_relationships
# ------------------------------------------------------------------------------------------------
def test_search_sends_filters_and_maps_rows(los):
    los.on("POST", SEARCH_URL, body={"data": [{"entityId": REL_ID, "fullName": "Acme Farms",
                                               "entityType": "commercial", "statusName": "Active"}]})
    result = read_tools.search_relationships(name="acme", relationship_type="Commercial", limit=5,
                                             auth_token=TOKEN)
    assert result == {"count": 1, "relationships": [
        {"relationshipId": REL_ID, "name": "Acme Farms", "type": "Commercial", "status": "Active",
         "profiles": None, "relationshipManager": None, "createdAt": None}]}
    body = los.calls[0].json
    assert body["filterModel"]["fullName"]["filter"] == "acme"
    assert body["filterModel"]["entityType"]["filter"] == "com"
    assert (body["startRow"], body["endRow"], body["take"]) == (0, 5, 5)


@pytest.mark.parametrize("asked, sent", [(0, 25), (500, 100), (-3, 1)])
def test_search_limit_is_kept_between_1_and_100(los, asked, sent):
    los.on("POST", SEARCH_URL, body={"data": []})
    read_tools.search_relationships(limit=asked, auth_token=TOKEN)
    assert los.calls[0].json["take"] == sent


def test_search_without_token_does_not_call_los(los):
    assert "sign in" in read_tools.search_relationships(name="acme", auth_token="")["error"]
    assert los.calls == []


# ------------------------------------------------------------------------------------------------
# list_relationship_profiles
# ------------------------------------------------------------------------------------------------
def test_profiles_accepts_both_lookup_shapes(los):
    los.on("GET", f"{LOOKUP_URL}/relationship_profile", body=PROFILES)
    assert read_tools.list_relationship_profiles(auth_token=TOKEN) == {"profiles": ["Customer", "Borrower"]}

    los.routes.clear()
    los.on("GET", f"{LOOKUP_URL}/relationship_profile", body={"data": [{"configId": 1, "configValue": "Guarantor"}]})
    assert read_tools.list_relationship_profiles(auth_token=TOKEN) == {"profiles": ["Guarantor"]}


# ------------------------------------------------------------------------------------------------
# _send (shared by every write tool)
# ------------------------------------------------------------------------------------------------
def test_send_without_token(los):
    assert "sign in" in crud_tools._send("POST", "/x", "", body={})["error"]
    assert los.calls == []


def test_send_write_timeout_says_it_may_have_saved(los):
    los.on("POST", f"{API}/x", status=httpx.ReadTimeout("slow"))
    assert "may or may not have been saved" in crud_tools._send("POST", "/x", TOKEN, body={})["error"]


def test_send_read_timeout_is_a_plain_retry(los):
    los.on("GET", f"{API}/x", status=httpx.ReadTimeout("slow"))
    assert crud_tools._send("GET", "/x", TOKEN)["error"] == "LOS did not answer in time - try again shortly."


def test_send_passes_los_validation_reason_on(los):
    los.on("POST", f"{API}/x", status=409, body={"message": "Relationship name already exists"})
    assert crud_tools._send("POST", "/x", TOKEN, body={}) == {
        "error": "LOS rejected the request: Relationship name already exists"}


def test_send_empty_success_body_is_ok(los):
    los.on("PUT", f"{API}/x", status=200, body=None)
    assert crud_tools._send("PUT", "/x", TOKEN, body={}) == {}


# ------------------------------------------------------------------------------------------------
# create_relationship
# ------------------------------------------------------------------------------------------------
def _ready_for_create(los, name, rel_type="commercial", created=None):
    los.on("GET", f"{API}/relationships/nameSearch?relationshipName={quote(name)}", body={"data": []})
    los.on("GET", f"{LOOKUP_URL}/relationship_profile", body=PROFILES)
    los.on("POST", f"{API}/relationships?relationshipType={rel_type}", body=created or {"entityId": "XYZ9999999C"})


def test_create_commercial_previews_then_creates(los):
    _ready_for_create(los, "Acme Farms")
    params = CreateRelationshipParams(business_name="Acme Farms")

    first = crud_tools.create_relationship(params, auth_token=TOKEN)
    assert first["preview"] == {"relationshipType": "Commercial", "name": "Acme Farms", "profile": "Customer"}
    assert los.writes() == []  # the gate: nothing written on the first call

    done = crud_tools.create_relationship(params, confirmationToken=confirm(first), auth_token=TOKEN)
    assert done["success"] is True and done["entityId"] == "XYZ9999999C"
    [post] = los.writes()
    assert post.json == build_commercial_create_body("Acme Farms", 1300003)


def test_create_individual_uses_first_and_last_name(los):
    _ready_for_create(los, "Jane Doe", rel_type="individual")
    params = CreateRelationshipParams(relationship_type="individual", first_name="Jane", last_name="Doe",
                                      profile="Borrower")
    token = confirm(crud_tools.create_relationship(params, auth_token=TOKEN))
    crud_tools.create_relationship(params, confirmationToken=token, auth_token=TOKEN)
    [post] = los.writes()
    assert post.json == build_individual_create_body("Jane", "Doe", 1300004)


@pytest.mark.parametrize("params, missing", [
    (CreateRelationshipParams(), "business_name"),
    (CreateRelationshipParams(business_name="   "), "business_name"),
    (CreateRelationshipParams(relationship_type="individual", first_name="Jane"), "first_name and last_name"),
])
def test_create_asks_for_missing_names(los, params, missing):
    assert missing in crud_tools.create_relationship(params, auth_token=TOKEN)["error"]
    assert los.calls == []


def test_create_stops_on_a_duplicate_name(los):
    los.on("GET", f"{API}/relationships/nameSearch?relationshipName={quote('Acme Farms')}",
           body={"data": [{"entityId": REL_ID}]})
    result = crud_tools.create_relationship(CreateRelationshipParams(business_name="Acme Farms"), auth_token=TOKEN)
    assert "already exists" in result["error"]
    assert los.writes() == []


def test_create_unknown_profile_lists_valid_ones(los):
    _ready_for_create(los, "Acme Farms")
    result = crud_tools.create_relationship(CreateRelationshipParams(business_name="Acme Farms", profile="Vendor"),
                                            auth_token=TOKEN)
    assert result["validProfiles"] == ["Customer", "Borrower"]
    assert los.writes() == []


def test_create_token_for_other_details_is_rejected(los):
    _ready_for_create(los, "Acme Farms")
    _ready_for_create(los, "Acme Farms Ltd")
    token = confirm(crud_tools.create_relationship(CreateRelationshipParams(business_name="Acme Farms"),
                                                   auth_token=TOKEN))
    changed = crud_tools.create_relationship(CreateRelationshipParams(business_name="Acme Farms Ltd"),
                                             confirmationToken=token, auth_token=TOKEN)
    assert changed["requiresConfirmation"] is True
    assert "not valid for these details" in changed["instructions"]
    assert los.writes() == []


# ------------------------------------------------------------------------------------------------
# update_relationship
# ------------------------------------------------------------------------------------------------
CURRENT = {"entityId": REL_ID, "businessName": "Old Name", "status": True, "city": "Austin",
           "entityProfiles": [{"entityProfileId": 7, "profileId": {"configId": 1300003}}]}


def test_update_previews_then_puts_and_reads_back(los):
    saved = {**CURRENT, "businessName": "New Name"}
    los.on("GET", REL_URL, body=CURRENT).on("GET", REL_URL, body=CURRENT).on("GET", REL_URL, body=saved)
    los.on("PUT", REL_URL, body=None)
    params = UpdateRelationshipParams(relationship_id=REL_ID, business_name="New Name")

    first = crud_tools.update_relationship(params, auth_token=TOKEN)
    assert first["preview"]["changes"] == {"businessName": "New Name"}
    assert first["preview"]["currentBusinessName"] == "Old Name"
    assert los.writes() == []

    done = crud_tools.update_relationship(params, confirmationToken=confirm(first), auth_token=TOKEN)
    assert done["success"] is True
    [put] = los.writes()
    assert put.json["businessName"] == "New Name"
    assert put.json["city"] == "Austin"  # untouched fields are sent back, not blanked


def test_update_reports_a_change_that_did_not_save(los):
    los.on("GET", REL_URL, body=CURRENT)  # the read-back still shows the old name
    los.on("PUT", REL_URL, body=None)
    params = UpdateRelationshipParams(relationship_id=REL_ID, business_name="New Name")
    token = confirm(crud_tools.update_relationship(params, auth_token=TOKEN))
    result = crud_tools.update_relationship(params, confirmationToken=token, auth_token=TOKEN)
    assert result["notSaved"] == ["businessName"]


def test_update_with_nothing_to_change(los):
    result = crud_tools.update_relationship(UpdateRelationshipParams(relationship_id=REL_ID), auth_token=TOKEN)
    assert "Nothing to update" in result["error"]
    assert los.calls == []


@pytest.mark.parametrize("record, reason", [
    ({**CURRENT, "firstName": "Jane"}, "individual relationship"),
    ({**CURRENT, "ein": "12-3456789"}, "EIN"),
])
def test_update_refuses_records_it_would_damage(los, record, reason):
    los.on("GET", REL_URL, body=record)
    result = crud_tools.update_relationship(UpdateRelationshipParams(relationship_id=REL_ID, business_name="X"),
                                            auth_token=TOKEN)
    assert reason in result["error"]
    assert los.writes() == []


# ------------------------------------------------------------------------------------------------
# Notes: create / update / delete
# ------------------------------------------------------------------------------------------------
def test_create_note_previews_then_posts_encoded_html(los):
    los.on("GET", f"{LOOKUP_URL}/NOTES_TYPE", body=NOTE_TYPES)
    los.on("POST", NOTES_URL, body={"message": "Note successfully created."})

    first = relationship_note_crud.create_relationship_note(REL_ID, "Call", notes="Met CFO", auth_token=TOKEN)
    assert los.writes() == []
    done = relationship_note_crud.create_relationship_note(REL_ID, "Call", notes="Met CFO",
                                                          confirmationToken=confirm(first), auth_token=TOKEN)
    assert done["success"] is True
    [post] = los.writes()
    assert post.json["type"] == 81
    assert post.json["notes"] == quote("<p>Met CFO</p>", safe="")


def test_create_note_unknown_type_lists_valid_ones(los):
    los.on("GET", f"{LOOKUP_URL}/NOTES_TYPE", body=NOTE_TYPES)
    result = relationship_note_crud.create_relationship_note(REL_ID, "Call", note_type="Gossip", auth_token=TOKEN)
    assert "General, Internal" in result["error"]
    assert los.writes() == []


def test_update_note_previews_then_puts(los):
    los.on("GET", NOTES_URL, body=[{"relationshipNoteId": NOTE_ID, "title": "Old"}])
    los.on("GET", f"{LOOKUP_URL}/NOTES_TYPE", body=NOTE_TYPES)
    los.on("PUT", f"{NOTES_URL}/{NOTE_ID}", body={"message": "Note successfully updated."})

    first = relationship_note_crud.update_relationship_note(REL_ID, NOTE_ID, "New", note_type="Internal",
                                                            auth_token=TOKEN)
    assert los.writes() == []
    relationship_note_crud.update_relationship_note(REL_ID, NOTE_ID, "New", note_type="Internal",
                                                    confirmationToken=confirm(first), auth_token=TOKEN)
    [put] = los.writes()
    assert (put.json["title"], put.json["type"]) == ("New", 82)


def test_update_note_not_found(los):
    los.on("GET", NOTES_URL, body=[{"relationshipNoteId": "999"}])
    result = relationship_note_crud.update_relationship_note(REL_ID, NOTE_ID, "New", auth_token=TOKEN)
    assert "not found" in result["error"]


@pytest.mark.parametrize("attached", [{"recipients": [{"contactId": "1"}]},  # what the GET really returns
                                      {"contacts": [{"contactId": "1"}]},
                                      {"files": [{"fileRecordUniqueId": "F-1"}]}])
def test_update_note_with_attachments_is_refused(los, attached):
    los.on("GET", NOTES_URL, body=[{"relationshipNoteId": NOTE_ID, **attached}])
    result = relationship_note_crud.update_relationship_note(REL_ID, NOTE_ID, "New", auth_token=TOKEN)
    assert "contacts or files" in result["error"]
    assert los.writes() == []


def test_delete_note_previews_then_deletes(los):
    los.on("DELETE", f"{NOTES_URL}/{NOTE_ID}", body={"message": "Note successfully deleted."})

    first = relationship_note_crud.delete_relationship_note(REL_ID, NOTE_ID, auth_token=TOKEN)
    assert los.calls == []  # preview needs no LOS call at all
    done = relationship_note_crud.delete_relationship_note(REL_ID, NOTE_ID, confirmationToken=confirm(first),
                                                          auth_token=TOKEN)
    assert done["success"] is True
    assert [(c.method, c.url) for c in los.calls] == [("DELETE", f"{NOTES_URL}/{NOTE_ID}")]


def test_delete_note_requires_ids(los):
    assert "required" in relationship_note_crud.delete_relationship_note(REL_ID, "", auth_token=TOKEN)["error"]
