# Lab 1 hints

Open one hint at a time.

<details><summary>Hint 1 - assume_role</summary>

`boto3.client("sts").assume_role(RoleArn=..., RoleSessionName=...)["Credentials"]` gives you
`AccessKeyId`, `SecretAccessKey`, `SessionToken`. Pass all three plus `region_name` to `boto3.Session(...)`.
Practice exercise `ex08_boto3_session.py` is the same thing.
</details>

<details><summary>Hint 2 - Converse request shape</summary>

```python
resp = client.converse(
    modelId=MODEL_ID,
    messages=[{"role": "user", "content": [{"text": question}]}],
    guardrailConfig=GUARDRAIL,
)
text = resp["output"]["message"]["content"][0]["text"]
```
</details>

<details><summary>Hint 3 - Strands</summary>

```python
from strands import Agent
from strands.models import BedrockModel
model = BedrockModel(model_id=MODEL_ID, boto_session=session,
                     guardrail_id=GUARDRAIL["guardrailIdentifier"], guardrail_version=GUARDRAIL["guardrailVersion"])
agent = Agent(model=model)
return str(agent(question))
```
Strands prints the streamed answer as well as returning it - that's expected.
</details>

<details><summary>Hint 4 - errors</summary>

See the error table in [docs/02-model-connection.md](../../docs/02-model-connection.md#common-errors).
A `ValidationException` about the model identifier usually means you need the inference profile ID, or the region is wrong.
</details>

<details><summary>Hint 5 - "explicit deny in a service control policy"</summary>

The call reached Bedrock without the guardrail. The model account only allows calls that pass its guardrail:
`GUARDRAIL_ID` and `GUARDRAIL_VERSION` come from `bootcamp.env` - check that you pass `guardrailConfig=GUARDRAIL`
(boto3) or `guardrail_id` / `guardrail_version` (Strands).
</details>
