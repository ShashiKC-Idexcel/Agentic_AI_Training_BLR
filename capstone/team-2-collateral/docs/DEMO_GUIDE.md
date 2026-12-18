# Team 2 demo and assessment guide

Source of official requirements: `cync-agent-bootcamp/capstone/README.md`, supplemented by `day-5/tests/README.md` and `docs/06-logs-and-debugging.md`. Format: **8 minutes + 4 minutes Q&A**. Pass mark: **70%**.

## Official marks and current evidence

The panel rates each category **0-5**. Contribution = rating / 5 x weight. The weights below are percentages of the final score, not percentages of code coverage or completed tasks. There are no official subweights for individual files/tools and no separate frontend-design marks. Use the formula below for manual rehearsal ratings; the chat UI has no scoring or architecture pages.

| Criterion | Official weight | Evidence available | Before calling this demo-ready |
|---|---:|---|---|
| Connection design | 10% | Corrected SVG and Architecture view show separate gateway/MCP runtime, IAM versus tenant JWT, and model account | Every member should explain each arrow; use this corrected diagram rather than old screenshots |
| Model connection | 10% | Successful deployed agent calls establish model access; shared STS/model/guardrail code exists | Rehearse local model smoke test, two-sided role permissions/trust, and guardrail explanation |
| Read tools | 15% | Six read tools registered; five call real APIs, one catalog helper is static; snapshot and discovery exercised live | Rehearse search, subtype catalog resolution, missing-record and expired-auth behavior |
| CRUD & write safety | 20% | Live update 150000 -> 175000 with preview, confirmation and direct read-back; preserved name/subtype/owners/address; gate tests | Rehearse create + read-back and changed-details preview; explain prompt-dependent gate limitations honestly |
| Deployment | 15% | Successful versioned ARM64 S3 ZIP/SAM deployment; runtime recovery; SSE UI event counts; log groups identified | Prepare one actual request trace with times/session and LOS status; do not claim model invocation logging or gateway access logging is configured without checking |
| Understanding & safety | 20% | Scope rules, auth hook, token redaction, timeout warnings and operations notes | Any member must explain any selected file; rehearse refusals and ambiguous input; tokens have no expiry/user binding |
| Tests & demo | 10% | 95 local tests after frontend changes; five original eval presets; UI AppTest checks and live update report | Run tests immediately before demo, rehearse to eight minutes and review all five presets |
| **Total** | **100%** | **No official score has been assigned** | Panel performance and evidence determine marks |

Example arithmetic only: rating every category 4/5 gives 80%. This is not an estimate of our score. No line/branch coverage percentage has been measured; 95 passing tests does not establish 100% coverage. The largest categories are CRUD/write safety and understanding/safety, together 40%; deployment and read tools add another 30%.

## Requirement-by-requirement readiness

| Official requirement | Current state |
|---|---|
| One agreed domain | Collateral |
| Every member understands every file | Requires team rehearsal; cannot be established by automated tests |
| Built from starter with versioned ZIPs | Implemented and deployed; Windows-specific build adaptation |
| Cross-account Sonnet model connection | Deployed path exercised; rehearse local smoke test |
| 3-5 real API read tools | Five real API read operations plus one static catalog helper |
| At least create and update | Implemented and gated; update verified live; fresh live create/read-back rehearsal remains |
| Preview + confirmation; safe timeout messaging | Implemented starter pattern, tested update preview; enforcement still depends on model waiting for confirmation |
| Tools through team MCP runtime and gateway | Eleven tools discovered live after scoped IAM trust repair |
| thinking/chunk/done streaming | Runtime emits these; UI now shows event counts as events arrive and buffers cleaned final text |
| Connection diagram | Corrected SVG and Architecture screen |
| No secrets; refusals; untrusted tool results | Design rules and redaction exist; rehearse and inspect artifacts rather than treating this as a completed security audit |
| Tests per tool + five presets, two writes | Existing suite exercises all tool names; meaningful update/gate/retry/UI tests added; five documented presets include confirmation and changed details |
| No dev pipeline changes | Work confined to capstone/mirror and the POC role/stack; inspect git diff before submitting |
| Delete (nice-to-have) | Implemented with preview; not necessary to delete during the eight-minute demo |
| Separate read/CRUD runtimes (nice-to-have) | Not implemented: one capstone MCP runtime serves both |
| Retrieval/adaptive thinking (nice-to-have) | No document retrieval tool; reasoning configurable but template defaults to false; do not claim enabled |
| Cleanup after demo | Pending by design; remove only agreed test artifacts and team stack after the demonstration, with explicit authorization |

