"""Keep gateway failures distinct from LOS authentication failures."""
from strands.hooks import HookProvider
from strands.hooks.events import AfterToolCallEvent

TRANSPORT_ERROR = "The tool connection ended before the request completed. This is not evidence that your LOS login expired. Check the record before retrying a write."


class TransportErrorHook(HookProvider):
    def __init__(self):
        self.failed = False

    def register_hooks(self, registry):
        registry.add_callback(AfterToolCallEvent, self.check)

    def check(self, event):
        result = getattr(event, "result", {}) or {}
        if result.get("status") != "error":
            return
        text = str(result).lower()
        if any(term in text for term in ("session terminated", "session not found", "failed to obtain execution role credentials", "mcp connection")):
            self.failed = True
