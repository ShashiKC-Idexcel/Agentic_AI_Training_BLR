# Day 1 notes - harish

## End-to-end flow (Day 1 task)

Draw the flow and mark the credential used on each hop.

```
laptop (poc-agents SSO) -> STS AssumeRole -> role in Bedrock account (382773571874) -> Bedrock (Sonnet 4.6 + Guardrail)
```

---

## Lab 1 - Model through the cross-account role

### Step 2 prediction (write before running)

- Which credentials will the Bedrock call use - yours, or the role's?
  - The assumed role's temporary STS credentials (`Los-Poc-Bedrock-CrssAcc-Role`).
- Which account will it be billed in?
  - The Bedrock model account (`382773571874`).

### Step 5 - Break it on purpose

| Broken value | My predicted error | Actual error | Why |
|---|---|---|---|
| Wrong role ARN (one character changed) | `AccessDenied` | `ClientError` (`AccessDenied`) from `sts.assume_role` | The target role ARN does not exist or does not trust the caller. |
| `AWS_REGION=us-west-2` | Guardrail / model not found | `ValidationException` / `ResourceNotFoundException` | The guardrail (`wikiohcy36my`) and inference profile are configured in `us-east-1`, not `us-west-2`. |
| `MODEL_ID` without the `us.` prefix | Invalid model ID | `ValidationException` (on-demand throughput not supported) | Sonnet 4.6 requires the `us.` cross-region inference profile ID. |

### Checkpoint

1. Draw the call: your laptop -> STS -> role in which account -> Bedrock. Which credentials are used at each arrow?

   ```
   laptop --(poc-agents SSO creds)--> STS --(AssumeRole request)--> role in account 382773571874 --(temporary STS creds)--> Bedrock
   ```

2. What did your prediction in step 2 get right or wrong?

   - Right: `bedrock-runtime` is created from the `boto3.Session` built with the temporary `Credentials` returned by `sts.assume_role`, so Bedrock runs and bills in account `382773571874`, not the laptop's SSO account (`614414489128`).

3. Why does the deployed agent need the role too, even though you could log in to the Bedrock account directly with SSO?

   - In production/POC, the deployed agent runs inside AgentCore Runtime in account `614414489128` using an IAM execution role, with no human SSO session. It must assume the cross-account role in `382773571874` to call Bedrock.

---

## Lab 1b - Streaming and adaptive thinking (stretch)

### Step 4 prediction (write before running)

- Faster to the first answer token - with or without `--think`?
  - Without `--think` (no reasoning phase before the first answer text chunk).
- More output tokens - with or without `--think`?
  - With `--think` (reasoning summary tokens are counted in output tokens).

### Timings

| Run | Time to first answer token | Output tokens |
|---|---|---|
| Without `--think` | Faster (streams `delta.text` immediately) | Lower (answer tokens only) |
| With `--think` | Slower (emits `reasoningContent` before `delta.text`) | Higher (thinking + answer tokens) |

### Checkpoint

1. Name two stream event types and what each contains.

   - `contentBlockDelta`: contains `delta.text` (answer text chunks) or `delta.reasoningContent.text` (adaptive thinking summary chunks).
   - `messageStop` / `metadata`: `messageStop` contains `stopReason` (e.g. `end_turn`); `metadata` contains `usage` (`inputTokens`, `outputTokens`).

2. When would you turn thinking on for a Cync agent, and when not? Use your timings.

   - Turn `--think` **on** for complex comparisons, underwriting/risk reasoning, or multi-step decisions where accuracy outweighs latency. Keep it **off** for simple lookups and interactive streaming where fast time-to-first-token and lower token cost matter.

---

## Lab 2 - First Strands agent

### Step 3 - Sample questions

| # | Question | Tool called | Right tool? |
|---|---|---|---|
| 1 | `Which loans are open?` | `list_loans(status="open")` | Yes (`L-001, L-003, L-004`) |
| 2 | `Show me loan L-003` | `get_loan(loan_id="L-003")` | Yes |
| 3 | `What's the amount on L-999?` | `get_loan(loan_id="L-999")` | Yes (`not found`, no invented data) |
| 4 | `How many loans are closed?` | `list_loans(status="closed")` | Yes (2) |
| 5 | `Show me the loan` | None (asked which loan ID) | Yes |

### Experiment 4 - `get_loan` docstring changed to `"Gets data."`

- Prediction:
  - The model won't know what `get_loan` accepts (`L-000`) or when to use it, so it may pick `list_loans` or fail to call `get_loan` reliably.
- What happened on questions 2-3:
  - Without the ID format and "not found" guidance in the docstring, the model loses the clear signal for `get_loan` and may call `list_loans` or mis-specify the lookup.

### Experiment 5 - "never guess an identifier" rule removed

- What happened on question 5:
  - On `"Show me the loan"`, instead of asking for an ID without calling a tool, the model calls `list_loans` or guesses an ID like `L-001`.

### Checkpoint

1. Where does Strands get each tool's name, description and input schema from?

   - **Name:** Python function name (`@tool` function).
   - **Description:** function docstring.
   - **Input schema:** parameter names, type annotations, and default values.

2. What happened in experiment 4, and why?

   - Changing the docstring to `"Gets data."` removed the description of what `get_loan` returns and its `L-000` ID format. Because Strands sends the docstring to Bedrock as the tool description, the model had no reliable basis to choose `get_loan` over `list_loans`.

3. Walk through the agent loop for question 1: what did the model send, what did your code run, what went back?

   - The model returned a `toolUse` request for `list_loans(status="open")`. Strands executed `list_loans("open")` in Python, got the 3 open loan dicts (`L-001`, `L-003`, `L-004`), sent them back to Bedrock as a `toolResult` message, and the model generated the final text answer from that result.

---

## Running `code/agent/main.py`

`main.py` imports `AuthTokenHook` from `los_agents_common`, which is not on PyPI. Either install it
(`pip install -e <cync-los-ai-agents-service>/shared/python/los_agents_common`) or clone
`cync-los-ai-agents-service` next to `Agentic_AI_Training_BLR` so the fallback path resolves.
The document chunking/ranking helpers are defined in `main.py`, and `search_docs` reads the policy
files from `day-02/code/docs`.
