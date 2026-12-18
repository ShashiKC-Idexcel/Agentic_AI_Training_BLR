# Errors

## Wrong role ARN

Used arn:aws:iam::<model-account-id>:role/Los-Poc-Bedrock-CrssAcc-Rolee

### Response

`
Traceback (most recent call last):
File "lab1_model.py", line 60, in <module>
s = model_account_session()
File "lab1_model.py", line 27, in model_account_session
creds = boto3.client("sts").assume_role(RoleArn=ROLE_ARN, RoleSessionName=SESSION_NAME)["Credentials"]
File ".venv/lib/python3.13/site-packages/botocore/client.py", line 612, in _api_call
return self._make_api_call(operation_name, kwargs)
File ".venv/lib/python3.13/site-packages/botocore/context.py", line 123, in wrapper
return func(*args, **kwargs)
File ".venv/lib/python3.13/site-packages/botocore/client.py", line 1100, in _make_api_call
raise error_class(parsed_response, operation_name)
botocore.exceptions.ClientError: An error occurred (AccessDenied) when calling the AssumeRole operation: User: arn:aws:sts::<poc-account-id>:assumed-role/<your-sso-role>/<your-email> is not authorized to perform: sts:AssumeRole on resource: arn:aws:iam::<model-account-id>:role/Los-Poc-Bedrock-CrssAcc-Rolee
`

## Wrong Region

Used us-east-2

### Response

`
Traceback (most recent call last):
File "lab1_model.py", line 61, in <module>
print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
File "lab1_model.py", line 37, in ask_raw
resp = client.converse(
modelId=MODEL_ID,
messages=[{"role": "user", "content": [{"text": question}]}],
guardrailConfig=GUARDRAIL,
)
File ".venv/lib/python3.13/site-packages/botocore/client.py", line 612, in _api_call
return self._make_api_call(operation_name, kwargs)
File ".venv/lib/python3.13/site-packages/botocore/context.py", line 123, in wrapper
return func(*args, **kwargs)
File ".venv/lib/python3.13/site-packages/botocore/client.py", line 1100, in _make_api_call
raise error_class(parsed_response, operation_name)
botocore.errorfactory.ValidationException: An error occurred (ValidationException) when calling the Converse operation: The guardrail identifier or version provided in the request does not exist.
`

## Wrong Model ID

Used anthropic.claude-sonnet-4-6

### Response

`
Traceback (most recent call last):
  File "lab1_model.py", line 61, in <module>
    print("raw Converse :", ask_raw(s, "In one sentence, what is a loan covenant?"))
  File "lab1_model.py", line 37, in ask_raw
    resp = client.converse(
        modelId=MODEL_ID,
        messages=[{"role": "user", "content": [{"text": question}]}],
        guardrailConfig=GUARDRAIL,
    )
  File ".venv/lib/python3.13/site-packages/botocore/client.py", line 612, in _api_call
    return self._make_api_call(operation_name, kwargs)
  File ".venv/lib/python3.13/site-packages/botocore/context.py", line 123, in wrapper
    return func(*args, **kwargs)
  File ".venv/lib/python3.13/site-packages/botocore/client.py", line 1100, in _make_api_call
    raise error_class(parsed_response, operation_name)
botocore.errorfactory.ValidationException: An error occurred (ValidationException) when calling the Converse operation: Invocation of model ID anthropic.claude-sonnet-4-6 with on-demand throughput isn’t supported. Retry your request with the ID or ARN of an inference profile that contains this model.
`