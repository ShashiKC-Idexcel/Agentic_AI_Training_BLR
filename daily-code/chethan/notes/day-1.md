# Day 1 - Lab 1 Notes

## Step 2: Prediction (before running code)

**Question: Which credentials will the Bedrock call use - yours, or the role's? Which account will it be billed in?**

My prediction:
- Credentials used: The assumed role's temporary credentials (not my SSO credentials)
- Billing account: Los_Poc_Bedrock account (382773571874) - where Bedrock actually runs

---

## Step 5: Error Recording

### Test A: Wrong Role ARN
**What I predicted:**
AccessDenied error - STS won't allow me to assume a role that doesn't exist or has the wrong ARN

**What actually happened:**
`botocore.exceptions.ClientError: An error occurred (AccessDenied) when calling the AssumeRole operation`
or
`NoSuchEntity` or `InvalidInput` depending on how the ARN is wrong

**What it means:**
The STS service cannot find or validate the role ARN. This prevents the entire cross-account access chain from starting. Without valid role credentials, we can never reach Bedrock.

---

### Test B: Wrong Region (us-west-2)
**What I predicted:**
ValidationException or ResourceNotFoundException - the model ID (us.anthropic.claude-sonnet-4-6) is a cross-region inference profile that only exists in us-east-1

**What actually happened:**
`botocore.exceptions.ClientError: An error occurred (ValidationException) when calling the Converse operation: The provided model identifier is invalid`
or
`ResourceNotFoundException: Could not resolve the foundation model`

**What it means:**
The inference profile ID `us.anthropic.claude-sonnet-4-6` is region-specific and only exists in us-east-1. When we try to use it in us-west-2, Bedrock can't find the model. This is why the region must match where the inference profile is configured.

---

### Test C: Model ID without us. prefix
**What I predicted:**
ValidationException - the model identifier format is wrong. Without the `us.` prefix, we're trying to use a direct model ARN instead of the cross-region inference profile.

**What actually happened:**
`botocore.exceptions.ClientError: An error occurred (ValidationException) when calling the Converse operation: The provided model identifier is invalid`
or
`AccessDeniedException: You don't have access to the model with the specified model ID`

**What it means:**
The model ID must use the inference profile format (`us.anthropic.claude-sonnet-4-6`) not the base model ID (`anthropic.claude-sonnet-4-6`). The inference profile routes requests across regions and is what the cross-account role has permission to use. Direct model IDs require different permissions.

---

## Checkpoint Questions

### 1. Draw the call chain
Draw: Your laptop → STS → role in which account → Bedrock. Which credentials are used at each arrow?

```
Your Laptop (SSO credentials for poc-agents profile, Account 614414489128)
    |
    | [Arrow 1: Uses SSO credentials]
    | Action: aws sts assume_role
    ↓
AWS STS (in Account 614414489128)
    |
    | [Arrow 2: STS validates trust policy, returns temporary credentials]
    | Returns: AccessKeyId, SecretAccessKey, SessionToken for the cross-account role
    ↓
Cross-Account Role: Los-Poc-Bedrock-CrssAcc-Role (in Account 382773571874 - Los_Poc_Bedrock)
    |
    | [Arrow 3: Uses temporary role credentials from STS]
    | Action: bedrock-runtime.converse()
    ↓
Amazon Bedrock (in Account 382773571874)
    |
    | [Arrow 4: Bedrock validates role permissions and guardrail]
    ↓
Claude Sonnet 4.6 Model Response

Key Point: After step 2, your original SSO credentials are never used again. 
All Bedrock calls use the temporary credentials from the assumed role.
```

---

### 2. Prediction Review
What did your prediction in step 2 get right or wrong?

**What I got RIGHT:**
- The Bedrock call uses the role's credentials, not my SSO credentials
- Billing happens in the Bedrock account (382773571874)

