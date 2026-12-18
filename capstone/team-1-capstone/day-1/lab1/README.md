# Lab 1 - Connect to the model (cross-account) - 45 min

**Claude Code: 🚫 Off.** You type this yourself - it's the most important connection of the week.

**Goal:** from the POC agents account, assume the cross-account role in Los_Poc_Bedrock and get an answer from
Claude Sonnet 4.6 - first with raw boto3, then through a Strands `BedrockModel`.

## Steps

1. Confirm who you are:
   ```bash
   aws sso login --profile poc-agents
   aws sts get-caller-identity          # Account must be 614414489128
   ```
2. **Predict** (write it down): which credentials will the Bedrock call use - yours, or the role's? Which account will it be billed in?
3. Create `participants/<YOUR_NAME>/day-1/lab1_model.py` from the [starter code](#starter-code) below and complete the three TODOs.
   Use [hints.md](hints.md) one hint at a time.
   Practice `ex08_boto3_session.py` is the same pattern without AWS.
4. Run it from its folder:
   ```bash
   cd participants/<YOUR_NAME>/day-1
   python lab1_model.py
   ```
5. **Break it on purpose**, one at a time - predict the error first, then run. Add the wrong value as a line in
   **your own `.env`** (your `.env` wins over the shared `bootcamp.env`, so never edit that):
   - wrong role ARN: `CROSS_ACCOUNT_ROLE=` the real ARN with one character changed
   - wrong region: `AWS_REGION=us-west-2`
   - model ID without the `us.` prefix: `MODEL_ID=anthropic.claude-sonnet-4-6`

   Delete each line again afterwards.

## Done when

- [ ] "raw Converse" and "Strands" both print an answer
- [ ] You recorded the three errors from step 5 and what each means
- [ ] Checkpoint answered

## Checkpoint (in `participants/<YOUR_NAME>/notes/day-1.md`, no Claude Code)

1. Draw the call: your laptop -> STS -> role in which account -> Bedrock. Which credentials are used at each arrow?
2. What did your prediction in step 2 get right or wrong?
3. Why does the deployed agent need the role too, even though you could log in to the Bedrock account directly with SSO?

## Starter code

Save as `participants/<YOUR_NAME>/day-1/lab1_model.py` and fill in the TODOs.

```python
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
    raise NotImplementedError


def ask_raw(session: boto3.Session, question: str) -> str:
    """Ask the model one question with the Bedrock Converse API and return the text."""
    # TODO 2: create a bedrock-runtime client from the session and call converse()
    #         with MODEL_ID, one user message and guardrailConfig=GUARDRAIL; return the answer text.
    raise NotImplementedError


def ask_strands(session: boto3.Session, question: str) -> str:
    """Ask the same question through a Strands Agent backed by BedrockModel."""
    # TODO 3: build BedrockModel(model_id=MODEL_ID, boto_session=session,
    #         guardrail_id=GUARDRAIL["guardrailIdentifier"], guardrail_version=GUARDRAIL["guardrailVersion"]),
    #         wrap it in strands.Agent, call it, and return str(result).
    raise NotImplementedError


if __name__ == "__main__":
    s = model_account_session()
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
    print("Strands      :", ask_strands(s, "In one sentence, what is collateral?"))
```
