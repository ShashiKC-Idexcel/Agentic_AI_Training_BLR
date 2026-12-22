
import os

import boto3
from dotenv import find_dotenv, load_dotenv

from strands import Agent
from strands.models import BedrockModel


# Load environment variables
load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))


ROLE_ARN = os.environ["CROSS_ACCOUNT_ROLE"]
REGION = os.environ["AWS_REGION"]
MODEL_ID = os.environ["MODEL_ID"]
SESSION_NAME = f"bootcamp-{os.environ.get('PARTICIPANT', 'lab1')}"
# The model account only allows model calls that go through its Bedrock guardrail (an organisation policy).
# Every call passes it: guardrailConfig=GUARDRAIL (boto3) or guardrail_id / guardrail_version (Strands).
GUARDRAIL = {"guardrailIdentifier": os.environ["GUARDRAIL_ID"], "guardrailVersion": os.environ["GUARDRAIL_VERSION"]}


def model_account_session() -> boto3.Session:
    """ Return a boto3 Session that holds credentials for CROSS_ACCOUNT_ROLE. """

    # TODO 1: Assume cross-account IAM role
    sts_client = boto3.client("sts", region_name=REGION)

    response = sts_client.assume_role(
        RoleArn=ROLE_ARN,
        RoleSessionName=SESSION_NAME
    )

    credentials = response["Credentials"]

    # Create a session using assumed role credentials
    session = boto3.Session(
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
        region_name=REGION
    )
    
    return session


def ask_raw(session: boto3.Session, question: str) -> str:
    """ Ask the model using Bedrock Converse API. """

    # TODO 2: Create Bedrock Runtime client
    bedrock_client = session.client(
        "bedrock-runtime",
        region_name=REGION
    )

    response = bedrock_client.converse(
        modelId=MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "text": question
                    }
                ]
            }
        ],
        guardrailConfig=GUARDRAIL
    )

    # Extract model response
    answer = response["output"]["message"]["content"][0]["text"]

    return answer


def ask_strands(session: boto3.Session, question: str) -> str:
    """ Ask the same question through a Strands Agent backed by BedrockModel. """

    # TODO 3: Configure BedrockModel with Guardrail
    bedrock_model = BedrockModel(
        model_id=MODEL_ID,
        boto_session=session,
        guardrail_id=GUARDRAIL["guardrailIdentifier"],
        guardrail_version=GUARDRAIL["guardrailVersion"]
    )

    # Create Strands Agent
    agent = Agent(
        model=bedrock_model
    )

    # Invoke agent
    result = agent(question)

    return str(result)


if __name__ == "__main__":
    s = model_account_session()
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
    print("Strands      :", ask_strands(s, "In one sentence, what is collateral?"))
