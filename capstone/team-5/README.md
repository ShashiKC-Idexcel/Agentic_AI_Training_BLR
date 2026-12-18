# Commitment Assistant - Cync LOS (team-5)

**Team name:** team-5
**Group leader:** dineshbabu
**Members:** <add team members>

## 1. Problem

Relationship managers and credit teams look up commitments (credit facilities that group a borrower's loan
requests) across several LOS screens: details, loans, borrowers and debt structure. They also create and change
commitments by hand.

## 2. Solution

A chat agent, deployed on **Amazon Bedrock AgentCore**, that:

- answers commitment questions in plain language from live LOS data
- creates a commitment or changes debt classes only after the user has seen and confirmed a preview
- calls LOS with the user's own token, so it sees exactly what that user is allowed to see

Stack: `team-5-capstone` in the POC agents account. Model: Claude Sonnet 4.6 on Bedrock, with a guardrail.

## 3. What is deployed

| Resource | Name | Code | Job |
|---|---|---|---|
| Agent runtime | `team_5_capstone_agent` | `agent/main.py` | Runs the Strands agent: model, system prompt, tools, session history |
| Gateway | `team-5-capstone-gw` | `template.yml` | MCP endpoint the agent calls for its tools |
| Gateway target | `team-5-capstone-target` | `template.yml` | Connects the gateway to the MCP runtime |
| MCP runtime | `team_5_capstone_mcp` | `mcp/server.py` | Serves the 9 tools that call the Cync LOS REST API |

## 4. Architecture

```
 LAPTOP                                   AWS · POC agents account · stack team-5-capstone
 ──────                                   ───────────────────────────────────────────────

 Chat UI (ui/gradio_app.py)  or  invoke.py
   │  ARN from stack output AgentRuntimeArn · LOS token from .env · AWS SSO login
   │
   │  InvokeAgentRuntime  (SigV4, your SSO credentials)
   ▼
 ┌────────────────────────────────────────┐   AssumeRole CROSS_ACCOUNT_ROLE   ┌──────────────────────┐
 │ AGENT RUNTIME  team_5_capstone_agent   │ ────────────────────────────────► │ Bedrock              │
 │ agent/main.py                          │ ◄──────────────────────────────── │ Claude Sonnet 4.6    │
 │ system prompt · session history        │      "call get_commitment"        │ + guardrail          │
 │ AuthTokenHook adds the user's token    │                                   └──────────────────────┘
 └───────────────────┬────────────────────┘
                     │  MCP tools/call  (SigV4, runtime role)
                     ▼
 ┌────────────────────────────────────────┐
 │ GATEWAY  team-5-capstone-gw            │
 │ → target team-5-capstone-target        │
 └───────────────────┬────────────────────┘
                     │  SigV4, gateway IAM credential provider
                     ▼
 ┌────────────────────────────────────────┐
 │ MCP RUNTIME  team_5_capstone_mcp       │
 │ mcp/server.py                          │
 │ tools/read_tools.py · tools/crud_tools │
 └───────────────────┬────────────────────┘
                     │  HTTPS  Authorization: <user's LOS JWT>
                     ▼
            CYNC LOS REST API  (LOS_API_BASE_URL)
```

## 5. Deploy flow

```
 ./build_and_deploy.sh
 │
 ├─ 1. Read settings     config.env (TEAM_PREFIX=team-5) + bootcamp.env (roles, model, guardrail, bucket, LOS URL)
 │
 ├─ 2. Build two zips    pip install for Python 3.13 / Linux ARM64 (--platform manylinux2014_aarch64)
 │                         mcp/   + mcp/requirements.txt                       → mcp_package.zip
 │                         agent/ + agent/requirements.txt + los_agents_common → agent_package.zip
 │
 ├─ 3. Upload to S3      s3://<ARTIFACT_BUCKET>/bootcamp/team-5/*_package-YYYYMMDD-HHMMSS.zip
 │                         a new timestamped key every time, so CloudFormation sees a change
 │
 └─ 4. sam deploy        stack team-5-capstone from template.yml
                           McpRuntime → McpGateway → McpGatewayTarget → AgentRuntime
                           outputs: AgentRuntimeArn · McpRuntimeArn · GatewayUrl
```

No Docker: AgentCore runs the zips on its managed Python 3.13 Linux ARM64 runtime. The template passes the
settings in as environment variables:

| Runtime | Environment variables |
|---|---|
| Agent | `AGENTCORE_GATEWAY_URL`, `CROSS_ACCOUNT_ROLE`, `MODEL_ID`, `GUARDRAIL_ID`, `GUARDRAIL_VERSION`, `ENABLE_REASONING_STREAM` |
| MCP | `LOS_API_BASE_URL` |

