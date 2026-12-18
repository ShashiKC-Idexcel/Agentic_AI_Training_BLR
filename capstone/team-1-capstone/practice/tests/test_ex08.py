import datetime

import boto3
from botocore.stub import Stubber
from load_helper import load

m = load("ex08_boto3_session")

CREDS = {"AccessKeyId": "ASIAEXAMPLEKEY000001", "SecretAccessKey": "secret-example",
         "SessionToken": "token-example", "Expiration": datetime.datetime(2030, 1, 1)}


def test_session_from_credentials():
    s = m.session_from_credentials(CREDS, "us-east-1")
    c = s.get_credentials()
    assert (c.access_key, c.secret_key, c.token) == ("ASIAEXAMPLEKEY000001", "secret-example", "token-example")
    assert s.region_name == "us-east-1"


def test_assume_role_session_uses_sts():
    sts = boto3.client("sts", region_name="us-east-1", aws_access_key_id="x", aws_secret_access_key="y")
    role = "arn:aws:iam::111111111111:role/example-model-role"
    with Stubber(sts) as stub:
        stub.add_response(
            "assume_role",
            {"Credentials": CREDS, "AssumedRoleUser": {"AssumedRoleId": "AROAEXAMPLE:bootcamp", "Arn": role + "/bootcamp"}},
            {"RoleArn": role, "RoleSessionName": "bootcamp"},
        )
        s = m.assume_role_session(sts, role, "bootcamp", "us-east-1")
        stub.assert_no_pending_responses()
    assert s.get_credentials().access_key == "ASIAEXAMPLEKEY000001"
