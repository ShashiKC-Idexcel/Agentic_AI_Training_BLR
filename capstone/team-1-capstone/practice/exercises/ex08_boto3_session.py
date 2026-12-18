"""Exercise 08 - boto3 sessions from assumed-role credentials (Day 1, 🚫 Claude Code Off).

Exactly what Lab 1 does to reach Sonnet 4.6 in the Los_Poc_Bedrock account - here without AWS
(the test fakes STS).

Run the checks:  pytest practice/tests/test_ex08.py -q
"""

import boto3


def session_from_credentials(creds: dict, region: str) -> boto3.Session:
    """Build a boto3.Session from an STS Credentials dict:
    {"AccessKeyId": ..., "SecretAccessKey": ..., "SessionToken": ..., "Expiration": ...}

    Hints: boto3.Session(aws_access_key_id=..., aws_secret_access_key=..., aws_session_token=..., region_name=...)
    """
    raise NotImplementedError("TODO - see the docstring above")


def assume_role_session(sts_client, role_arn: str, session_name: str, region: str) -> boto3.Session:
    """Assume role_arn with the given STS client and return a Session holding the role's credentials.

    The STS client is passed in (instead of created here) so tests can fake it - the same reason
    the service repo's helpers take clients and sessions as parameters.

    Hints: sts_client.assume_role(RoleArn=..., RoleSessionName=...)["Credentials"]; reuse session_from_credentials.
    """
    raise NotImplementedError("TODO - see the docstring above")