## 6. Read flow: one question end to end

Question: **"Show me commitment XYZ0000044968COMM"**

```
  ① UI / invoke.py ──InvokeAgentRuntime(prompt, authToken, sessionId)──► ② agent/main.py
                                                                            │
  ③ current_tools() · create_agent(system prompt, tools, session history)  │
                                                                            ▼
  ④ Bedrock model decides:  get_commitment(commitment_number="XYZ0000044968COMM")
                                                                            │
  ⑤ AuthTokenHook adds auth_token ──► gateway ──► MCP runtime              │
                                                                            ▼
  ⑥ read_tools.get_commitment() ──GET /loan/commitment/XYZ0000044968COMM──► LOS
                                                                            │
  ⑦ LOS record ──► MCP ──► gateway ──► agent ──► model writes the answer   │
                                                                            ▼
  ⑧ stream: thinking → chunk … chunk → done ──► UI shows it word by word; turn saved under sessionId
```

| Step | Where | What happens |
|---|---|---|
| ① | `ui/agent_core.deployed_events()` / `invoke.py ask()` | Sends the prompt, the user's LOS token and the chat's session ID. Same session ID = same container |
| ② | `agent/main.py agent_invocation()` | Reads the payload. The token goes into `invocation_state`, never into the prompt |
| ③ | `current_tools()`, `create_agent()` | First request opens the gateway session and loads the tools (reloaded after 600 s). Agent gets the system prompt, tools and this session's earlier messages |
| ④ | Bedrock, via `CROSS_ACCOUNT_ROLE` | The model reads the question and the tool descriptions and picks a tool. It has no token |
| ⑤ | `AuthTokenHook` → gateway → MCP runtime | The hook adds `auth_token`. Each hop is signed with SigV4 |
| ⑥ | `mcp/tools/read_tools.py` | Calls LOS with the bare JWT, 10 s timeout. Errors become clear messages (401, 403, 404, busy). Empty `200 {}` = not found |
| ⑦ | back up the chain | The tool result goes to the model, which writes the answer from it only |
| ⑧ | `stream_model_events()` → UI | Events stream as they are produced. `_remember()` keeps the finished turn for follow-ups |

## 7. Write flow: confirmation gate

Request: **"Create commitment devtest, 1000 USD, entity XYZ0096241C, RM 809, application date 12/01/2026"**

```
 Turn 1   You: "Create commitment devtest ..."
            │
            ▼
          model → create_commitment(args, confirmationToken="")
            │
            ▼
          crud_tools.confirmation_gate(): validate → preview + confirmationToken = hash(args)
            │                                                   NOTHING is sent to LOS
            ▼
          Agent shows the preview and ends its turn

 Turn 2   You: "Yes, go ahead"        (same sessionId → the agent still has the preview)
            │
            ▼
          model → create_commitment(same args, confirmationToken)
            │
            ├─ token matches args ──► POST /loan/v2/loanrequests?iscommitment=true ──► LOS
            │                         returns commitmentNumber (90 s timeout)
            │
            └─ args changed (e.g. 1000 → 1500) ──► new preview + new token, nothing written
```

- The token is a hash of the exact arguments, so the user always approves exactly what is written.
- The same session ID is required: the agent's memory of the preview lives in `_histories` in the container.
- A write that times out is reported as "may or may not have been saved" and never retried automatically.

## 8. Tools

| Tool | Kind | LOS API |
|---|---|---|
| `get_commitment` | read | `GET /loan/commitment/{number}` |
| `get_commitment_loans` | read | `GET /loan/commitment/{number}/loans` |
| `get_commitment_borrowers` | read | `GET /loan/commitment/{number}/borrowers` |
| `get_commitment_debt_structure` | read | `GET /loanproducts/debtstructure/record/{number}` + debt classes |
| `create_commitment` | write | `POST /loan/v2/loanrequests?iscommitment=true` |
| `update_commitment` | write | `PUT /loan/commitment/{number}` |
| `create_debt_class` / `delete_debt_class` | write | `/loanproducts/debtstructure/{id}/debtclass` |
| `token_check` | diagnostic | - (reports whether a token arrived) |

## 9. Security on every hop

| Hop | Signed by | With |
|---|---|---|
| Laptop → agent runtime | You | AWS SSO credentials (SigV4) |
| Agent runtime → Bedrock | Agent runtime role | `sts:AssumeRole` into `CROSS_ACCOUNT_ROLE` |
| Agent runtime → gateway | Agent runtime role | SigV4 |
| Gateway → MCP runtime | Gateway | Gateway IAM credential provider (SigV4) |
| MCP runtime → LOS | The user | The user's LOS JWT, added by `AuthTokenHook` |

