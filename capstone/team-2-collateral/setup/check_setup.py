"""Check that this laptop can reach the POC account and the cross-account model.

Run from the repo root:  python setup/check_setup.py
"""

import os
import sys
from pathlib import Path
from typing import NoReturn

GREEN, RED, RESET = "\033[32m", "\033[31m", "\033[0m"
REQUIRED_ENV = ("AWS_REGION", "CROSS_ACCOUNT_ROLE", "MODEL_ID", "GUARDRAIL_ID", "GUARDRAIL_VERSION", "PARTICIPANT", "TEAM_PREFIX")


def ok(msg: str) -> None:
    print(f"{GREEN}PASS{RESET} {msg}")


def fail(msg: str, fix: str) -> NoReturn:
    print(f"{RED}FAIL{RESET} {msg}\n     fix: {fix}")
    sys.exit(1)


def check_python() -> None:
    if sys.version_info < (3, 11):
        fail(f"Python {sys.version.split()[0]}", "use Python 3.11+ (3.13 matches the service repo)")
    missing = []
    for mod in ("boto3", "strands", "mcp", "dotenv", "pytest"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        fail(f"missing packages: {', '.join(missing)}", "pip install -r setup/requirements.txt (inside .venv)")
    ok(f"Python {sys.version.split()[0]} and packages")


def check_env() -> None:
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parent.parent
    env_file = root / ".env"
    if not env_file.exists():
        fail(".env not found", "cp setup/env.example .env and fill in PARTICIPANT and TEAM_PREFIX")
    if not (root / "bootcamp.env").exists():
        fail("bootcamp.env not found", "it comes with the repo - pull the latest version")
    load_dotenv(env_file)                  # your own values
    load_dotenv(root / "bootcamp.env")     # shared settings (role, model, guardrail, region)
    missing = [k for k in REQUIRED_ENV if not os.environ.get(k)]
    if missing:
        fail(f"settings missing: {', '.join(missing)}", "PARTICIPANT / TEAM_PREFIX go in your .env; the rest is in bootcamp.env (ask the trainer)")
    ok("settings present (.env + bootcamp.env)")


def check_identity():
    import boto3

    session = boto3.Session(region_name=os.environ["AWS_REGION"])
    try:
        ident = session.client("sts").get_caller_identity()
    except Exception as exc:  # noqa: BLE001 - any failure here means "not logged in"
        fail(f"POC identity: {exc}", "aws sso login --profile $AWS_PROFILE, or ask the trainer for access")
    ok(f"POC identity: {ident['Arn'].split(':')[-1]}")
    return session


def check_assume_role(session):
    import boto3

    try:
        creds = session.client("sts").assume_role(
            RoleArn=os.environ["CROSS_ACCOUNT_ROLE"], RoleSessionName=f"bootcamp-{os.environ['PARTICIPANT']}"
        )["Credentials"]
    except Exception as exc:  # noqa: BLE001
        fail(f"assume cross-account role: {exc}", "tell the trainer - the model role may not trust you yet")
    ok("assumed the cross-account model role")
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=os.environ["AWS_REGION"],
    )


def check_model(model_session) -> None:
    client = model_session.client("bedrock-runtime")
    try:
        resp = client.converse(
            modelId=os.environ["MODEL_ID"],
            messages=[{"role": "user", "content": [{"text": "Reply with the single word: ready"}]}],
            inferenceConfig={"maxTokens": 10},
            # the model account only allows calls through its guardrail
            guardrailConfig={"guardrailIdentifier": os.environ["GUARDRAIL_ID"], "guardrailVersion": os.environ["GUARDRAIL_VERSION"]},
        )
    except Exception as exc:  # noqa: BLE001
        fail(f"Bedrock call: {exc}", "MODEL_ID, AWS_REGION, GUARDRAIL_ID, GUARDRAIL_VERSION come from bootcamp.env - tell the trainer")
    text = resp["output"]["message"]["content"][0]["text"].strip()
    ok(f"Bedrock answered: {text!r}")


if __name__ == "__main__":
    check_python()
    check_env()
    poc = check_identity()
    model = check_assume_role(poc)
    check_model(model)
    print(f"\n{GREEN}All checks passed - ready for Day 1.{RESET}")
