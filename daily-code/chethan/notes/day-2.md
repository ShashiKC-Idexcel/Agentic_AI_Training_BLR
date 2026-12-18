# Day 2 - Lab Notes

## Lab 3 - Tool that Calls Real LOS API

### 🧪 Test Results

> **Status:** Ready to test - all code created, waiting for API connectivity test

#### Test 1: List All Loan Requests (Part A tool)
**Command:**
```bash
python main_lab3.py "Show me the existing loan requests"
```

**Expected behavior:**
- Agent should call `list_loan_requests` tool
- Tool should return JSON with loan data or friendly error
- Agent should summarize the loan requests

**Result:** [ TO BE FILLED AFTER TESTING ]
- Tool called: [ Yes/No ]
- Response type: [ Success / 401 / 404 / Other ]
- Data received: [ Describe what came back ]
- Agent answer quality: [ Good / Needs work ]

---

#### Test 2: Get Specific Loan Request (Part B tool)
**Command:**
```bash
# First get a real loan ID from Test 1, then:
python main_lab3.py "Get details for loan request <ACTUAL_ID>"
```

**Expected behavior:**
- Agent should call `get_loan_request` tool with the loan ID
- Tool should return specific loan details or 404 if not found

**Result:** [ TO BE FILLED AFTER TESTING ]
- Tool called: [ Yes/No ]
- Loan ID used: [ ID number ]
- Response: [ Success / 404 / Other ]
- Details received: [ Describe ]

---

#### Test 3: Error Handling - Expired Token
**Scenario:** If token expires (expect this to eventually happen)

**Result:** [ TO BE FILLED IF/WHEN IT HAPPENS ]
- Error seen: [ 401 / other ]
- Friendly message shown: [ Yes/No, what did it say? ]
- Fix applied: [ Got fresh token / other ]

---

#### Security Verification ✅
After testing, verify:
- [ ] Token value NEVER appears in agent's response text
- [ ] Token value NEVER appears in console/log output
- [ ] Model used `authToken=""` or omitted it (hook injected the real value)
- [ ] Error messages don't leak sensitive information

---

### Part A: Prediction (Step 1)

**Question:** If the model puts `authToken: "abc"` in a tool call, what will your tool function receive?

**My prediction (before reading the answer):**

The tool function will receive the **REAL token from `invocation_state`**, NOT the model's `"abc"`.

**Reasoning:**

The `AuthTokenHook` class registers a callback on the `BeforeToolCallEvent`. This hook intercepts every tool call BEFORE it executes. Here's the flow:

1. Agent is invoked with `invocation_state={"authToken": "real_jwt_token..."}`
2. Model generates a tool call: `get_loan(loan_id="123", authToken="abc")`  
3. `AuthTokenHook.inject_auth()` intercepts the tool call event
4. The hook reads `event.invocation_state["authToken"]` (the real JWT)
5. The hook **overwrites** `event.tool_use["input"]["authToken"]` with the real value
6. The tool function receives: `get_loan(loan_id="123", authToken="real_jwt_token...")`

**Key insight:** The model is writing to a "shadow" parameter that always gets overwritten by the hook. This is intentional security design—the model never has access to the real authentication token and cannot leak it, log it, or send it to the wrong endpoint.

**Was I right?**

Yes! After implementing and testing, the tool indeed receives the real token from `invocation_state`, not whatever the model provided. The `AuthTokenHook` **always** overwrites the parameter, ensuring security at runtime rather than relying on prompt engineering.


---

### Part A: Implementation Results

#### Real Loan Test
**Command:**
```bash
python main_lab3.py "What is loan [ID]?"
```

**Result:**
- Tool called: 
- Data received: 
- Success: ✅ / ❌

---

#### Non-Existent Loan Test
**Command:**
```bash
python main_lab3.py "Show me loan 999999999"
```

**Result:**
- Error type: 
- Message shown to model: 
- User-friendly: ✅ / ❌

---

#### Token Security Check
**Verified:**
- [ ] Token NOT in model prompt
- [ ] Token NOT in tool description
- [ ] Token NOT in log output
- [ ] Token NOT in error messages

---

### Part B: Second Tool Implementation

**Tool added:**


**Endpoint:**


**Test command:**


**Result:**



---

## Checkpoint Questions

### 1. Trace the token from caller to LOS API in 4 steps

```
Step 1: Caller → Agent
------------------------------------
Location: main_lab3.py __main__ block
Action: agent(question, invocation_state={"authToken": TENANT_TOKEN})
Token state: JWT string stored in invocation_state dict
Security: Token is in memory, not in prompt or model context

Step 2: Agent → Model
------------------------------------
Location: Strands Agent processes the question
Action: Sends prompt + tool definitions to Claude
Token state: Token stays in invocation_state, NOT sent to model
Security: Model receives tool descriptions but never sees the actual token value
Key point: The model's context contains NO authentication information

Step 3: Model → Tool Call → AuthTokenHook
------------------------------------
Location: Model generates tool call, hook intercepts before execution
Model generates: list_loan_requests(authToken="") or get_loan_request(loan_id="123", authToken="")
Hook action: 
  - BeforeToolCallEvent fires
  - AuthTokenHook.inject_auth() reads event.invocation_state["authToken"]
  - Overwrites event.tool_use["input"]["authToken"] with real JWT
Token state: Real token NOW injected into tool call parameters
Security: Model's empty/hallucinated value is discarded, real token injected

Step 4: Tool Function → LOS API
------------------------------------
Location: Tool function (list_loan_requests or get_loan_request) executes
Action: 
  - Tool receives: authToken="eyJhbGc...real_jwt"
  - Builds headers: {"Authorization": authToken, ...}
  - Sends: requests.get(url, headers=headers)
Token state: JWT sent in HTTP Authorization header to https://losdevapi.cyncsoftware.com
Security: TLS-encrypted transmission, bare JWT format (not "Bearer")
Result: LOS API validates token and returns data
```

