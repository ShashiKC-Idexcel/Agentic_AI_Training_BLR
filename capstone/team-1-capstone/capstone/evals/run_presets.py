"""Run the eval presets against your DEPLOYED agent and report each answer.

    python evals/run_presets.py                    # read-only presets
    python evals/run_presets.py --include-writes   # also the write presets (POC test tenant only - creates records)
    python evals/run_presets.py --only p3 w2       # just these

Same wiring as invoke.py: TEAM_PREFIX from config.env, TENANT_TOKEN from your .env, AWS_REGION /
AWS_PROFILE from bootcamp.env. A preset's turns run in one session, in order. The expect_any /
expect_none checks are a quick signal only - read the printed answers to judge the behaviour.
"""

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import boto3
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
CAPSTONE = HERE.parent
load_dotenv(CAPSTONE / "config.env")
BOOTCAMP = next(p for p in HERE.parents if (p / "setup" / "check_setup.py").exists())
load_dotenv(BOOTCAMP / ".env")
load_dotenv(BOOTCAMP / "bootcamp.env")

CONFIG = CAPSTONE / "eval_configs" / "relationship_capstone_agent.json"


def agent_runtime_arn(region: str, stack: str) -> str:
    outputs = boto3.client("cloudformation", region_name=region).describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == "AgentRuntimeArn")


def ask(client, arn: str, prompt: str, token: str, session_id: str) -> str:
    """One turn; returns the answer text (chunks joined), errors marked."""
    payload = {"prompt": prompt, "authToken": token, "sessionId": session_id}
    response = client.invoke_agent_runtime(agentRuntimeArn=arn, runtimeSessionId=session_id,
                                           qualifier="DEFAULT", payload=json.dumps(payload).encode())
    answer = []
    for line in response["response"].iter_lines():
        text = line.decode("utf-8").strip().removeprefix("data:").strip()
        if not text:
            continue
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            answer.append(text)
            continue
        if isinstance(event, dict) and event.get("type") == "chunk":
            answer.append(event.get("content", ""))
        elif isinstance(event, dict) and event.get("type") == "error":
            answer.append(f"[error] {event.get('content', '')}")
    return "".join(answer).strip()


def check(answer: str, preset: dict) -> list[str]:
    low = answer.lower()
    problems = []
    if preset.get("expect_any") and not any(s.lower() in low for s in preset["expect_any"]):
        problems.append(f"none of {preset['expect_any']} in the answer")
    problems += [f"'{s}' in the answer" for s in preset.get("expect_none", []) if s.lower() in low]
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-writes", action="store_true", help="also run presets that write to LOS")
    parser.add_argument("--only", nargs="*", help="preset ids to run")
    args = parser.parse_args()

    token = os.environ.get("TENANT_TOKEN", "")
    if not token:
        raise SystemExit("TENANT_TOKEN is not set (bootcamp .env).")
    region = os.environ["AWS_REGION"]
    team = os.environ["TEAM_PREFIX"]
    arn = agent_runtime_arn(region, f"{team}-capstone")
    client = boto3.client("bedrock-agentcore", region_name=region)

    presets = [p for p in json.loads(CONFIG.read_text())["presets"] if p.get("enabled", True)]
    if args.only:
        presets = [p for p in presets if p["id"] in args.only]
    failed = 0
    for preset in presets:
        if preset.get("writes") and not args.include_writes:
            print(f"--- {preset['id']} {preset['name']}: SKIPPED (writes; use --include-writes)\n")
            continue
        session_id = f"{team}-eval-{preset['id']}-{uuid.uuid4()}"
        print(f"=== {preset['id']} {preset['name']}  (session {session_id})")
        print(f"expected: {preset['expected_behaviour']}")
        answer = ""
        for turn in preset["turns"]:
            answer = ask(client, arn, turn, token, session_id)
            print(f"\n> {turn}\n{answer}")
        problems = check(answer, preset)
        failed += bool(problems)
        print(f"\nresult: {'CHECK FAILED - ' + '; '.join(problems) if problems else 'checks passed'}")
        if preset.get("cleanup"):
            print(f"cleanup: {preset['cleanup']}")
        print()
    print(f"{len(presets)} presets, {failed} with failed checks")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
