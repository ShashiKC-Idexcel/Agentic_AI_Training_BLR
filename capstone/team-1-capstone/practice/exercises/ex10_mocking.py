"""Exercise 10 - code that calls an API, testable without the API (Day 5, 🚫 Claude Code Off).

Write the function, then READ practice/tests/test_ex10.py - it shows how unittest.mock fakes the
HTTP client and checks what your code sent. That's how you'll test LOS tools.

Run the checks:  pytest practice/tests/test_ex10.py -q
"""


def get_entity_name(http, base_url: str, entity_id: str, token: str):
    """Return the entity's name from GET <base_url>/entities/<entity_id>.

    - `http` is anything with .get(url, headers=..., timeout=...) -> response (e.g. the requests module).
    - Send the token as the Authorization header; ALWAYS pass timeout=10.
    - 200 -> response.json()["name"]
    - 404 -> None
    - anything else -> raise RuntimeError(f"LOS error {status}")
    """
    raise NotImplementedError("TODO - see the docstring above")