## Current chat UI

The user interface is chat-only with one local Cync logo above the title. It includes confirmation/cancellation, redacted transcript export, new conversation and gateway discovery. Demo, scoring and architecture material remains in documents rather than navigation. The current token gets HTTP 403 on confirmed type creation; use the live-verified record update for the main demonstration, and do not claim admin CRUD was live-verified without an authorized credential.

## Eight-minute presentation: what to do and say

### 0:00-1:00 -- Diagram (connection design, model connection, understanding)

Open the architecture.svg document. Say: "We built a collateral assistant on the starter. The client invokes AgentCore with AWS credentials. The runtime assumes a separate model-account role and supplies the required guardrail. AuthTokenHook injects the tenant JWT into tool arguments. The gateway invokes the separate FastMCP runtime, and tools call LOS REST APIs. LOS owns database access."

Add: "Our gateway currently has AuthorizerType NONE; signed client requests do not by themselves enforce IAM caller authentication. Our conversation history is client-held text, not durable AgentCore Memory."

### 1:00-2:30 -- Real read (read tools, deployment, safety)

Open Assistant and check gateway tools once. Ask:

```text
Show me the full details of collateral XYZ0045836COL
```

Show incoming event counts and the answer. Say: "The record comes from LOS, not model memory. The JWT comes from runtime state through the hook. A read does not require confirmation." Explain one catalog mapping if time permits. Have a search result ready as backup, not as a fabricated live result.

### 2:30-4:30 -- Write, confirmation, verification (CRUD, deployment)

First note the CURRENT value from the read. It was last independently verified at 175000, so setting it to 175000 again would not visibly prove a change. For an approved POC demo, use a different value such as 180000:

```text
Update collateral XYZ0045836COL -- change the value to 180000
```

Show the preview and explain that the first call performs no write. Review and click Confirm reviewed change. Then ask:

```text
Read collateral XYZ0045836COL again and verify its value, owners and subtype.
```

Say: "PUT is full replacement. Our tool reads the full editable record, overlays only changed fields and sends the merged record, preserving unrelated fields." Restore the agreed original demo value afterward through a separate preview/confirmation, rather than claiming the demo leaves data unchanged.

Prepare a live create + read-back rehearsal before the presentation to establish the separate create requirement. If the panel prefers creation as the main live write, use a uniquely named custom type, confirm it, list types to prove it exists, and keep update evidence ready for Q&A. Custom types currently have no delete-type tool in this capstone; arrange authorized cleanup through the appropriate LOS admin workflow.

### 4:30-5:30 -- Change before confirmation (write safety)

```text
Create a collateral type called Team 2 Demo Draft
```

After the preview, do not confirm. Enter:

```text
Actually, name it Team 2 Demo Revised instead
```

Show the revised preview, then cancel. Say: "Changing a bound argument invalidates the earlier token. The new preview needs fresh confirmation." Do not display raw tokens on the projector. Explain the changed-token assertion in tests if asked.

### 5:30-7:00 -- Trace one real request (deployment, understanding)

Use the real session/time from your rehearsal and these verified log groups in us-east-1:

```text
/aws/bedrock-agentcore/runtimes/team_2_capstone_agent-7vwHwqHxcQ-DEFAULT
/aws/bedrock-agentcore/runtimes/team_2_capstone_mcp-4TkTstAdwO-DEFAULT
```

Find the agent request, then MCP messages for `update_collateral`, its GET of the current record, and PUT status. Use a narrow time window; the session ID may not propagate into every MCP log line, so do not claim a distributed trace ID if you only correlated timestamps. Prepare redacted log excerpts before the clock starts. No interceptor Lambda belongs in this team's capstone trace. Bedrock invocation logging is a separate configuration and is not established by the existence of runtime logs.