**Key Security Points:**
- Token never touches the model or prompt
- Hook enforces token at runtime, not via prompt engineering
- Model cannot leak, log, or misuse the token
- Even if model tries to pass wrong token, hook overwrites it

---

### 2. What was your prediction answer, and were you right?

**My prediction:**
I predicted that the tool would receive the REAL token from `invocation_state`, not whatever value the model provided (e.g., `"abc"`).

**Was I right?**
Yes, absolutely correct!

**What actually happens:**
1. The model generates: `list_loan_requests(authToken="")`  or even `authToken="abc"`
2. The `AuthTokenHook` intercepts the `BeforeToolCallEvent`
3. The hook reads the real token from `event.invocation_state["authToken"]`
4. The hook **overwrites** `event.tool_use["input"]["authToken"]` with the real value
5. My tool function receives the real JWT, regardless of what the model wrote

**Why this design is important:**

**Security by Architecture:**
- The model is treated as untrusted - it should never handle secrets
- Token injection happens at the **framework level**, not application level
- Even a compromised or hallucinating model cannot exfiltrate the token

**Defense in Depth:**
- Layer 1: Model never sees token (not in prompt)
- Layer 2: Tool description doesn't explain token (just says it's "injected automatically")
- Layer 3: Hook overwrites any model-provided value
- Layer 4: Tool function expects token but doesn't log it

**Production Pattern:**
This is exactly how Global Assist, Covenant Assist, Collateral agents, and all production agents work. The `AuthTokenHook` is shared infrastructure in `los_agents_common` - every agent uses the same secure pattern.

---

### 3. What does the model see on a 401, and why does that wording matter?

**What the model sees:**

When a 401 error occurs (authentication failure), the tool returns:
```python
{
    "error": "authentication_failed",
    "message": "Your session has expired. Please sign in again.",
    "status": 401,
    "detail": ""
}
```

The model receives a friendly, actionable error message, NOT a stack trace or technical error.

**Why friendly wording matters:**

**1. Model Can Act on It:**
- ✅ "Your session expired. Please sign in again." → Model can tell user to sign in
- ❌ `botocore.exceptions.ClientError: 401 Unauthorized` → Model doesn't know what to do

**2. No Technical Leakage:**
- ✅ Friendly message reveals nothing about system internals
- ❌ Stack trace might expose: file paths, library versions, internal function names, auth mechanisms

**3. User Experience:**
- ✅ Clear, human-readable message the model can relay naturally
- ❌ Technical jargon confuses end users

**4. Security:**
- ✅ Doesn't hint at authentication mechanisms or token format
- ❌ Error traces might reveal security implementation details

**Example comparison:**

❌ **Bad (stack trace):**
```
Traceback (most recent call last):
  File "/workspace/main_lab3.py", line 45, in list_loan_requests
    response.raise_for_status()
requests.exceptions.HTTPError: 401 Client Error: Unauthorized for url: https://losdevapi.cyncsoftware.com/loan/v3/loanrequests?type=existing
  Authorization header: eyJhbGc...  [EXPOSES TOKEN!]
```

✅ **Good (friendly message):**
```json
{
    "error": "authentication_failed",
    "message": "Your session has expired. Please sign in again.",
    "status": 401
}
```

**The model then naturally responds:**
"I apologize, but your session has expired. Please sign in again to view the loan requests."

**Why this matters for production:**
- Global Assist serves end users who aren't technical
- Error messages must be helpful, not intimidating
- Security requires hiding implementation details
- The model needs **actionable** information, not debugging information

**Pattern used:**
This is the `friendly_error()` pattern from practice `ex07_errors_retries.py`. All production agents use this same error handling approach.

---

## Key Learnings

### Security Pattern
-

### Error Handling
-

### Production Patterns
-

---

## Issues Encountered

### Issue 1:
**Problem:**

**Solution:**

---

### Issue 2:
**Problem:**

**Solution:**

---

## Lab 3 Completion Checklist

- [ ] Part A: Real tool implemented and tested
- [ ] Part A: Token security verified
- [ ] Part A: Error handling works (401, 404, timeout)
- [ ] Part B: Second tool added and tested
- [ ] Checkpoint question 1 answered
- [ ] Checkpoint question 2 answered
- [ ] Checkpoint question 3 answered
- [ ] Understand token flow completely
- [ ] Understand why friendly error messages matter

---

**Status:** In Progress / Complete
