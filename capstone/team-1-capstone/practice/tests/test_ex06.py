import pytest
from load_helper import load

m = load("ex06_env_config")

ENV = {"CROSS_ACCOUNT_ROLE": "arn:aws:iam::111111111111:role/x", "AWS_REGION": "us-east-1",
       "MODEL_ID": "us.anthropic.claude-sonnet-4-6"}


def test_load_config_defaults():
    assert m.load_config(ENV) == {"role_arn": ENV["CROSS_ACCOUNT_ROLE"], "region": "us-east-1",
                                  "model_id": ENV["MODEL_ID"], "los_base_url": None, "timeout_seconds": 10}


def test_load_config_optional_values():
    cfg = m.load_config({**ENV, "LOS_API_BASE_URL": "https://los.example/api/", "TIMEOUT_SECONDS": "30"})
    assert cfg["los_base_url"] == "https://los.example/api"
    assert cfg["timeout_seconds"] == 30


def test_load_config_reports_all_missing():
    with pytest.raises(m.ConfigError) as err:
        m.load_config({"CROSS_ACCOUNT_ROLE": "x", "AWS_REGION": ""})
    assert "AWS_REGION" in str(err.value) and "MODEL_ID" in str(err.value)


@pytest.mark.parametrize("secret,expected", [("eyJhbGciOi.payload.sig", "eyJh...(22 chars)"),
                                             ("short", "****"), ("", "<empty>"), (None, "<empty>")])
def test_mask(secret, expected):
    assert m.mask(secret) == expected