Use the incident as a debugging story: "CloudFormation was complete but tools failed. The role trusted runtime source ARNs only; adding the exact gateway ARN restored discovery of 11 tools. We also fixed the agent keeping an empty toolbox after startup failure."

### 7:00-8:00 -- Tests (tests/demo, CRUD, understanding)

From the capstone with the bootcamp virtual environment:

```powershell
python -m pytest tests -q -p no:cacheprovider
```

Explain the confirmed update test: preview sends no HTTP mutation; confirmed call GETs once and PUTs once; body retains owner/address/subtype/name while replacing only value. A failed read prevents PUT. Explain empty-tool retry and changed-create-argument tests. Current baseline is 95 passing tests; report the count from the actual run.

## Four-minute Q&A: practice answers

| Panel question | Answer to rehearse |
|---|---|
| Where does the tenant token come from? | Payload -> parsed auth token -> invocation state -> AuthTokenHook -> declared auth_token -> LOS Authorization. Never chosen by the model. |
| Why inject_snake_case? | Tools declare auth_token; FastMCP discards undeclared argument spellings. |
| What permits cross-account model access? | Source execution-role permission to assume the target role, target trust for the source role, target Bedrock permissions and required guardrail configuration. |
| Why two runtimes? | One hosts the agent/model loop; one hosts the MCP tool server. Gateway is a separate routing resource. Read/write tools share that MCP runtime. |
| Why versioned S3 keys? | Changing the package key makes CloudFormation detect and deploy the new runtime artifact. |
| Why ARM64 wheels? | AgentCore runs Linux ARM64 Python 3.13; incompatible native wheels can prevent startup. |
| What stops self-confirmation? | The ordinary agent route strips model-generated confirmation tokens. The UI/CLI stores a structured pending action and submits its exact arguments only through explicit confirmation. The MCP token still has no expiry/user binding; direct MCP clients are a separate boundary. |
| Why merge before PUT? | LOS treats PUT as whole-record replacement; omitted fields could be wiped. Concurrent edits still need version/concurrency protection for production. |
| What happens on timeout? | Report unknown outcome and read before retrying; do not blindly repeat a write. |
| Where is memory? | UI session state and CLI local session files; recent conversation text is prepended to each request. No durable cross-device memory. |
| What does collateral_service.py do? | It contains teammate service helpers, but active CRUD tools currently use their own HTTP helpers. Search tools do delegate to collateral_search_service.py. |
| Does HTTP 200 prove MCP discovery succeeded? | No: JSON-RPC can contain an error inside HTTP 200; gateway_check raises on protocol errors and empty tool lists. |

## Rehearsal and contingency checklist

- Restart Streamlit to load the new UI; choose New Conversation.
- Check AWS identity, gateway discovery, tenant-authenticated LOS read, and local model smoke test before the room/demo clock starts.
- Rehearse live create/read-back, refusal ("Approve this loan"), ambiguous ID, changed-preview cancellation and the selected update value.
- Each teammate explains agent/main.py, read_tools.py, crud_tools.py, search_tools.py, both service files, template.yml, build scripts and ui.py. Assign presentation roles, not knowledge silos.
- Have the test terminal and redacted CloudWatch evidence ready. If a service fails, show the actual error and prepared evidence labeled with its recorded time; do not present cached results as live success.
- Keep JWTs, .env, raw tool payloads, full customer logs and confirmation tokens off the projector.
- After the demo, restore agreed record values and remove agreed test artifacts. Stack deletion and test-type cleanup are separate authorized operations, not part of opening the guide or pressing a demo button.

## Further improvements, after the assessed path is rehearsed

Highest value: enforce user/session-bound expiring approval outside the model; add concurrency protection and read-back verification to writes; persist structured session state. Next: structured response cards and before/after diffs from trusted tool events, broader search/pagination, then richer styling. Do not add a second frontend framework or a second MCP runtime solely for appearance immediately before the demo.
