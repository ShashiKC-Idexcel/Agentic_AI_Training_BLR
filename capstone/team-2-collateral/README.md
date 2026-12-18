# Team 2 - Collateral Agent

Venkatasai P | Agentic AI Bootcamp BLR | Python, Strands, FastMCP, Bedrock AgentCore and Streamlit.

The chat UI invokes the deployed POC agent. The model selects typed MCP tools; tenant authentication is injected by AuthTokenHook. Every mutation produces a preview and requires a matching token on a later confirmed call. Each invocation opens and closes its own MCP session, avoiding the gateway's 15-minute session-lifetime failure.

## What is supported

| Entity | List/read | Create | Update | Delete |
|---|---|---|---|---|
| Collateral types | Filter by name and page through matching types | Custom type | Rename/status for custom types | Custom type without subtypes |
| Collateral subtypes | List under a parent type | Policy parameters + default sections | Name, policy fields, description/status for custom subtypes | Custom subtype; LOS rejects dependencies |
| Collateral records | Name search and snapshot by record ID | Requires existing subtype and owner | GET current -> merge changed fields -> PUT full record | Preview and LOS dependency validation |

There are **15 tools: 6 read and 9 write**. These describe implemented capabilities, not universal permissions. The current LOS token returned HTTP 403 for confirmed type creation; full live taxonomy CRUD therefore remains blocked until an authorized credential is available. All six read tools passed live checks, the record-update UI flow passed live, and 95 local tests pass. System/base taxonomy cannot be changed through the new taxonomy tools. There is no automatic dependency deletion. Parent/subtype reassignment on existing items, pledging, BBC, entity/loan search and arbitrary record filters are outside this capstone's tool scope.

Listing types defaults to 50 rows, with a name filter, returned count, total matching count and next offset. A page is never a complete tenant inventory unless metadata says it is complete. Record search returns up to 50 and does not know the tenant total. One catalog helper is explicitly labeled a static reference snapshot; the lien catalog tool reads LOS. No tool metadata can guarantee the model never hallucinates.

## Run on a teammate's Windows computer

### 1. Prerequisites

Install Python 3.12 or 3.13, Git and AWS CLI v2. Obtain authorized access to the POC account and LOS test tenant. Ask the trainer for the IAM Identity Center start/issuer URL, SSO region, POC account and permitted role; these values cannot be inferred from a Git clone. Do not share someone else's SSO cache or JWT.

### 2. Clone the feature branch

```powershell
git clone --branch venkatasai-p https://github.com/Venkat-idexcel/Agentic_AI_Training_BLR.git
cd Agentic_AI_Training_BLR\capstone\team-2-collateral
```

For an existing checkout, commit/stash your own changes first, then switch to `venkatasai-p` and use `git pull --ff-only origin venkatasai-p`.

