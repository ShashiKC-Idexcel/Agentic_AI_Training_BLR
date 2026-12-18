"""Exercise 06 - configuration from environment variables (Day 1 homework, 🚫 Claude Code Off).

Agents read every ARN, URL and ID from the environment - never from code.

Run the checks:  pytest practice/tests/test_ex06.py -q
"""

from typing import Mapping

REQUIRED = ("CROSS_ACCOUNT_ROLE", "AWS_REGION", "MODEL_ID")


class ConfigError(Exception):
    pass


def load_config(env: Mapping[str, str]) -> dict:
    """Build the agent config from an environment mapping (pass os.environ in real code).

    Return:
      {"role_arn": ..., "region": ..., "model_id": ...,
       "los_base_url": <LOS_API_BASE_URL or None>,
       "timeout_seconds": <int(TIMEOUT_SECONDS) or 10>}

    Raise ConfigError naming ALL missing/empty required variables at once, e.g.
    "missing: AWS_REGION, MODEL_ID" - one error beats three restarts.
    Strip trailing "/" from the base URL.

    Hints: a list comprehension over REQUIRED; ", ".join(...); env.get(key) or default.
    """
    raise NotImplementedError("TODO - see the docstring above")


def mask(secret: str) -> str:
    """Make a secret safe to log: first 4 characters + "..." + "(<length> chars)".

    mask("eyJhbGciOi.payload.sig") -> "eyJh...(22 chars)"
    Secrets of 8 characters or fewer -> "****" (showing 4 of 8 gives away half).
    Empty / None -> "<empty>".
    """
    raise NotImplementedError("TODO - see the docstring above")
