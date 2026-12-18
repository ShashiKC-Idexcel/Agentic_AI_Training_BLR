"""Notes on a relationship (Requests tab > Notes): create, update and delete.

API:
    POST   /relationships/{relationship_id}/requests/notes
    PUT    /relationships/{relationship_id}/requests/notes/{note_id}
    DELETE /relationships/{relationship_id}/requests/notes/{note_id}

Every write shows a preview first and only saves after the user confirms (confirmation_gate).
"""

from urllib.parse import quote

from mcp_instance import mcp
from tools.crud_tools import LOOKUP_PATH, RELATIONSHIPS_PATH, _is_error, _send, confirmation_gate


def _notes_url(relationship_id):
    return f"{RELATIONSHIPS_PATH}/{quote(relationship_id)}/requests/notes"


def _note_type_id(note_type, auth_token):
    """Turn a note type name like 'General' into its config id, using the NOTES_TYPE lookup."""
    rows = _send("GET", f"{LOOKUP_PATH}/NOTES_TYPE", auth_token)
    if _is_error(rows):
        return None, rows
    if isinstance(rows, dict):
        rows = rows.get("data", [])

    for row in rows:
        if str(row.get("config_value", "")).lower() == note_type.strip().lower():
            return row.get("config_id"), None

    valid = [row.get("config_value") for row in rows]
    return None, {"error": f"Unknown note type '{note_type}'. Valid types: {', '.join(valid)}"}


def _note_body(relationship_id, title, notes, type_id):
    # The API expects the note text as HTML, percent-encoded (it decodes it on the server).
    return {
        "title": title,
        "notes": quote(f"<p>{notes}</p>", safe="") if notes else "",
        "type": type_id,
        "contacts": [],
        "files": [],
        "relationshipId": relationship_id,
        "dealId": None,
    }


@mcp.tool()
def create_relationship_note(relationship_id: str, title: str, notes: str = "", note_type: str = "General",
                             confirmationToken: str = "", auth_token: str = "",
                             session_id: str = "", request_id: str = "") -> dict:
    """Add a note to a relationship.

    Use when the user asks to add or create a note on a relationship.
    - relationship_id: the relationship ID, e.g. 'XYZ0119607C' (required)
    - title: note title (required)
    - notes: the note text (optional)
    - note_type: General, Customer Interaction, Internal or Compliance. Default is General - don't ask for it.

    The first call returns a preview and saves nothing. Show it to the user; after they confirm,
    call again with the same values and the confirmationToken.
    """
    if not relationship_id or not title:
        return {"error": "relationship_id and title are required."}

    type_id, error = _note_type_id(note_type, auth_token)
    if error:
        return error

    preview = {"relationshipId": relationship_id, "title": title, "notes": notes, "type": note_type}
    gate = confirmation_gate("create_relationship_note", preview, confirmationToken, preview,
                             f"add the note '{title}' to relationship {relationship_id}",
                             session_id=session_id, request_id=request_id)
    if gate:
        return gate

    result = _send("POST", _notes_url(relationship_id), auth_token,
                   body=_note_body(relationship_id, title, notes, type_id))
    if _is_error(result):
        return result
    return {"success": True, "message": f"Note '{title}' added to relationship {relationship_id}."}


@mcp.tool()
def update_relationship_note(relationship_id: str, note_id: str, title: str, notes: str = "",
                             note_type: str = "General", confirmationToken: str = "", auth_token: str = "",
                             session_id: str = "", request_id: str = "") -> dict:
    """Change an existing note on a relationship.

    Use when the user asks to edit or update a note. If you don't have the note ID, find it with get_relationship_notes.
    - relationship_id: the relationship ID (required)
    - note_id: the note ID (required)
    - title, notes, note_type: the note as it should look after the change (title is required)

    The first call returns a preview and saves nothing. Show it to the user; after they confirm,
    call again with the same values and the confirmationToken.
    """
    if not relationship_id or not note_id or not title:
        return {"error": "relationship_id, note_id and title are required."}

    # The update replaces the note's attached contacts and files with what we send (none),
    # so don't touch notes that have them. The GET returns attached contacts as "recipients".
    all_notes = _send("GET", _notes_url(relationship_id), auth_token)
    if _is_error(all_notes):
        return all_notes
    if isinstance(all_notes, dict):
        all_notes = all_notes.get("data", [])
    note = next((n for n in all_notes if str(n.get("relationshipNoteId")) == str(note_id)), None)
    if not note:
        return {"error": f"Note {note_id} not found on relationship {relationship_id}."}
    if note.get("recipients") or note.get("contacts") or note.get("files"):
        return {"error": "This note has contacts or files attached. Edit it on the Relationship page instead."}

    type_id, error = _note_type_id(note_type, auth_token)
    if error:
        return error

    preview = {"relationshipId": relationship_id, "noteId": note_id, "title": title, "notes": notes, "type": note_type}
    gate = confirmation_gate("update_relationship_note", preview, confirmationToken, preview,
                             f"update note {note_id} on relationship {relationship_id}",
                             session_id=session_id, request_id=request_id)
    if gate:
        return gate

    result = _send("PUT", f"{_notes_url(relationship_id)}/{quote(note_id)}", auth_token,
                   body=_note_body(relationship_id, title, notes, type_id))
    if _is_error(result):
        return result
    return {"success": True, "message": f"Note {note_id} updated."}


@mcp.tool()
def delete_relationship_note(relationship_id: str, note_id: str, confirmationToken: str = "",
                             auth_token: str = "", session_id: str = "", request_id: str = "") -> dict:
    """Delete a note from a relationship.

    Use when the user asks to delete or remove a note. If you don't have the note ID, find it with get_relationship_notes.
    - relationship_id: the relationship ID (required)
    - note_id: the note ID (required)

    The first call returns a preview and deletes nothing. Show it to the user; after they confirm,
    call again with the same values and the confirmationToken.
    """
    if not relationship_id or not note_id:
        return {"error": "relationship_id and note_id are required."}

    preview = {"relationshipId": relationship_id, "noteId": note_id}
    gate = confirmation_gate("delete_relationship_note", preview, confirmationToken, preview,
                             f"delete note {note_id} from relationship {relationship_id}",
                             session_id=session_id, request_id=request_id)
    if gate:
        return gate

    result = _send("DELETE", f"{_notes_url(relationship_id)}/{quote(note_id)}", auth_token)
    if _is_error(result):
        return result
    return {"success": True, "message": f"Note {note_id} deleted."}
 