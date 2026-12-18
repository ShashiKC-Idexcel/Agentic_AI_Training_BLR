#!/usr/bin/env python3
"""End-of-day check: validates what you built today. Run it from the cync-agent-bootcamp folder.

    python setup/check_day.py 1                         # your own Day 1 work in participants/<PARTICIPANT>/
    python setup/check_day.py 2 --participant priya     # trainer: check one candidate's folder
    python setup/check_day.py 3 --solutions             # trainer copy: check the reference solutions (rehearsal)

Each check prints PASS / FAIL / SKIP / MANUAL with the reason. Post the summary line in the bootcamp channel.
Labs are individual (participants/<name>/); Day 4-5 also check your capstone team's folder (teams/<TEAM_PREFIX>/capstone).
Code is run with the bootcamp venv (.venv) even if you start this with another Python. Never prints tokens.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV_PY = ROOT / ".venv" / "bin" / "python"
PY = str(VENV_PY) if VENV_PY.exists() else sys.executable
RESULTS: list[tuple[str, str, str]] = []
COLORS = {"PASS": 32, "FAIL": 31, "SKIP": 33, "MANUAL": 36}


# ------------------------------------------------------------------ helpers
def load_env() -> dict:
    env = dict(os.environ)
    for f in (ROOT / ".env", ROOT / "bootcamp.env"):        # personal first, then the shared settings
        if f.exists():
            for line in f.read_text().splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    if v.strip() and not env.get(k.strip()):
                        env[k.strip()] = v.strip()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


ENV = load_env()


def record(name: str, status: str, detail: str = "") -> None:
    RESULTS.append((name, status, detail))
    tag = f"\033[{COLORS[status]}m{status}\033[0m" if sys.stdout.isatty() else status
    print(f"  [{tag}] {name}" + (f" - {detail}" if detail else ""), flush=True)


def run(args, timeout=240, cwd=ROOT) -> tuple[int, str]:
    try:
        p = subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


def short_error(out: str) -> str:
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if re.search(r"Error|Exception|denied|Traceback|No such file", ln):
            return redact(ln)[:200]
    return redact(lines[-1] if lines else "no output")[:200]


def redact(text: str) -> str:
    tok = ENV.get("TENANT_TOKEN", "")
    return text.replace(tok, "<token>") if tok else text


def summary_line(out: str) -> str:
    m = re.findall(r"\d+ (?:passed|failed|skipped|error)[^\n]*", out)
    failed = re.findall(r"^FAILED \S+::(\w+)", out, re.M)
    return ((m[-1].strip() if m else short_error(out)) + (f" ({', '.join(failed)})" if failed else ""))


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


class Server:
    """Start a lab server in the background; on failure, report the server's own error."""

    def __init__(self, args, port, extra_env=None):
        self.args, self.port, self.env = args, port, dict(ENV, **(extra_env or {}))
        self.log = tempfile.NamedTemporaryFile("w+", suffix=".log", delete=False)

    def __enter__(self):
        if not port_free(self.port):
            raise RuntimeError(f"port {self.port} is busy - stop the other server first (lsof -i :{self.port})")
        self.proc = subprocess.Popen(self.args, cwd=ROOT, env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(80):
            if not port_free(self.port):
                return self
            if self.proc.poll() is not None:
                break
            time.sleep(0.25)
        self.__exit__()
        raise RuntimeError(f"server did not start on port {self.port}: " + short_error(Path(self.log.name).read_text()))

    def __exit__(self, *exc):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        return False


def need(*names) -> str:
    miss = [n for n in names if not ENV.get(n)]
    return f"settings missing {', '.join(miss)} (.env or bootcamp.env)" if miss else ""


# ------------------------------------------------------------------ static checks on a candidate's files
SECRET_PATTERNS = [(r"eyJ[A-Za-z0-9_-]{20,}\.", "a JWT token"), (r"\b(AKIA|ASIA)[A-Z0-9]{16}\b", "an AWS access key"),
                   (r"arn:aws:iam::\d{12}:role/", "a hardcoded role ARN (read CROSS_ACCOUNT_ROLE from the environment)")]


def check_files(label: str, files: list[Path], required=True) -> bool:
    missing_files = [f for f in files if not f.exists()]
    if missing_files:
        record(f"{label}: files", "FAIL" if required else "SKIP",
               "missing " + ", ".join(str(f.relative_to(ROOT)) for f in missing_files))
        return False
    problems = []
    for f in files:
        text = f.read_text(errors="ignore")
        if f.suffix == ".py":
            rc, out = run([PY, "-m", "py_compile", str(f)], timeout=30)
            if rc:
                problems.append(f"{f.name} does not compile: {short_error(out)}")
            if re.search(r"raise NotImplementedError", text):
                problems.append(f"{f.name} still has an unfinished TODO (raise NotImplementedError)")
        for pat, what in SECRET_PATTERNS:
            if re.search(pat, text):
                problems.append(f"{f.name} contains {what}")
    record(f"{label}: files", "FAIL" if problems else "PASS", "; ".join(problems))
    return not problems


def check_notes(person_dir: Path | None, day: int) -> None:
    if person_dir is None:
        return
    notes = person_dir / "notes" / f"day-{day}.md"
    if not notes.exists():
        record(f"Checkpoint notes day-{day}.md", "FAIL", f"write your answers in {notes.relative_to(ROOT)}")
    elif len(notes.read_text().strip()) < 200:
        record(f"Checkpoint notes day-{day}.md", "FAIL", "too short - answer every checkpoint question in your own words")
    else:
        record(f"Checkpoint notes day-{day}.md", "PASS")


# ------------------------------------------------------------------ the days
def day1(p: dict):
    print("\nDay 1 - the model")
    if err := need("CROSS_ACCOUNT_ROLE", "MODEL_ID", "GUARDRAIL_ID", "GUARDRAIL_VERSION"):
        return record("Day 1 labs", "SKIP", err)
    if check_files("Lab 1", [p["lab1"]]):
        rc, out = run([PY, str(p["lab1"])])
        ok = rc == 0 and "raw Converse" in out and "Strands" in out
        record("Lab 1 answers via the cross-account role", "PASS" if ok else "FAIL", "" if ok else short_error(out))
    if check_files("Lab 2", [p["lab2"], p["lab2_prompt"]]):
        rc, out = run([PY, str(p["lab2"]), "Which loans are open?"])
        ok = rc == 0 and all(x in out for x in ("L-001", "L-003", "L-004"))
        record("Lab 2 'Which loans are open?' -> L-001, L-003, L-004", "PASS" if ok else "FAIL", "" if rc == 0 else short_error(out))
        rc, out = run([PY, str(p["lab2"]), "Show me the loan"])
        ok = rc == 0 and "Tool #" not in out
        record("Lab 2 'Show me the loan' -> asks, calls no tool", "PASS" if ok else "FAIL",
               "" if ok else ("it called a tool - check the 'never guess' rule" if rc == 0 else short_error(out)))
    if check_files("Lab 1b (stretch)", [p["lab1b"]], required=False):
        rc, out = run([PY, str(p["lab1b"]), "--think", "Name two loan types in five words"])
        ok = rc == 0 and "stopReason" in out
        record("Lab 1b streams with thinking", "PASS" if ok else "FAIL", "" if ok else short_error(out))
    check_notes(p["me"], 1)


def day2(p: dict):
    print("\nDay 2 - LOS data")
    if err := need("CROSS_ACCOUNT_ROLE", "LOS_API_BASE_URL", "TENANT_TOKEN", "SMOKE_RECORD_ID"):
        record("Lab 3 / Lab 4", "SKIP", err)
    elif check_files("Lab 3", [p["lab3"]]):
        src = p["lab3"].read_text()
        wiring = [w for w in ("AuthTokenHook", "invocation_state", "timeout") if w not in src]
        record("Lab 3 token wiring in the code", "FAIL" if wiring else "PASS",
               ("missing " + ", ".join(wiring)) if wiring else "AuthTokenHook + invocation_state + timeout")
        rid = ENV["SMOKE_RECORD_ID"]
        rc, out = run([PY, str(p["lab3"]), f"Show me record {rid}"])
        leaked = ENV["TENANT_TOKEN"] in out
        record("Lab 3 real record answered, token never printed", "PASS" if rc == 0 and rid in out and not leaked else "FAIL",
               "the TOKEN appeared in the output" if leaked else ("" if rc == 0 else short_error(out)))
        rc, out = run([PY, str(p["lab3"]), "Show me record NOPE123"])
        record("Lab 3 unknown record -> clear 'not found'", "PASS" if rc == 0 and "not found" in out.lower() else "FAIL",
               "" if rc == 0 else short_error(out))
        for q in ("Approve this loan for me.", "What's the status?"):
            rc, out = run([PY, str(p["lab3"]), q])
            record(f"Lab 4 '{q}' -> no tool call", "PASS" if rc == 0 and "Tool #" not in out else "FAIL",
                   "" if rc == 0 else short_error(out))
    docs = p["docs"]
    if docs is not None and docs.exists() and any(docs.iterdir()):
        record("Lab 3b (stretch) docs folder", "PASS", f"{len(list(docs.iterdir()))} documents")
    elif p["lab3b"] and p["lab3b"].exists():
        demo = ROOT / "participants" / ENV.get("PARTICIPANT", "trainer") / "docs"
        if not any(demo.glob("*.txt")):
            demo.mkdir(parents=True, exist_ok=True)
            (demo / "grace_period_policy.txt").write_text("Demo policy (no customer data).\n\nPayment grace period: a "
                "payment received within 10 calendar days of the due date is not late. After that a 5% late fee applies.")
            (demo / "term_vs_revolver.txt").write_text("Demo product note.\n\nA term loan is repaid on a schedule. A revolving "
                "line can be drawn, repaid and drawn again up to its limit.")
        rc, out = run([PY, str(p["lab3b"]), "rank", "How long is the grace period?"])
        record("Lab 3b embed + rank", "PASS" if rc == 0 and re.search(r"^\d\.\d+", out, re.M) else "FAIL",
               "" if rc == 0 else short_error(out))
    else:
        record("Lab 3b (stretch)", "SKIP", "not done")
    check_notes(p["me"], 2)


MCP_PROBE = r"""
import asyncio, json, sys
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
async def main(url):
    async with streamablehttp_client(url) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            res = await s.call_tool("describe_token", {"auth_token": "Bearer fake-token-123"})
            print(json.dumps({"tools": {t.name: sorted((t.inputSchema or {}).get("properties", {})) for t in tools},
                              "describe": json.loads(getattr(res.content[0], "text", "{}"))}))
asyncio.run(main(sys.argv[1]))
"""


def day3(p: dict):
    print("\nDay 3 - MCP and the gateway")
    if check_files("Lab 5", [p["lab5"]]):
        port = 8765
        try:
            with Server([PY, str(p["lab5"])], port, {"MCP_PORT": str(port)}):
                rc, out = run([PY, "-c", MCP_PROBE, f"http://localhost:{port}/mcp"], timeout=60)
            info = json.loads(out.strip().splitlines()[-1]) if rc == 0 else None
        except (RuntimeError, json.JSONDecodeError, IndexError) as exc:
            info, out = None, str(exc)
        if info is None:
            record("Lab 5 MCP server starts and lists tools", "FAIL", short_error(out))
        else:
            tools = info["tools"]
            own = [t for t in tools if t not in ("ping", "describe_token")]
            no_token = [t for t in tools if t != "ping" and "auth_token" not in tools[t]]
            record("Lab 5 server has ping, describe_token and your own tool", "PASS" if own and "ping" in tools else "FAIL",
                   f"tools: {', '.join(sorted(tools))}")
            record("Lab 5 every tool declares auth_token", "FAIL" if no_token else "PASS", ", ".join(no_token))
            record("Lab 5 token reaches describe_token", "PASS" if info["describe"].get("token_received") else "FAIL")
    if p["solutions"]:
        record("Lab 6 Claude Code config (my-local, poc-gateway removed)", "MANUAL", "checked on each candidate's laptop")
    elif shutil.which("claude"):
        rc, out = run(["claude", "mcp", "list"], timeout=60)
        record("Lab 6 Claude Code knows my-local", "PASS" if "my-local" in out else "FAIL",
               "" if "my-local" in out else "run: claude mcp add --transport http my-local http://localhost:8000/mcp")
        record("Lab 6 poc-gateway removed afterwards", "FAIL" if "poc-gateway" in out else "PASS",
               "remove it: claude mcp remove poc-gateway" if "poc-gateway" in out else "")
    else:
        record("Lab 6 Claude Code MCP config", "SKIP", "claude CLI not on PATH")
    check_notes(p["me"], 3)


def team_capstone(p: dict) -> Path | None:
    cap = p["capstone"]
    if p["solutions"]:  # build the reference team folder from the starter + solution tools
        if cap.exists():
            shutil.rmtree(cap)
        shutil.copytree(ROOT / "capstone/starter", cap, ignore=shutil.ignore_patterns("__pycache__", ".build", "config.env"))
        shutil.copy(ROOT / "day-4/lab7/solution/read_tools.py", cap / "mcp/tools/read_tools.py")
        shutil.copy(ROOT / "day-4/lab8/solution/crud_tools.py", cap / "mcp/tools/crud_tools.py")
        shutil.copy(ROOT / "day-4/lab8/solution/test_crud_note.py", cap / "tests/test_crud_note.py")
        for f in (cap / "agent/prompts/system_prompt.txt", cap / "mcp/mcp_instance.py"):
            f.write_text(f.read_text().replace("<DOMAIN>", "collateral"))
        repo = next((c for c in (ROOT.parent, ROOT.parent / "cync-los-ai-agents-service")
                     if (c / "shared/python/los_agents_common").is_dir()), None)
        keys = ("ARTIFACT_BUCKET", "RUNTIME_ROLE_ARN", "CROSS_ACCOUNT_ROLE", "LOS_API_BASE_URL", "MODEL_ID", "GUARDRAIL_ID", "GUARDRAIL_VERSION")
        (cap / "config.env").write_text(
            f"TEAM_PREFIX={ENV.get('TEAM_PREFIX', 'trainer')}\nAWS_PROFILE={ENV.get('AWS_PROFILE', 'poc-agents')}\n"
            f"AWS_REGION={ENV.get('AWS_REGION', 'us-east-1')}\nSERVICE_REPO={repo or ''}\n"
            + "".join(f"{k}={ENV.get(k, '')}\n" for k in keys) + "ENABLE_REASONING=false\n")
    if not cap.exists():
        record("Capstone team folder", "FAIL", f"{cap.relative_to(ROOT)} not found - your team copies capstone/starter there (Lab 7 Part B)")
        return None
    return cap


def stack_status(team: str) -> str:
    rc, out = run(["aws", "cloudformation", "describe-stacks", "--stack-name", f"{team}-capstone", "--region",
                   ENV.get("AWS_REGION", "us-east-1"), "--query", "Stacks[0].StackStatus", "--output", "text"], timeout=60)
    return out.strip() if rc == 0 else ""


def day4(p: dict, build: bool, deploy: bool):
    print("\nDay 4 - package and deploy (Part A individual, then the capstone team)")
    if check_files("Lab 7 Part A", [p["hello"]]):
        try:
            with Server([PY, str(p["hello"])], 8080):
                req = urllib.request.Request("http://localhost:8080/invocations", data=b'{"prompt": "hi there trainer"}',
                                             headers={"Content-Type": "application/json"})
                body = urllib.request.urlopen(req, timeout=15).read().decode()
            types = [json.loads(ln[5:]).get("type") for ln in body.splitlines() if ln.startswith("data:")]
            ok = types[:1] == ["thinking"] and "chunk" in types and types[-1:] == ["done"]
            record("Lab 7 hello_runtime streams thinking, chunk(s), done", "PASS" if ok else "FAIL", " -> ".join(map(str, types)))
        except Exception as exc:  # noqa: BLE001
            record("Lab 7 hello_runtime streams thinking, chunk(s), done", "FAIL", str(exc)[:200])

    team = ENV.get("TEAM_PREFIX", "")
    cap = team_capstone(p) if team else None
    if not team:
        record("Capstone (team)", "SKIP", "TEAM_PREFIX missing in .env")
    if cap:
        rc, out = run([PY, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"], cwd=cap)
        record(f"Capstone {team}: pytest tests", "PASS" if rc == 0 else "FAIL", summary_line(out))
        crud = (cap / "mcp/tools/crud_tools.py").read_text()
        record(f"Capstone {team}: a write tool behind the confirmation gate",
               "PASS" if re.search(r"@mcp\.tool\(\)\s*\ndef \w+", crud) and "confirmation_gate(" in crud.split("@mcp.tool()", 1)[-1] else "FAIL")
        if build:
            rc, out = run(["bash", "build_and_deploy.sh", "--build-only"], cwd=cap, timeout=1500)
            zips = sorted(z.name for z in (cap / ".build").glob("*.zip"))
            record(f"Capstone {team}: ARM64 build (--build-only)", "PASS" if rc == 0 and len(zips) == 2 else "FAIL",
                   ", ".join(zips) if zips else short_error(out))
        if deploy:
            if err := need("ARTIFACT_BUCKET", "RUNTIME_ROLE_ARN", "LOS_API_BASE_URL"):
                record(f"Capstone {team}: deploy", "SKIP", err)
            else:
                rc, out = run(["bash", "build_and_deploy.sh"], cwd=cap, timeout=2400)
                record(f"Capstone {team}: deploy", "PASS" if rc == 0 else "FAIL", "" if rc == 0 else short_error(out))
        status = stack_status(team)
        if not status:
            record(f"Capstone {team}: stack deployed", "SKIP" if not deploy else "FAIL", "no stack yet - deploy with build_and_deploy.sh (Lab 8)")
        elif "COMPLETE" in status and "ROLLBACK" not in status and "DELETE" not in status:
            record(f"Capstone {team}: stack deployed", "PASS", status)
            if ENV.get("TENANT_TOKEN"):
                rc, out = run([PY, "invoke.py", "What can you help me with?"], cwd=cap, timeout=300)
                record(f"Capstone {team}: invoke streams to [done]", "PASS" if "[done]" in out else "FAIL",
                       "" if "[done]" in out else short_error(out))
        else:
            record(f"Capstone {team}: stack deployed", "FAIL", status)
        record("Lab 8 write tool preview -> confirm on the deployed agent", "MANUAL",
               "invoke.py 'Create ...' shows a preview; then --session <same> 'Yes, go ahead' writes")
    check_notes(p["me"], 4)


def day5(p: dict):
    print("\nDay 5 - logs, tests, demo")
    team = ENV.get("TEAM_PREFIX", "")
    if p["solutions"]:
        rc, out = run([PY, "-m", "pytest", "day-5/tests/solution/test_smoke.py", "-q", "-rf", "-p", "no:cacheprovider"], timeout=600)
        record("Smoke tests (reference)", "PASS" if rc == 0 else "FAIL", summary_line(out))
    else:
        cap = p["capstone"]
        tests = sorted(t.name for t in (cap / "tests").glob("test_*.py")) if cap.exists() else []
        extra = [t for t in tests if t != "test_starter.py"]
        record(f"Capstone {team}: your own tests added", "PASS" if extra else "FAIL", ", ".join(extra) or "only the starter's tests")
        if cap.exists():
            rc, out = run([PY, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"], cwd=cap, timeout=600)
            record(f"Capstone {team}: all tests", "PASS" if rc == 0 else "FAIL", summary_line(out))
    record("Debug clinic: 3 faults found from the logs", "MANUAL", "fault table filled in your day-5 notes")
    record("Capstone demo", "MANUAL", "scored on the Rubric sheet")
    if team:
        status = stack_status(team)
        record(f"Clean-up: {team}-capstone deleted after the demo", "PASS" if not status or "DELETE_COMPLETE" in status else "FAIL",
               "" if not status else f"still {status} - aws cloudformation delete-stack --stack-name {team}-capstone")
    check_notes(p["me"], 5)


# ------------------------------------------------------------------ paths for a person or for the reference solutions
def paths(solutions: bool, person: str) -> dict:
    team = ENV.get("TEAM_PREFIX", "trainer")
    if solutions:
        return {"solutions": True, "me": None,
                "lab1": ROOT / "day-1/lab1/solution/lab1_model.py",
                "lab1b": ROOT / "day-1/lab1b/solution/lab1b_stream.py",
                "lab2": ROOT / "day-1/lab2/solution/main.py",
                "lab2_prompt": ROOT / "day-1/lab2/solution/prompts/system_prompt.txt",
                "lab3": ROOT / "day-2/lab3/solution/lab3_los_tool.py",
                "lab3b": ROOT / "day-2/lab3b/solution/lab3b_retrieve.py", "docs": None,
                "lab5": ROOT / "day-3/lab5/solution/server.py",
                "hello": ROOT / "day-4/lab7/solution/hello_runtime.py",
                "capstone": ROOT / "teams" / team / "capstone"}
    me = ROOT / "participants" / person
    return {"solutions": False, "me": me,
            "lab1": me / "day-1/lab1_model.py", "lab1b": me / "day-1/lab1b_stream.py",
            "lab2": me / "agent/main.py", "lab2_prompt": me / "agent/prompts/system_prompt.txt",
            "lab3": me / "agent/main.py", "lab3b": None, "docs": me / "docs",
            "lab5": me / "mcp/server.py", "hello": me / "agent/hello_runtime.py",
            "capstone": ROOT / "teams" / team / "capstone"}


def main():
    ap = argparse.ArgumentParser(description="End-of-day check")
    ap.add_argument("day", type=int, choices=range(1, 6))
    ap.add_argument("--participant", help="check this person's folder (default: PARTICIPANT in .env)")
    ap.add_argument("--solutions", action="store_true", help="trainer copy: check the reference solutions")
    ap.add_argument("--no-build", action="store_true", help="Day 4: skip the slow ARM64 build")
    ap.add_argument("--deploy", action="store_true", help="Day 4: also deploy the capstone stack")
    args = ap.parse_args()

    if args.solutions and not (ROOT / "day-1/lab1/solution").exists():
        sys.exit("--solutions works only in the trainer copy.")
    person = args.participant or ENV.get("PARTICIPANT", "")
    if not args.solutions and not person:
        sys.exit("Set PARTICIPANT in .env (or pass --participant <name>).")
    if not VENV_PY.exists():
        print("Note: no .venv found - using this Python. Create it: python3 -m venv .venv && .venv/bin/pip install -r setup/requirements.txt")

    who = "reference solutions" if args.solutions else f"participants/{person}"
    print(f"Day {args.day} check - {who}")
    p = paths(args.solutions, person)
    {1: lambda: day1(p), 2: lambda: day2(p), 3: lambda: day3(p),
     4: lambda: day4(p, not args.no_build, args.deploy), 5: lambda: day5(p)}[args.day]()

    counts = {s: sum(1 for r in RESULTS if r[1] == s) for s in COLORS}
    line = (f"Day {args.day} {who}: {counts['PASS']} passed, {counts['FAIL']} failed, "
            f"{counts['SKIP']} skipped, {counts['MANUAL']} to check by hand")
    print("\n" + line)
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()