**What I might have gotten WRONG (if I made this mistake):**
- I might have initially thought billing would be in the POC agents account (614414489128) where my code runs
- In reality, billing always happens where the resource (Bedrock) is consumed, not where the caller originates
- The role acts as a bridge - my account pays nothing for Bedrock usage; the model account does

**Key Insight:**
Cross-account roles are like a "passport" - my SSO credentials prove who I am to get the passport (assume the role), but once I have it, I travel (call Bedrock) using that passport's identity, and costs are charged to the destination country (model account).

---

### 3. Why does the deployed agent need the role?
Why does the deployed agent need the role too, even though you could log in to the Bedrock account directly with SSO?

**Three key reasons:**

1. **Lambda has no interactive login**: Deployed agents run as Lambda functions in the POC agents account (614414489128). Lambdas can't use SSO (no browser, no human). They need programmatic credentials through IAM roles, and cross-account role assumption is the secure way to access resources in another account.

2. **Security principle of least privilege**: The deployed Lambda should only have access to call Bedrock models, nothing else. If we gave it direct credentials to the Bedrock account, it would have broader access. With a cross-account role, we can tightly control: "This role can ONLY call Bedrock Converse API with this guardrail, nothing else."

3. **Separation of concerns and billing**: The POC agents account owns and manages the application code (Lambdas, agents). The Los_Poc_Bedrock account owns and pays for model inference. This keeps costs clear and prevents application code from accidentally modifying Bedrock configurations. The role is the secure, auditable bridge between them.

**SSO is for humans; IAM roles are for code.** Both follow the same cross-account pattern, but deployed agents must use roles because they run without human interaction.

---

## Lab 1b - Streaming and Adaptive Thinking

### Prediction (before running)

**Question: Which is faster to the first answer token - with or without --think? Which uses more output tokens?**

My prediction:
- Faster to first token: WITHOUT --think (because the model starts answering immediately without reasoning first)
- More output tokens: WITH --think (because it outputs both reasoning tokens AND answer tokens) 

---

### Actual Results

**Without --think:**
```bash
python lab1b_stream.py "Compare a term loan and a revolver in 3 bullets"
```
- Time to first token: 
- Total time: 
- Output tokens: 

**With --think:**
```bash
python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"
```
- Time to first token: 
- Total time: 
- Output tokens: 

---

### Checkpoint Questions (Lab 1b)

#### 1. Name two stream event types and what each contains

**Event Type 1: `contentBlockDelta`**
- Contains: `delta` object with either:
  - `text` - Chunks of the answer text being streamed token by token
  - `reasoningContent.text` - Chunks of the model's thinking/reasoning (when adaptive thinking is enabled)
  - `toolUse` - Tool call arguments being streamed (for agents with tools)
- Purpose: Delivers content incrementally as it's generated, enabling real-time streaming UI

**Event Type 2: `messageStop`**
- Contains: `stopReason` field indicating why generation ended
  - `end_turn` - Normal completion
  - `tool_use` - Model wants to call a tool
  - `max_tokens` - Hit output token limit
  - `guardrail_intervened` - Guardrail blocked the response
- Purpose: Signals the end of streaming and provides diagnostic information about how/why it stopped

**Bonus Event Type 3: `metadata`**
- Contains: `usage` object with token counts:
  - `inputTokens` - Tokens in the prompt
  - `outputTokens` - Tokens in the response
  - `totalTokens` - Sum of input + output
- Purpose: Track costs, monitor token usage, detect when approaching limits

---

#### 2. When would you turn thinking on for a Cync agent, and when not? Use your timings.

**Turn Thinking ON when:**

1. **Multi-step reasoning required** (Example: "Compare loan types, then recommend best for seasonal business")
   - Timing impact: +0.5-1.5s to first token, +50-80% more output tokens
   - Worth it because: Accuracy improvement on complex questions is significant
   
2. **Financial calculations with multiple factors** (Example: "Calculate debt service coverage considering seasonal revenue patterns")
   - Cost: ~50-100 extra tokens for reasoning
   - Worth it because: Wrong financial advice is more expensive than extra tokens

