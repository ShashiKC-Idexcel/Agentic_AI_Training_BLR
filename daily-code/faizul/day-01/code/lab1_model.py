"""Lab 1 - call the model in the model account from the POC account.

Run it from its folder:  cd participants/faizul/day-1  then  python lab1_model.py
"""

import os

import boto3
from dotenv import find_dotenv, load_dotenv

load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region

ROLE_ARN = os.environ["CROSS_ACCOUNT_ROLE"]
REGION = os.environ["AWS_REGION"]
MODEL_ID = os.environ["MODEL_ID"]
SESSION_NAME = f"bootcamp-{os.environ.get('PARTICIPANT', 'lab1')}"
# The model account only allows model calls that go through its Bedrock guardrail (an organisation policy).
GUARDRAIL = {"guardrailIdentifier": os.environ["GUARDRAIL_ID"], "guardrailVersion": os.environ["GUARDRAIL_VERSION"]}


def model_account_session() -> boto3.Session:
    """Return a boto3 Session that holds credentials for CROSS_ACCOUNT_ROLE."""
    sts = boto3.Session(profile_name=os.environ.get("AWS_PROFILE"), region_name=REGION).client("sts")
    creds = sts.assume_role(RoleArn=ROLE_ARN, RoleSessionName=SESSION_NAME)["Credentials"]
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=REGION,
    )


def ask_raw(session: boto3.Session, question: str) -> str:
    """Ask the model one question with the Bedrock Converse API and return the text."""
    client = session.client("bedrock-runtime")
    response = client.converse(
        modelId=MODEL_ID,
        messages=[{"role": "user", "content": [{"text": question}]}],
        guardrailConfig=GUARDRAIL,
    )
    return response["output"]["message"]["content"][0]["text"]


def ask_strands(session: boto3.Session, question: str) -> str:
    """Ask the same question through a Strands Agent backed by BedrockModel."""
    from strands import Agent
    from strands.models import BedrockModel

    model = BedrockModel(
        model_id=MODEL_ID,
        boto_session=session,
        guardrail_id=GUARDRAIL["guardrailIdentifier"],
        guardrail_version=GUARDRAIL["guardrailVersion"],
    )
    result = Agent(model=model)(question)
    return str(result)


if __name__ == "__main__":
    s = model_account_session()
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
    print("Strands      :", ask_strands(s, "In one sentence, what is collateral?"))
