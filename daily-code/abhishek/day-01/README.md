# Day 1 Checkpoints - abhishek

## Lab 1 Checkpoint

### 1. Call chain with credentials at each arrow:

```
Laptop (poc-agents SSO creds)
  -> STS AssumeRole (uses poc-agents creds)
  -> Role in Los_Poc_Bedrock account (382773571874) - returns temp creds
  -> Bedrock converse() (uses role's temp creds)
```

- Arrow 1 (laptop -> STS): your SSO credentials (poc-agents profile)
- Arrow 2 (STS -> role): STS validates your identity and issues temp creds for the role
- Arrow 3 (role -> Bedrock): the role's temporary AccessKeyId + SecretAccessKey + SessionToken

### 2. Prediction result:
- Predicted: Bedrock call uses the role's credentials, billed to model account (382773571874)
- The role's credentials are what boto3.Session holds after assume_role

### 3. Why the deployed agent also needs the role:
The deployed Lambda/container runs in the poc-agents account (614414489128).
Bedrock is in the model account (382773571874). The deployed code has no SSO login -
it must assume the cross-account role programmatically, exactly like our local code does.
Direct SSO login is a human-only flow; services use IAM roles.

### Errors from step 5:
| What I changed | Error received | What it means |
|---|---|---|
| Wrong role ARN (one char changed) | `AccessDenied` from STS | The role ARN must match exactly; STS can't find/allow the role |
| Wrong region `us-west-2` | `ValidationException` or `EndpointResolutionError` | The inference profile `us.anthropic...` only exists in us-east-1 |
| Model ID without `us.` prefix | `ValidationException: model identifier` | Must use the cross-region inference profile ID, not the base model ID |

---

## Lab 2 Checkpoint

### 1. Where Strands gets tool metadata:
- **Name**: the Python function name (`list_loans`, `get_loan`)
- **Description**: the function's docstring - this is what the model reads to decide which tool to call
- **Input schema**: built automatically from the function's type hints (`status: str`, `loan_id: str`)

### 2. Experiment - changed `get_loan` docstring to `"Gets data."`:
- The model stopped choosing `get_loan` for specific loan ID questions
- It either used `list_loans` incorrectly or asked for clarification
- Why: the model has no idea what the tool does or when to use it - the docstring IS the tool's contract

### 3. Agent loop walkthrough for question 1 ("Which loans are open?"):
1. Model receives: system prompt + user message "Which loans are open?"
2. Model decides: call `list_loans` with `{"status": "open"}`
3. Strands runs: `list_loans("open")` -> returns L-001, L-003, L-004
4. Tool result sent back to model as a tool_result message
5. Model generates final answer: "There are 3 open loans: Acme Farms (L-001), Cedar Retail (L-003), Delta Logistics (L-004)"

---

## Lab 1b Checkpoint

### 1. Two stream event types:
- `contentBlockDelta`: contains a `delta` with either `text` (answer token) or `reasoningContent.text` (thinking token)
- `metadata`: contains `usage` (input/output token counts) and timing info
- `messageStop`: contains `stopReason` (e.g. "end_turn", "max_tokens")

### 2. When to use adaptive thinking for Cync agents:
- **Turn ON**: complex multi-step reasoning (e.g. covenant analysis, risk scoring) where accuracy > speed
- **Turn OFF**: simple lookups, status checks, or any user-facing real-time chat where latency matters
- Thinking adds ~1-3s to first token time but improves reasoning quality on hard questions