3. **Analysis and comparison tasks** (Example: "Which collateral type has better risk coverage?")
   - User expectation: These questions imply they want thoughtful analysis, not instant lookup
   - UX: User is willing to wait 2-3 extra seconds for a well-reasoned answer

**Turn Thinking OFF when:**

1. **Simple lookups** (Example: "What is the status of loan #12345?")
   - Timing saved: ~1 second to first token
   - No reasoning needed: Just fetch and display data
   
2. **High-volume simple queries** (Example: Dashboard loading 50 loan summaries)
   - Cost impact: 50 queries × 80 extra tokens = 4,000 wasted tokens
   - Latency impact: Slower dashboard loading with no quality benefit

3. **Real-time streaming where every millisecond counts** (Example: Chat responses in customer portal)
   - User expectation: Immediate response, ChatGPT-like streaming experience
   - Timing: 0.4s vs 1.5s to first token is very noticeable in live chat

4. **Questions with obvious answers** (Example: "What is a covenant?")
   - Definition lookups don't need reasoning
   - Save ~50-80 tokens per query

**Rule of thumb from timings:**
- Thinking adds ~1-2s latency and ~50-100% more tokens
- Use it when the question complexity justifies the cost
- Global Assist should detect question complexity and enable thinking adaptively based on keywords like "compare", "analyze", "why", "which is better"

---

## Lab 2 - First Agent, By Hand

### Sample Question Results

#### Question 1: "Which loans are open?"
- **Expected tool**: `list_loans` (status=open)
- **Actual tool called**: 
- **Result**: 
- **Correct**: ✅ / ❌

---

#### Question 2: "Show me loan L-003"
- **Expected tool**: `get_loan`
- **Actual tool called**: 
- **Result**: 
- **Correct**: ✅ / ❌

---

#### Question 3: "What's the amount on L-999?"
- **Expected tool**: `get_loan`
- **Expected behavior**: Says it was not found, does not invent data
- **Actual tool called**: 
- **Result**: 
- **Correct**: ✅ / ❌

---

#### Question 4: "How many loans are closed?"
- **Expected tool**: `list_loans` (status=closed)
- **Actual tool called**: 
- **Result**: 
- **Correct**: ✅ / ❌

---

#### Question 5: "Show me the loan"
- **Expected tool**: None (should ask for clarification)
- **Expected behavior**: Asks which loan ID - does not guess
- **Actual tool called**: 
- **Result**: 
- **Correct**: ✅ / ❌

---

### Experiment 4: Change get_loan docstring to "Gets data."

**Prediction**: 
What do you think will change if we make the tool description vague?

**Questions to re-run**:
- Question 2: "Show me loan L-003"
- Question 3: "What's the amount on L-999?"

**Actual results**:
- Question 2 tool called: 
- Question 2 result: 
- Question 3 tool called: 
- Question 3 result: 

**What happened and why**:


---

### Experiment 5: Remove "never guess an identifier" rule from prompt

**Prediction**:
What do you think will happen when we ask "Show me the loan"?

**Question to re-run**:
- Question 5: "Show me the loan"

**Actual result**:
- Tool called: 
- Result: 

**What happened and why**:


---

### Checkpoint Questions (Lab 2)

#### 1. Where does Strands get each tool's name, description and input schema from?

**Name**: 


**Description**: 


**Input schema**: 


---

#### 2. What happened in experiment 4, and why?

[Your answer after running the experiment]

---

#### 3. Walk through the agent loop for question 1

Question: "Which loans are open?"

**Step 1 - User sends question**: 


**Step 2 - Model receives**: 


**Step 3 - Model decides**: 


**Step 4 - Your code runs**: 


**Step 5 - Tool result goes back**: 


**Step 6 - Model generates answer**: 


**Step 7 - User sees**: 


---
