# 02 - Connecting to the model (cross-account)

The model runs in a **separate model account**. Code in the POC agents account (your laptop, or the deployed Runtime)
reaches it by assuming a role there.

| | Account | ID |
|---|---|---|
| Your code runs in | Idexcel_Customers (POC agents) | 614414489128 |
| The model lives in | Los_Poc_Bedrock | 382773571874 |
| Model | Claude Sonnet 4.6, US cross-region inference profile | `us.anthropic.claude-sonnet-4-6` in `us-east-1` |

```
POC agents credentials ──sts:AssumeRole──► CROSS_ACCOUNT_ROLE (Los_Poc_Bedrock) ──► temporary creds ──► bedrock-runtime
```

## What has to be true

| Requirement | Where it lives |
|---|---|
| Caller is allowed `sts:AssumeRole` on the role | Your POC identity / the Runtime execution role |
| The role trusts the caller | Trust policy on the role in the model account |
| The role can invoke the model | Permission policy on the role |
| The model is enabled in that region | Bedrock model access in the model account |
| You use the right model ID / inference profile and region | `MODEL_ID`, `AWS_REGION` |
| **Every model call goes through the account's guardrail** - an organisation policy (SCP) denies Bedrock calls without it | `GUARDRAIL_ID`, `GUARDRAIL_VERSION`; passed as `guardrailConfig` (boto3) or `guardrail_id` / `guardrail_version` (Strands) |

## How the service repo does it

`los_agents_common/agentcore/bedrock_session.py` -> `get_bedrock_session()`:

- reads `CROSS_ACCOUNT_ROLE` from the environment (no role = use the default session),
- calls `sts.assume_role`,
- wraps the credentials so botocore **re-assumes automatically before they expire**,
- returns a `boto3.Session`, which is passed to Strands `BedrockModel(boto_session=...)`.

You will use the same idea in Lab 1. In the labs, keep it simple; in real agents, use the shared helper.

## Minimal shape (read, don't memorise)

```python
import boto3
from strands import Agent
from strands.models import BedrockModel

creds = boto3.client("sts").assume_role(RoleArn=ROLE_ARN, RoleSessionName="bootcamp-team-a")["Credentials"]
session = boto3.Session(
    aws_access_key_id=creds["AccessKeyId"],
    aws_secret_access_key=creds["SecretAccessKey"],
    aws_session_token=creds["SessionToken"],
    region_name=REGION,
)
agent = Agent(model=BedrockModel(model_id=MODEL_ID, boto_session=session))
print(agent("Say hello in five words."))
```

## Common errors

| Error | Usual cause |
|---|---|
| `AccessDenied ... sts:AssumeRole` | Role does not trust you, or you lack permission to assume it |
| `AccessDeniedException ... explicit deny in a service control policy` | The call didn't pass the guardrail - add `guardrailConfig` / `guardrail_id` + `guardrail_version` |
| `AccessDeniedException ... no identity-based policy allows` | Role lacks `bedrock:InvokeModel*` for that model, or model not enabled |
| `ValidationException ... model identifier is invalid` | Wrong model ID / needs an inference profile / wrong region |
| `ExpiredTokenException` | Temporary creds expired - re-assume (the shared helper does this for you) |
