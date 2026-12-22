"""Lab 1 - connect to the model: STS cross-account role, raw Converse, and a Strands agent.

    python lab1_model.py
"""

import os

import boto3
from dotenv import find_dotenv, load_dotenv
from strands import Agent
from strands.models import BedrockModel

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

ROLE_ARN = os.environ["CROSS_ACCOUNT_ROLE"]
REGION = os.environ["AWS_REGION"]
MODEL_ID = os.environ["MODEL_ID"]
SESSION_NAME = f"bootcamp-{os.environ.get('PARTICIPANT', 'lab1')}"

# The model account only allows model calls that go through its Bedrock guardrail (an organisation policy).
# Every call passes it: guardrailConfig=GUARDRAIL (boto3) or guardrail_id / guardrail_version (Strands).
GUARDRAIL = {"guardrailIdentifier": os.environ["GUARDRAIL_ID"], "guardrailVersion": os.environ["GUARDRAIL_VERSION"]}

HINT = "MODEL_ID, AWS_REGION, GUARDRAIL_ID, GUARDRAIL_VERSION come from bootcamp.env - tell the trainer"


def model_account_session() -> boto3.Session:
    """Return a boto3 Session that holds credentials for CROSS_ACCOUNT_ROLE."""
    try:
        creds = boto3.Session(region_name=REGION).client("sts").assume_role(
            RoleArn=ROLE_ARN, RoleSessionName=SESSION_NAME
        )["Credentials"]
    except Exception as exc:  # noqa: BLE001
        print(f"assume cross-account role: {exc} - tell the trainer, the model role may not trust you yet")
        raise
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=REGION,
    )


def ask_raw(session: boto3.Session, question: str) -> str:
    """Ask the model one question with the Bedrock Converse API and return the text."""
    client = session.client("bedrock-runtime")
    try:
        resp = client.converse(
            modelId=MODEL_ID,
            messages=[{"role": "user", "content": [{"text": question}]}],
            inferenceConfig={"maxTokens": 1024},
            guardrailConfig=GUARDRAIL,   # the model account only allows calls through its guardrail
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Bedrock call: {exc} - {HINT}")
        raise
    return resp["output"]["message"]["content"][0]["text"].strip()


def ask_strands(session: boto3.Session, question: str) -> str:
    """Ask the same question through a Strands Agent backed by BedrockModel."""
    model = BedrockModel(
        model_id=MODEL_ID,
        boto_session=session,
        guardrail_id=GUARDRAIL["guardrailIdentifier"],
        guardrail_version=GUARDRAIL["guardrailVersion"],
    )
    try:
        return str(Agent(model=model)(question))
    except Exception as exc:  # noqa: BLE001
        print(f"Bedrock call: {exc} - {HINT}")
        raise


if __name__ == "__main__":
    print(f"session: {SESSION_NAME}")
    print(f"guardrail: {GUARDRAIL['guardrailIdentifier']} v{GUARDRAIL['guardrailVersion']}")
    s = model_account_session()
    print("assumed the cross-account model role")
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
    print("Strands      :", ask_strands(s, "In one sentence, what is collateral?"))
