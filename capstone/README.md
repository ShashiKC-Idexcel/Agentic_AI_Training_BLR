# Capstone - Commitment Assistant (team-5), deployed end to end

This page explains how the **deployed** team-5 capstone works, from building the code to an answer on screen.
The code and the full team README are in [team-5/](team-5/README.md).

The Commitment Assistant is a chat agent for Cync LOS commitments. It reads commitment details, loans, borrowers and
debt structure, and it can create a commitment or change debt classes after the user confirms a preview. It runs on
**Amazon Bedrock AgentCore** in the POC agents account as the CloudFormation stack `team-5-capstone`.

## 1. What is deployed

`build_and_deploy.sh` creates one stack from `template.yml` with four resources:

| Resource | Name | What it does |
|---|---|---|
| Agent runtime | `team_5_capstone_agent` | Runs `agent/main.py`: the Strands agent with Claude Sonnet 4.6, the system prompt and `AuthTokenHook` |
| Gateway | `team-5-capstone-gw` | MCP endpoint the agent calls for tools. `AuthorizerType NONE`, session timeout 900 s |
| Gateway target | `team-5-capstone-target` | Points the gateway at the MCP runtime, signs calls with the gateway IAM role. `ListingMode DYNAMIC` |
| MCP runtime | `team_5_capstone_mcp` | Runs `mcp/server.py`: the 9 tools that call the Cync LOS REST API |

Stack outputs: `AgentRuntimeArn` (used by `invoke.py` and the UI), `McpRuntimeArn`, `GatewayUrl`.

## 2. Deploy flow

```
 Laptop: teams/team-5/capstone
 │
 │  ./build_and_deploy.sh
 ▼
 ┌─────────────────────────────────────────────────────────────────────────┐
 │ 1. Read config.env (TEAM_PREFIX=team-5) + bootcamp.env (role, model,    │
 │    guardrail, bucket, LOS URL)                                          │
 │ 2. pip install for Python 3.13 / Linux ARM64 (manylinux2014_aarch64)    │
 │      mcp/   + mcp/requirements.txt                 → mcp_package.zip    │
 │      agent/ + agent/requirements.txt + los_agents_common               │
 │                                                    → agent_package.zip  │
 │ 3. aws s3 cp both zips → s3://<ARTIFACT_BUCKET>/bootcamp/team-5/        │
 │      versioned keys: *_package-YYYYMMDD-HHMMSS.zip                      │
 │      (a reused key would deploy nothing)                                │
 │ 4. sam deploy --stack-name team-5-capstone  (template.yml)              │
 └───────────────────────────────┬─────────────────────────────────────────┘
                                 ▼
 CloudFormation creates, in this order:
   McpRuntime  →  McpGateway  →  McpGatewayTarget  →  AgentRuntime
                                                      (DependsOn the target)
                                 ▼
 Stack outputs: AgentRuntimeArn · McpRuntimeArn · GatewayUrl
```

Environment variables set by the template:

| Runtime | Variables |
|---|---|
| Agent | `AGENTCORE_GATEWAY_URL` (the gateway), `CROSS_ACCOUNT_ROLE`, `MODEL_ID`, `GUARDRAIL_ID`, `GUARDRAIL_VERSION`, `ENABLE_REASONING_STREAM` |
| MCP | `LOS_API_BASE_URL` |

Only one person per team deploys. Anyone else deploying with `TEAM_PREFIX=team-5` replaces the team's agent.

## 3. Request flow (one question)

```
 LAPTOP                                   AWS · POC agents account · stack team-5-capstone
 ──────                                   ───────────────────────────────────────────────

 ui/gradio_app.py  (Deployed)  or  invoke.py
   • ARN   ← stack output AgentRuntimeArn
   • token ← .env TENANT_TOKEN (LOS JWT, re-read every turn)
   • login ← AWS SSO profile
   │
 ① │ InvokeAgentRuntime(runtimeSessionId, payload={prompt, authToken, sessionId})
   │ SigV4 with your SSO credentials, read timeout 300 s
   ▼
 ┌───────────────────────────────────────────────┐   ③ sts:AssumeRole       ┌────────────────────────┐
 │ AGENT RUNTIME  team_5_capstone_agent          │   CROSS_ACCOUNT_ROLE     │ Bedrock (other account)│
 │ agent/main.py  agent_invocation()             │ ───────────────────────► │ Claude Sonnet 4.6      │
 │ ② parse payload; token → invocation_state     │ ◄─────────────────────── │ + guardrail            │
 │    (never into the prompt)                    │   ④ "call get_commitment"└────────────────────────┘
 │    current_tools(): open the gateway session  │
 │    on the first request, refresh after 600 s  │
 │    create_agent(history of this sessionId)    │
 │ ⑤ AuthTokenHook adds auth_token to the call   │
 └──────────────────────┬────────────────────────┘
                        │ ⑥ MCP tools/call   SigV4, runtime role
                        ▼
 ┌───────────────────────────────────────────────┐
 │ GATEWAY  team-5-capstone-gw                   │
 │ → target team-5-capstone-target               │
 └──────────────────────┬────────────────────────┘
                        │ ⑦ SigV4, gateway IAM credential provider
                        ▼
 ┌───────────────────────────────────────────────┐
 │ MCP RUNTIME  team_5_capstone_mcp              │
 │ mcp/server.py → tools/read_tools.py           │
 │               → tools/crud_tools.py           │
 │ strips "Bearer ", timeout 10 s read / 90 s    │
 │ write                                         │
 └──────────────────────┬────────────────────────┘
                        │ ⑧ HTTPS  Authorization: <tenant JWT>
                        ▼
              CYNC LOS REST API (LOS_API_BASE_URL)
              the JWT decides the tenant and the user

 ⑨ LOS result → MCP runtime → gateway → agent → model writes the answer
 ⑩ Agent streams events: thinking → chunk … chunk → done
    The finished turn is saved under the sessionId for the next question
```

