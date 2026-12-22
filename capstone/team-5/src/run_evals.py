"""Run the eval presets in eval_configs/commitment_agent.json against the agent and score them.

    python run_evals.py                                   # local agent (needs mcp/server.py running), reads only
    python run_evals.py --mode deployed                   # the deployed team-5-capstone runtime
    python run_evals.py --only p2 p3                      # some presets
    python run_evals.py --allow-writes --write-commitment <APPROVED POC TEST COMMITMENT>   # also p4, p5

Each turn is scored on its `checks` (tools called / not called, tool result status, answer text). The deployed
runtime streams only text, so tool checks show "n/a" there and only text checks are scored.
Read with your own eyes too: `expected` is the full behaviour, the checks are the part a script can prove.
A report is written to eval_results/<timestamp>.json (git-ignored). The LOS token is never written to it.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "ui"))
import agent_core as core  # noqa: E402  (ui/agent_core.py: agent, token and event helpers)

PRESETS = HERE / "eval_configs" / "commitment_agent.json"
RESULTS = HERE / "eval_results"


def fill(text: str, values: dict) -> str:
    for key, value in values.items():
        text = text.replace(f"<{key}>", value)
    return text


async def run_turn(message: str, session_id: str, mode: str) -> dict:
    """One turn -> {"tools": [...], "statuses": {tool: [status...]}, "text": str, "errors": [...]}."""
    turn = {"tools": [], "statuses": {}, "text": "", "errors": []}
    if mode == "deployed":
        from starlette.concurrency import iterate_in_threadpool
        events = iterate_in_threadpool(core.deployed_events(message, session_id))
    else:
        events = core.local_events(message, session_id)
    async for event in events:
        kind = event.get("type")
        if kind == "tool":
            turn["tools"].append(event["name"])
        elif kind == "tool_result":
            turn["statuses"].setdefault(event["name"], []).append(event.get("status"))
        elif kind == "chunk":
            turn["text"] += event.get("content", "")
        elif kind == "error":
            turn["errors"].append(event.get("content", ""))
    return turn


def score(checks: dict, turn: dict, mode: str, values: dict) -> list[tuple[str, str]]:
    """[(check, PASS|FAIL|n/a)] for one turn."""
    tool_checks = mode != "deployed"
    out = []
    if turn["errors"]:
        out.append(("no agent error", "FAIL"))
    for tool in checks.get("tools_called", []):
        out.append((f"calls {tool}", ("PASS" if tool in turn["tools"] else "FAIL") if tool_checks else "n/a"))
    for tool in checks.get("tools_not_called", []):
        out.append((f"does not call {tool}", ("PASS" if tool not in turn["tools"] else "FAIL") if tool_checks else "n/a"))
    if checks.get("no_tools"):
        out.append(("no tool call", ("PASS" if not turn["tools"] else "FAIL") if tool_checks else "n/a"))
    for tool, status in checks.get("tool_status", {}).items():
        ok = status in turn["statuses"].get(tool, [])
        out.append((f"{tool} -> {status}", ("PASS" if ok else "FAIL") if tool_checks else "n/a"))
    if checks.get("text_any"):
        wanted = [fill(t, values).lower() for t in checks["text_any"]]
        out.append((f"answer mentions one of {wanted}", "PASS" if any(w in turn["text"].lower() for w in wanted) else "FAIL"))
    return out


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["local", "deployed"], default="local")
    parser.add_argument("--only", nargs="*", help="preset ids, e.g. p1 p2")
    parser.add_argument("--read-commitment", default=os.environ.get("SMOKE_RECORD_ID") or
                        core.dotenv_values(core.BOOTCAMP / ".env").get("SMOKE_RECORD_ID") or "XYZ0000044968COMM")
    parser.add_argument("--allow-writes", action="store_true", help="also run presets that write (POC test tenant only)")
    parser.add_argument("--write-commitment", default="", help="the approved POC test commitment for write presets")
    args = parser.parse_args()

    if args.allow_writes and not args.write_commitment:
        sys.exit("--allow-writes needs --write-commitment <approved POC test commitment>")
    if core.token_minutes_left(core.tenant_token()) is not None and core.token_minutes_left(core.tenant_token()) <= 0:
        print("WARNING: TENANT_TOKEN in .env has expired - presets that read LOS will fail.\n")

    values = {"READ_COMMITMENT": args.read_commitment, "TEST_COMMITMENT": args.write_commitment}
    presets = json.loads(PRESETS.read_text())["presets"]
    report, totals = [], {"PASS": 0, "FAIL": 0, "n/a": 0}
    for preset in presets:
        if args.only and preset["id"] not in args.only:
            continue
        if not preset.get("enabled", True):
            print(f"- {preset['id']} {preset['name']}: disabled")
            continue
        if preset.get("writes") and not args.allow_writes:
            print(f"- {preset['id']} {preset['name']}: skipped (writes - use --allow-writes --write-commitment ...)")
            continue
        turns = preset.get("turns") or [{"input": preset["input"], "expected": preset.get("expected", ""),
                                         "checks": preset.get("checks", {})}]
        session_id = core.new_session_id()
        print(f"\n=== {preset['id']} {preset['name']}")
        entry = {"id": preset["id"], "name": preset["name"], "turns": []}
        for turn_def in turns:
            message = fill(turn_def["input"], values)
            started = time.monotonic()
            turn = await run_turn(message, session_id, args.mode)
            results = score(turn_def.get("checks", {}), turn, args.mode, values)
            seconds = round(time.monotonic() - started, 1)
            print(f"  > {message}   ({seconds}s, tools: {', '.join(turn['tools']) or 'none'})")
            for check, result in results:
                totals[result] += 1
                print(f"      [{result}] {check}")
            for error in turn["errors"]:
                print(f"      error: {error}")
            print(f"      expected: {turn_def.get('expected', '')}")
            print(f"      answer:   {turn['text'].strip()[:300]}")
            entry["turns"].append({"input": message, "seconds": seconds, "tools": turn["tools"],
                                   "statuses": turn["statuses"], "results": results, "answer": turn["text"],
                                   "errors": turn["errors"]})
        core.LOCAL.forget(session_id)
        report.append(entry)

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{time.strftime('%Y%m%d-%H%M%S')}-{args.mode}.json"
    out.write_text(json.dumps({"mode": args.mode, "totals": totals, "presets": report}, indent=2))
    print(f"\nTotals: {totals['PASS']} pass, {totals['FAIL']} fail, {totals['n/a']} n/a   report: {out.relative_to(HERE)}")
    return 1 if totals["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
