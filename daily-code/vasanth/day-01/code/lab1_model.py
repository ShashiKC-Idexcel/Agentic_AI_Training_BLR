"""Lab 1 - call the model in the model account from the POC account.

Run it from its folder:  cd participants/<YOUR_NAME>/day-1  then  python lab1_model.py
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
# Every call passes it: guardrailConfig=GUARDRAIL (boto3) or guardrail_id / guardrail_version (Strands).
GUARDRAIL = {"guardrailIdentifier": os.environ["GUARDRAIL_ID"], "guardrailVersion": os.environ["GUARDRAIL_VERSION"]}


def model_account_session() -> boto3.Session:
    """Return a boto3 Session that holds credentials for CROSS_ACCOUNT_ROLE."""
    # TODO 1: call sts assume_role with ROLE_ARN and SESSION_NAME,
    #         then build a boto3.Session from the returned Credentials and REGION.
    creds = boto3.client("sts").assume_role(RoleArn=ROLE_ARN, RoleSessionName=SESSION_NAME)["Credentials"]
    return boto3.Session(aws_access_key_id=creds.get('AccessKeyId'), aws_secret_access_key=creds.get('SecretAccessKey'), aws_session_token=creds.get('SessionToken'), region_name=REGION)


def ask_raw(session: boto3.Session, question: str) -> str:
    """Ask the model one question with the Bedrock Converse API and return the text."""
    # TODO 2: create a bedrock-runtime client from the session and call converse()
    #         with MODEL_ID, one user message and guardrailConfig=GUARDRAIL; return the answer text.
    session = model_account_session()
    client = session.client(service_name="bedrock-runtime")
    resp = client.converse(
        modelId=MODEL_ID,
        messages=[{"role": "user", "content": [{"text": question}]}],
        guardrailConfig=GUARDRAIL,
    )
    content = resp["output"]["message"]["content"]
    answer = []
    for i in content:
        if "text" in i:
            answer.append(i["text"])

    return " ".join(answer)


def ask_strands(session: boto3.Session, question: str) -> str:
    """Ask the same question through a Strands Agent backed by BedrockModel."""
    # TODO 3: build BedrockModel(model_id=MODEL_ID, boto_session=session,
    #         guardrail_id=GUARDRAIL["guardrailIdentifier"], guardrail_version=GUARDRAIL["guardrailVersion"]),
    #         wrap it in strands.Agent, call it, and return str(result).
    session = model_account_session()
    from strands import Agent
    from strands.models import BedrockModel
    model = BedrockModel(model_id=MODEL_ID, boto_session=session,
                         guardrail_id=GUARDRAIL["guardrailIdentifier"], guardrail_version=GUARDRAIL["guardrailVersion"])
    agent = Agent(model=model)
    return str(agent(question))


if __name__ == "__main__":
    s = model_account_session()
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
    print("-------")
    print("Strands :", end=" ")
    print(ask_strands(s, "In one sentence, what is collateral?"))