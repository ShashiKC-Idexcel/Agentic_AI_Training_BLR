# Lab 2 hints

Open one at a time.

<details><summary>Hint 1 - a tool</summary>

```python
@tool
def get_loan(loan_id: str) -> dict:
    """Return one loan by its ID (format L-000). ..."""
    for loan in LOANS:
        ...
```
Strands builds the tool's input schema from the **type hints**, and its description from the **docstring**.
Practice `ex02` and `ex04` show how.
</details>

<details><summary>Hint 2 - reading the prompt file</summary>

`(Path(__file__).parent / "prompts" / "system_prompt.txt").read_text()`
</details>

<details><summary>Hint 3 - it picks the wrong tool</summary>

Fix the descriptions before touching the prompt. Each should say what it returns, what input it takes,
and when **not** to use it.
</details>

<details><summary>Hint 4 - it uses your default AWS credentials / AccessDenied</summary>

Pass `boto_session=model_account_session()` to `BedrockModel`. Without it, boto3 uses your POC agents
credentials directly, and the model isn't in that account.
</details>