Step by step, for "Show me commitment XYZ0000044968COMM":

1. The UI (`ui/agent_core.deployed_events()`) or `invoke.py` calls `InvokeAgentRuntime` with the prompt, your LOS
   token and the chat's session id. AgentCore sends every request with the same `runtimeSessionId` to the same
   container.
2. `agent_invocation()` parses the payload. The token goes into `invocation_state`, so the model never sees it.
3. On the first request in the container, `current_tools()` opens the MCP session to the gateway and loads the tool
   list. The agent is built with the system prompt, the tools and this session's earlier messages.
4. The model, through the cross-account role, decides to call `get_commitment(commitment_number="XYZ0000044968COMM")`.
5. `AuthTokenHook` adds `auth_token` to the tool arguments.
6. to 7. The call goes through the gateway to the MCP runtime. Each hop is signed with SigV4.
8. `read_tools.get_commitment()` calls `GET /loan/commitment/XYZ0000044968COMM` with the tenant JWT. An empty
   `200 {}` from LOS means "not found".
9. The result goes back to the model, which writes the answer.
10. The agent streams `thinking`, `chunk` and `done` events. The UI shows them as they arrive, and the turn is kept
    in the session history.

## 4. Write flow (confirmation gate)

Writes never happen on the first call. The MCP tool returns a preview and a `confirmationToken`, which is a hash of
the exact arguments.

```
 You: "Create commitment devtest, 1000 USD, ..."
   │
   ▼
 Agent → create_commitment(args, confirmationToken="")
   │
   ▼
 MCP: validate → return preview + confirmationToken = hash(args)     nothing sent to LOS
   │
   ▼
 Agent shows the preview and ends its turn
   │
 You: "Yes, go ahead"   (same sessionId, so the agent still has the preview)
   │
   ▼
 Agent → create_commitment(same args, confirmationToken)
   │
   ├─ token matches args → POST /loan/v2/loanrequests?iscommitment=true → commitmentNumber
   └─ args changed       → new preview, nothing written
```

A write that times out (90 s) is reported as "may or may not have been saved" and is never retried automatically.

## 5. Tools

| Tool | Kind | LOS API |
|---|---|---|
| `get_commitment` | read | `GET /loan/commitment/{number}` |
| `get_commitment_loans` | read | `GET /loan/commitment/{number}/loans` |
| `get_commitment_borrowers` | read | `GET /loan/commitment/{number}/borrowers` |
| `get_commitment_debt_structure` | read | `GET /loanproducts/debtstructure/record/{number}` + debt classes |
| `create_commitment` | write | `POST /loan/v2/loanrequests?iscommitment=true` |
| `update_commitment` | write | `PUT /loan/commitment/{number}` |
| `create_debt_class` / `delete_debt_class` | write | `/loanproducts/debtstructure/{id}/debtclass` |
| `token_check` | diagnostic | - |

## 6. Credentials on every hop

| Hop | Who signs | With what |
|---|---|---|
| Laptop → agent runtime | You | AWS SSO credentials (SigV4) |
| Agent runtime → Bedrock | Agent runtime role | `sts:AssumeRole` into `CROSS_ACCOUNT_ROLE` |
| Agent runtime → gateway | Agent runtime role | SigV4 |
| Gateway → MCP runtime | Gateway | Gateway IAM credential provider (SigV4) |
| MCP runtime → LOS | The user | Tenant JWT from `TENANT_TOKEN`, injected by `AuthTokenHook` |

## 7. Run it against the deployed stack

From `cync-agent-bootcamp/teams/team-5/capstone`, with the venv active and a fresh `TENANT_TOKEN` in
`cync-agent-bootcamp/.env`:

```bash
aws sso login --profile poc-agents
python invoke.py "Show me commitment XYZ0000044968COMM"   # one turn
python invoke.py                                          # chat, one session for every turn
python ui/gradio_app.py                                   # UI at http://127.0.0.1:8091, choose Deployed
```

| Problem | Fix |
|---|---|
| `Token has expired and refresh failed` | `aws sso login --profile poc-agents` |
| The agent says the token expired | Paste a fresh `TENANT_TOKEN` in `.env` (no quotes) |
| Answers about another domain | Someone deployed into `team-5-capstone`. Tell the group leader |

More detail: [team-5/README.md](team-5/README.md).

---

## Folder convention for every team

One folder per team, created by the **group leader**.

```
capstone/
└── <team-name>/
    ├── README.md   # Project overview (required)
    ├── src/        # Source code
    ├── docs/       # Architecture diagrams, slides, demo screenshots
    └── .env.example
```

### Group leader checklist

- [ ] Copy `_team-template` to `capstone/<team-name>` (lowercase, hyphens)
- [ ] Fill in every section of the team `README.md`
- [ ] Add code under `src/` and make sure the "How to run" steps work from a clean clone
- [ ] Add an architecture diagram or screenshots under `docs/`
- [ ] Provide `.env.example` (no real keys!)
- [ ] Push on a branch `capstone/<team-name>` and open a Pull Request
