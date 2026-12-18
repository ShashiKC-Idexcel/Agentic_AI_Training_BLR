"""Lab 1 - call the model in the model account from the POC account.

Run it from its folder:  cd daily-code/abhishek/day-01/code  then  python lab1_model.py
"""

import os

import boto3
from dotenv import find_dotenv, load_dotenv

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

ROLE_ARN = os.environ["CROSS_ACCOUNT_ROLE"]
REGION = os.environ["AWS_REGION"]
MODEL_ID = os.environ["MODEL_ID"]
SESSION_NAME = f"bootcamp-{os.environ.get('PARTICIPANT', 'lab1')}"
GUARDRAIL = {"guardrailIdentifier": os.environ["GUARDRAIL_ID"], "guardrailVersion": os.environ["GUARDRAIL_VERSION"]}


def model_account_session() -> boto3.Session:
    """Return a boto3 Session that holds credentials for CROSS_ACCOUNT_ROLE."""
    creds = boto3.client("sts").assume_role(
        RoleArn=ROLE_ARN,
        RoleSessionName=SESSION_NAME,
    )["Credentials"]
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=REGION,
    )


def ask_raw(session: boto3.Session, question: str) -> str:
    """Ask the model one question with the Bedrock Converse API and return the text."""
    client = session.client("bedrock-runtime")
    resp = client.converse(
        modelId=MODEL_ID,
        messages=[{"role": "user", "content": [{"text": question}]}],
        guardrailConfig=GUARDRAIL,
    )
    return resp["output"]["message"]["content"][0]["text"]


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
    agent = Agent(model=model)
    return str(agent(question))


if __name__ == "__main__":
    s = model_account_session()
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
    print("Strands      :", ask_strands(s, "In one sentence, what is collateral?"))
