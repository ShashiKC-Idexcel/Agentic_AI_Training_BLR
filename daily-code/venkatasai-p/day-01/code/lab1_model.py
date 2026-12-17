"""Lab 1 - call the model in the model account from the POC account.

Run it from its folder:  cd participants/venkatasai/day-1  then  python lab1_model.py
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

# The model account only allows model calls that go through its Bedrock guardrail.
# Every call passes it: guardrailConfig=GUARDRAIL (boto3) or guardrail_id/guardrail_version (Strands).
GUARDRAIL = {
    "guardrailIdentifier": os.environ["GUARDRAIL_ID"],
    "guardrailVersion": os.environ["GUARDRAIL_VERSION"],
}


def model_account_session() -> boto3.Session:
    """Return a boto3 Session that holds temporary credentials for CROSS_ACCOUNT_ROLE.

    How it works:
    - We call STS (Security Token Service) in OUR account (614414489128)
    - STS gives us temporary creds (AccessKeyId + SecretAccessKey + SessionToken)
      that have the permissions of the role in the MODEL account (382773571874)
    - We wrap those into a boto3.Session so any client we create (bedrock-runtime)
      automatically uses those cross-account credentials
    """
    # Step 1: call STS to assume the role in the model account
    sts_client = boto3.client("sts")
    assumed = sts_client.assume_role(
        RoleArn=ROLE_ARN,
        RoleSessionName=SESSION_NAME,
    )

    # Step 2: extract the temporary credentials from the response
    creds = assumed["Credentials"]

    # Step 3: build a boto3 Session with those temp creds + our region
    session = boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=REGION,
    )

    return session


def ask_raw(session: boto3.Session, question: str) -> str:
    """Ask the model one question using the raw Bedrock Converse API.

    How it works:
    - We create a bedrock-runtime client FROM the cross-account session
      (so the call is billed to the model account, not ours)
    - We call converse() with the message in the shape Bedrock expects
    - We MUST include guardrailConfig — the model account has an SCP
      (org policy) that blocks ALL Bedrock calls without a guardrail
    - We extract the answer text from the nested response structure
    """
    # Create the Bedrock client using the cross-account session
    client = session.client("bedrock-runtime")

    # Call the Converse API
    response = client.converse(
        modelId=MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": [{"text": question}],
            }
        ],
        guardrailConfig=GUARDRAIL,  # required — without this you get AccessDenied
    )

    # Extract the answer text from the nested response
    # response["output"]["message"]["content"] is a list of content blocks
    text = response["output"]["message"]["content"][0]["text"]
    return text


def ask_strands(session: boto3.Session, question: str) -> str:
    """Ask the same question through a Strands Agent backed by BedrockModel.

    How it works:
    - BedrockModel wraps the boto3 session and handles the Bedrock API calls
    - Agent wraps BedrockModel and runs the agent loop for us
    - We pass the guardrail directly to BedrockModel so every call includes it
    - Strands also prints the streamed answer as it arrives — that's expected
    """
    from strands import Agent
    from strands.models import BedrockModel

    # Build the model — pass the cross-account session and guardrail
    model = BedrockModel(
        model_id=MODEL_ID,
        boto_session=session,
        guardrail_id=GUARDRAIL["guardrailIdentifier"],
        guardrail_version=GUARDRAIL["guardrailVersion"],
    )

    # Wrap the model in an Agent (manages the agent loop)
    agent = Agent(model=model)

    # Call the agent and return the result as a string
    result = agent(question)
    return str(result)


if __name__ == "__main__":
    s = model_account_session()
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
    print("Strands      :", ask_strands(s, "In one sentence, what is collateral?"))
