"""Verify chat-only UI and cancellation without AWS calls."""
import sys
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
def test_chat_ui_and_cancel_do_not_invoke_runtime():
    from streamlit.testing.v1 import AppTest
    with patch("boto3.Session", side_effect=RuntimeError("Offline test")):
        app = AppTest.from_file(str(ROOT / "ui.py")).run(timeout=20)
        assert not app.exception
        assert len(app.radio) == 0
        assert len(app.get("image")) >= 1
        app.session_state["messages"] = [{"role": "assistant", "content": "Update preview.\nToken: 0000000011111111"}]
        app.run()
        assert all("0000000011111111" not in item.value for item in app.markdown)
        cancel = next(button for button in app.button if button.label == "Cancel pending change")
        cancel.click().run()
        assert not app.exception
        assert all("Token:" not in item["content"] for item in app.session_state["messages"])
