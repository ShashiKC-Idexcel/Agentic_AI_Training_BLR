"""Keep the reviewed write arguments outside LLM conversation reconstruction."""
import json
import uuid

from strands.hooks import HookProvider
from strands.hooks.events import BeforeToolCallEvent, AfterToolCallEvent

WRITES = {f"{action}_collateral{suffix}" for action in ("create", "update", "delete") for suffix in ("", "_type", "_subtype")}
AUTH_KEYS = {"auth_token", "authToken", "confirmationToken"}


def recovery_spec(attempted):
    args = attempted.get("arguments", {})
    current = attempted.get("preview", {}).get("current", {})
    if args.get("collateral_id"):
        return "get_collateral_snapshot", {"collateral_id": args["collateral_id"]}
    if args.get("collateral_name"):
        return "list_collaterals", {"collateral_name": args["collateral_name"]}
    if "subtype" in attempted.get("tool_name", "") and (args.get("main_type_id") or current.get("mainTypeId")):
        return "get_collateral_subtypes", {"main_type_id": args.get("main_type_id") or current["mainTypeId"]}
    return "list_collateral_types", {"name_filter": args.get("main_type_name") or current.get("mainTypeName") or ""}


def recovery_prompt(attempted):
    tool, args = recovery_spec(attempted)
    return f"Read-only recovery: call {tool} with {json.dumps(args)}. Report matching IDs and saved details. The previous write outcome was unknown. Do not perform any writes or claim that absence from a partial page proves nothing was saved."


def decode_result(result):
    if not isinstance(result, dict):
        return {"error": "Tool response could not be interpreted.", "outcome_unknown": True}
    for block in result.get("content", []):
        try:
            value = json.loads(block.get("text", ""))
            if isinstance(value, dict):
                return value
        except (ValueError, TypeError):
            pass
    return {"error": "Tool did not return a structured result.", "outcome_unknown": True}


class WritePreviewHook(HookProvider):
    def __init__(self, recovery=None):
        self.pending = None
        self.recovery = recovery
        self.recovery_checked = False

    def register_hooks(self, registry):
        registry.add_callback(BeforeToolCallEvent, self.before)
        registry.add_callback(AfterToolCallEvent, self.after)

    def before(self, event):
        if event.tool_use.get("name", "").split("___")[-1] in WRITES:
            if self.recovery:
                event.cancel_tool = "Read-only recovery: verify the previous outcome before requesting another write."
            elif self.pending:
                event.cancel_tool = "A reviewed preview is already pending. End the turn."
            else:
                # Only the explicit UI/CLI confirmation path may execute writes.
                event.tool_use["input"].pop("confirmationToken", None)

    def after(self, event):
        name = event.tool_use.get("name", "").split("___")[-1]
        if self.recovery:
            expected_tool, expected_args = recovery_spec(self.recovery)
            value = decode_result(event.result)
            if name == expected_tool and all(event.tool_use["input"].get(key, "") == val for key, val in expected_args.items()):
                self.recovery_checked = "error" not in value or (name == "get_collateral_snapshot" and "not found" in str(value.get("error", "")).lower())
        if name not in WRITES:
            return
        value = decode_result(event.result)
        if value.get("requiresConfirmation"):
            self.pending = {"tool_name": name, "arguments": {k: v for k, v in event.tool_use["input"].items() if k not in AUTH_KEYS},
                            "confirmationToken": value["confirmationToken"], "preview": value["preview"]}


def preview_text(pending):
    lines = ["Please review this change. Nothing has been submitted by this preview.", "", "| Field | Value |", "|---|---|"]
    labels = {"collateralName": "Collateral name", "subTypeId": "Subtype ID", "ownerEntityId": "Owner entity ID", "ownerPercent": "Ownership %", "ownershipTypeId": "Ownership type", "collateralValue": "Collateral value", "valuationSourceId": "Valuation source", "valuationDate": "Valuation date", "description": "Description", "warning": "Please review", "collateralId": "Collateral ID", "mainTypeName": "Type name", "typeCode": "Type code"}
    for key, value in pending["preview"].items():
        if value is None:
            continue
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=True)
        lines.append(f"| {labels.get(key, key)} | {str(value).replace('|', '/').replace(chr(10), ' ')} |")
    lines.extend(["", "Confirm the reviewed change or cancel it."])
    return "\n".join(lines)


async def confirm_write(tools, pending, auth_token):
    name = pending.get("tool_name")
    if name not in WRITES or not pending.get("confirmationToken") or not isinstance(pending.get("arguments"), dict):
        return {"error": "No valid pending preview. Request a fresh preview."}
    selected = next((tool for tool in tools if tool.tool_name == name), None)
    if selected is None:
        return {"error": "The pending tool is unavailable. No write was sent."}
    arguments = {k: v for k, v in pending["arguments"].items() if k not in AUTH_KEYS}
    arguments.update(auth_token=auth_token, confirmationToken=pending["confirmationToken"])
    result = await selected.mcp_client.call_tool_async(tool_use_id=str(uuid.uuid4()), name=selected.mcp_tool.name,
                                                      arguments=arguments, read_timeout_seconds=selected.timeout)
    return decode_result(result)


def outcome_text(result):
    if result.get("outcome_unknown"):
        return "The save outcome is unknown. Do not confirm again yet. Search/read the record to check whether it was saved; repeating a create can produce duplicates."
    if result.get("error"):
        return str(result["error"])
    if result.get("success"):
        identifier = result.get("collateralId") or result.get("mainTypeId") or result.get("subTypeId")
        return str(result.get("message") or "LOS reported the change succeeded.") + (f"\n\nRecord ID: {identifier}" if identifier else "") + "\n\nRead the item again to verify the saved details."
    return "The tool did not confirm success. Read the item before considering another attempt."
