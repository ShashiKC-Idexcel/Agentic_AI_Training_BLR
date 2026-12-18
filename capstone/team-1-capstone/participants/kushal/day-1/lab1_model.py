import os

import boto3
from dotenv import find_dotenv, load_dotenv

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

ROLE_ARN = os.environ["CROSS_ACCOUNT_ROLE"]
REGION = os.environ["AWS_REGION"]
MODEL_ID = os.environ["MODEL_ID"]

SESSION_NAME = f"bootcamp-{os.environ.get("PARTICIPANT", "lab1")}"
GUARDRAIL = {
    "guardrailIdentifier": os.environ["GUARDRAIL_ID"],
    "guardrailVersion": os.environ["GUARDRAIL_VERSION"],
}