### 3. Create a local environment and install UI dependencies

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r src/requirements.txt
```

If only Python 3.13 is installed, use `py -3.13`. The UI is a client; installing its requirements does not deploy or run the agent locally. You do not need `los_agents_common` or the service repository to use the deployed agent.

### 4. Configure the client

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `TENANT_TOKEN` to your authorized LOS tenant JWT. Leave `TEAM_PREFIX=team-2` and region `us-east-1` when using this team's stack. AWS and LOS credentials are separate. The app reads this capstone-directory `.env`; never commit it or paste it into screenshots.

### 5. Configure AWS SSO once, then sign in

```powershell
aws configure sso --profile poc-agents
aws sso login --profile poc-agents
aws sts get-caller-identity --profile poc-agents
```

Use the trainer-provided configuration. For this deployment, the expected POC account is `614414489128`. The selected role needs CloudFormation stack/output read access and permission to invoke the team AgentCore runtime; gateway discovery additionally needs access to its endpoint. The backend execution role's model/API permissions are separate. The shared deployment must remain running for the UI to work.

### 6. Start the app

```powershell
$env:AWS_PROFILE = "poc-agents"
$env:AWS_REGION = "us-east-1"
.\.venv\Scripts\python.exe -m streamlit run src/ui.py --server.address 127.0.0.1 --server.port 8501
```

Open http://127.0.0.1:8501. If busy, choose an unused port such as 8507. The interface is chat-only with a local logo. Demo and architecture guides are documentation, not UI pages. Click Check gateway tools; expect 15 tools after the matching deployment is complete. Gateway discovery does not prove tenant authentication. Ask a real read next.

### 7. Try reads and confirmed writes

```text
List collateral types matching Equipment
Show subtypes under Equipment
Show me collateral XYZ0045836COL
```

For a permitted update, specify the exact record and changed value, review the preview, click Confirm reviewed change, then ask for a new read. Do not use someone else's collateral for testing. The record above is a known POC demo record; check authorization and current state before changing it. Cancel discards the pending UI confirmation context. Transport diagnostics are kept out of the chat UI; a fresh read is the proof that a write was saved.

### 8. Tests and CLI (optional)

```powershell
.\.venv\Scripts\python.exe -m pip install -r src/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest src/tests -q -p no:cacheprovider
.\.venv\Scripts\python.exe src/gateway_check.py --profile poc-agents
.\.venv\Scripts\python.exe src/invoke.py "Show me collateral XYZ0045836COL"
```

The CLI prints a session ID; pass the same `--session <id>` on a confirmation turn. Recent CLI history is local under `%LOCALAPPDATA%/CyncCollateralAgent/sessions/`; it is not synchronized between computers. Neither Git nor the UI creates AWS/LOS access automatically.

## Troubleshooting

- AWS SSO expired: run `aws sso login --profile poc-agents` again.
- Actual LOS authentication failure: refresh the authorized JWT in `.env`, restart Streamlit and use New Conversation. `MCP Session terminated` is a different transport problem, not proof of LOS expiry.
- Stack missing: check profile, account, region and TEAM_PREFIX. The runtime is discovered from the existing stack outputs.
- Tool discovery failure: see [operations](docs/OPERATIONS.md). A stack marked UPDATE_COMPLETE does not prove tools work.
- Dependency refusal: do not delete dependents automatically; explain the restriction and review them.
- Write timeout: outcome unknown; read the record before retrying.

## Deployment and limitations

Publishing this branch shares source and client features; it does not provision a new backend. To redeploy, the trainer needs the service repo's shared library, bootcamp environment, artifact bucket, existing IAM roles, SAM CLI, uv and Git Bash on Windows. `src/build_win.sh` packages Linux ARM64 Python 3.13 dependencies, tools AND services into versioned S3 ZIPs and deploys the team stack. Follow the bootcamp source checkout workflow in [operations](docs/OPERATIONS.md), not the UI-only setup above.

The gateway currently uses AuthorizerType NONE. Requests are signed by the client, and gateway-to-runtime calls use its execution role; signing alone does not mean the gateway enforces IAM caller authentication. This is a POC configuration. The model role lives in a separate account and uses the configured guardrail. Adaptive thinking is configurable, not assumed enabled.

Confirmation tokens bind arguments; they are deterministic and do not independently enforce expiring user/session-bound approval. Unspecified update fields are preserved, but production concurrent edits require version checks. Client-held conversation text is not durable AgentCore Memory. These are explicit remaining hardening items, not claims of complete production parity.

## Evidence and reference comparison

See [use cases and validation](docs/USE_CASES.md), [operations](docs/OPERATIONS.md), [architecture](docs/architecture.svg), [demo/Q&A](docs/DEMO_GUIDE.md), and [original five eval presets](docs/evals.md). Live-tested scenarios and mocked tests are distinguished in the use-case matrix. The production reference includes broader pledge/BBC/entity workflows which were deliberately not copied into this capstone.

Confirmation is now carried as structured pending tool data, rather than an LLM-reconstructed token from chat text. After a server error, the app checks the prior outcome read-only instead of offering a blind retry. Confirmation tokens do not expire.

The 2026-12-18 follow-up verified a real UI record create and independent read-back. Deletion of the isolated QA item returned LOS 403 and requires authorized cleanup. LOS calls use the reference 30-second timeout; client invocation retries are disabled so a transport failure cannot silently replay a mutation.