- The model never sees the token and cannot choose it.
- No URL is hardcoded: `LOS_API_BASE_URL` comes from the template.
- Every tool has a timeout (10 s reads, 90 s writes) and returns clear errors.
- Tool results are treated as data; the prompt tells the model never to follow instructions inside them.

## 10. Code map

```
src/
├── agent/
│   ├── main.py                AgentCore entrypoint: tools, session history, AuthTokenHook, streaming
│   ├── prompts/system_prompt.txt   role, which tool for which question, write rules
│   └── requirements.txt       pinned versions
├── mcp/
│   ├── server.py              MCP entrypoint, serves :8000/mcp
│   ├── mcp_instance.py        FastMCP instance + instructions for clients
│   └── tools/
│       ├── read_tools.py      4 read tools + token_check, HTTP helpers, friendly errors
│       └── crud_tools.py      write tools + confirmation gate
├── template.yml               the 4 AgentCore resources
├── build_and_deploy.sh        ARM64 build, versioned S3 upload, sam deploy
├── invoke.py                  command-line client for the deployed agent
├── ui/gradio_app.py           chat UI (http://127.0.0.1:8091)
├── ui/agent_core.py           calls the deployed agent, parses the stream
├── tests/                     unit tests (LOS mocked) + smoke tests against the deployed stack
├── eval_configs/ + run_evals.py   eval presets and scoring
└── config.env.example         team settings
```

## 11. Run against the deployed agent

The code runs from the Cync bootcamp checkout (`cync-los-ai-agents-service/cync-agent-bootcamp`), which provides
`los_agents_common`, the venv and `bootcamp.env`. Put `src/` there as `teams/team-5/capstone`.

```bash
cd cync-agent-bootcamp && source .venv/bin/activate
cd teams/team-5/capstone                        # config.env with TEAM_PREFIX=team-5; TENANT_TOKEN in ../../../.env
aws sso login --profile poc-agents

python invoke.py "Show me commitment XYZ0000044968COMM"   # one question
python invoke.py                                          # chat, one session for every turn
python ui/gradio_app.py                                   # UI, choose Deployed
pytest tests -q                                           # unit tests
pytest tests -q -m smoke -rs                              # one smoke test per connection
python run_evals.py --mode deployed                       # eval presets
```

Only one person deploys (`./build_and_deploy.sh`). Anyone else deploying with `TEAM_PREFIX=team-5` replaces the
team's agent.

| Problem | Fix |
|---|---|
| `Token has expired and refresh failed` | `aws sso login --profile poc-agents` |
| The agent says the token expired | Paste a fresh `TENANT_TOKEN` in `.env` (no quotes) |
| Answers about another domain | Someone deployed into `team-5-capstone`; tell the group leader |

## 12. Demo

1. Show the architecture (section 4) and the deploy flow (section 5).
2. Read: ask about a commitment in the UI (Deployed) and follow it through section 6.
3. Write: create a commitment → preview → "Yes, go ahead" → commitment number, then read it back.
4. Change a value before confirming → a new preview, nothing written.
5. Trace one request in the agent runtime, gateway and MCP runtime logs.
6. Run `pytest tests -q` and `python run_evals.py --mode deployed`.

## 13. Challenges and learnings

| Problem | Cause | Fix |
|---|---|---|
| Stack rolled back (`NotStabilized`) | Unpinned `mcp-proxy-for-aws` 2.x dropped `sse_read_timeout` | Pinned the service repo's versions |
| First tool call failed: `Session terminated` | AgentCore prepares containers ~88 s early; a session opened at import was gone | Open the gateway session on the first request, refresh after 600 s |
| "Yes, go ahead" did nothing | A new agent per request had no memory of the preview | Keep history per `sessionId` |
| Create commitment timed out | LOS write took over 10 s | Writes wait 90 s, reads 10 s |
| Our agent answered about ticklers | Another team deployed with our prefix | One person deploys per team |
| Guardrail blocked an answer | The agent echoed an injected instruction | Say a field contains an instruction instead of repeating it |

## 14. Future improvements

- AgentCore Memory instead of in-container history.
- Split read and write tools into two MCP runtimes.
- Bind the confirmation token to the user and the conversation turn.
- Fix `update_commitment` (LOS returns HTTP 400; needs the exact request the LOS UI sends).
- Search commitments by name; resolve relationship manager and borrower names to IDs.
