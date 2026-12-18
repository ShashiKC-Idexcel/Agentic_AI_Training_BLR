"""Project-level checks: eval presets (requirement 12) and no secrets in code (requirement 11)."""

import json
import re
from pathlib import Path

CAPSTONE = Path(__file__).resolve().parents[1]  # src/
PRESETS = json.loads((CAPSTONE / "evals" / "relationship_capstone_agent.json").read_text())["presets"]


def test_at_least_five_enabled_presets_with_expected_behaviour():
    enabled = [p for p in PRESETS if p.get("enabled", True)]
    assert len(enabled) >= 5
    for p in enabled:
        assert p["turns"] and p["expected_behaviour"].strip(), p["id"]
    assert len({p["id"] for p in PRESETS}) == len(PRESETS), "preset ids must be unique"


def test_two_write_scenarios_confirm_and_change_before_confirm():
    writes = [p for p in PRESETS if p.get("writes")]
    assert len(writes) >= 2
    # confirm: preview turn, then a yes
    assert any(len(p["turns"]) == 2 and "yes" in p["turns"][-1].lower() for p in writes)
    # change-before-confirm: preview, a change, then a yes
    assert any(len(p["turns"]) >= 3 and "yes" in p["turns"][-1].lower() for p in writes)
    assert all(p.get("cleanup") for p in writes), "every write preset says how to remove what it created"


def test_no_tokens_or_keys_in_code():
    jwt = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
    aws_key = re.compile(r"AKIA[0-9A-Z]{16}")
    for path in CAPSTONE.rglob("*"):
        if path.suffix not in {".py", ".txt", ".yml", ".json", ".sh", ".md"} or ".build" in path.parts:
            continue
        text = path.read_text(errors="ignore")
        assert not jwt.search(text), f"looks like a JWT in {path}"
        assert not aws_key.search(text), f"looks like an AWS key in {path}"


def test_logging_never_includes_the_token_or_body():
    for path in (CAPSTONE / "mcp" / "tools").glob("*.py"):
        for line in path.read_text().splitlines():
            if "logger." in line:
                assert not re.search(r"token|auth|body|json=", line.split("logger.", 1)[1], re.I), \
                    f"{path.name}: {line.strip()}"
