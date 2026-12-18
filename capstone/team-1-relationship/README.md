# Team 1 – Relationship Agent

**Team name:** Team 1 – Relationship
**Group leader:** 
**Members:** Kushal K, 
**Training:** Agentic AI Bootcamp – Bangalore (BLR)

## Problem statement

Relationship managers in Cync LOS look up borrowers, keep their records current and log notes on every
interaction. In the UI that means search screens, record pages and the Requests tab - several clicks for a
simple question ("what notes are on Queen Industries?") and easy to get wrong when editing.

## Solution overview

A conversational agent on **AWS Bedrock AgentCore Runtime** that wraps the Cync LOS Relationship REST API as
MCP tools. Users ask in plain language; the agent picks the tool, calls LOS with the user's own tenant token,
and answers only from what LOS returned.

Every write goes through a **turn-bound confirmation gate**: the first call returns a preview and a
`confirmationToken` and writes nothing. The token is valid only on a **later turn** of the same conversation,
for the same details - so the model can neither skip the preview nor confirm on the user's behalf, and changing
any detail needs a fresh preview.

## Architecture

Full diagram, every credential and a real log trace: [docs/connection-diagram.md](docs/connection-diagram.md)

```
invoke.py / Streamlit UI  (laptop, SSO profile poc-agents)
       |  InvokeAgentRuntime (SigV4) - payload: prompt, tenant JWT, sessionId
       v
Agent Runtime  team_1_capstone_agent  -- assumes CROSS_ACCOUNT_ROLE --> Sonnet 4.6 + guardrail (Los_Poc_Bedrock)
       |  MCP over HTTPS (SigV4); AuthTokenHook injects auth_token / session_id / request_id
       v
AgentCore Gateway  team-1-capstone-gw
       |  InvokeAgentRuntime (SigV4, gateway IAM role)
       v
MCP Runtime  team_1_capstone_mcp  (FastMCP, 10 tools)
       |  HTTPS, Authorization: tenant JWT
       v
Cync LOS Relationship API  (losdevapi.cyncsoftware.com/relationship)
```

## Tech stack

| Component | Technology |
|-----------|-----------|
| Language / framework | Python 3.13, Strands Agents SDK, FastMCP |
| LLM / model provider | Amazon Bedrock – Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`), cross-account, guardrail |
| Runtime | AWS Bedrock AgentCore Runtime (Linux ARM64) + AgentCore Gateway |
| Tools / APIs | Cync LOS Relationship REST API, 10 MCP tools (5 read + 5 write) |
| Infrastructure | SAM / CloudFormation, S3 (versioned artifact keys) |
| Testing | pytest – 70 offline tests; 7 eval presets |
| Demo UI | Streamlit |

## Tools (10 total)

### Read tools
| Tool | What it does |
|------|-------------|
| `search_relationships` | Find relationships by part of the name and/or type, newest first (1–100) |
| `get_relationship` | One relationship by ID: name, type, status, profiles, contact, address |
| `get_relationship_notes` | Notes on a relationship (long text cut at 500 characters, flagged) |
| `list_relationship_profiles` | Valid profiles (Customer, Borrower, Guarantor, …) |
| `token_check` | Diagnostic: did a user token reach the server (never returns the token) |

### Write tools (all behind the confirmation gate)
| Tool | What it does |
|------|-------------|
| `create_relationship` | Commercial (business name) or individual (first + last name); duplicate-name check, profile by name |
| `update_relationship` | Business name, profile, status, core unique ID; reads the record back to prove it saved |
| `create_relationship_note` | Add a note (General, Customer Interaction, Internal, Compliance) |
| `update_relationship_note` | Change a note's title, text or type; refuses notes with attached contacts or files |
| `delete_relationship_note` | Delete a note |

## Setup & run

### Folder layout

```
<workspace>/
├── Agentic_AI_Training_BLR/
│   └── capstone/team-1-relationship/   <- run every command below from here
│       ├── requirements.txt            one local venv: agent, MCP server, UI, tests + los_agents_common
│       ├── .env.example                copy to .env (never commit)
│       ├── bootcamp.env                shared trainer settings (git-ignored, from the trainer)
│       ├── template.yml                MCP runtime + gateway + target + agent runtime
│       ├── build_and_deploy.sh         ARM64 build, versioned upload, sam deploy
│       ├── setup/                      check_setup.py, connect_aws.sh, make_pywin32_stub.py
│       ├── docs/                       connection diagram, evals, file guide, demo questions
│       └── src/
│           ├── agent/                  AgentCore agent (main.py, prompts/)
│           ├── mcp/                    MCP server (server.py, tools/)
│           ├── tests/                  pytest suite
│           ├── evals/                  eval presets + runner
│           ├── invoke.py               CLI client for the deployed agent
│           └── ui.py                   Streamlit demo UI
└── cync-los-ai-agents-service/         provides shared/python/los_agents_common
```

### 1. Install (once)

`los_agents_common` is not on PyPI; it comes from `cync-los-ai-agents-service`, cloned **next to**
`Agentic_AI_Training_BLR`.

```bash
cd Agentic_AI_Training_BLR/capstone/team-1-relationship

python3.13 -m venv .venv            # Python 3.13, same as AgentCore Runtime
source .venv/bin/activate           # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt     # run it HERE: the los_agents_common path is relative to this folder
```

`strands-agents`, `bedrock-agentcore`, `mcp-proxy-for-aws` and `mcp` are pinned to the versions the production
agents use. Newer releases crash the agent at start - raise them together and test.

### 2. Configure

```bash
cp .env.example .env                # fill in PARTICIPANT and TENANT_TOKEN (TEAM_PREFIX=team-1)
                                    # put the trainer's bootcamp.env in this folder
bash setup/connect_aws.sh           # first time; later: aws sso login --profile poc-agents
python setup/check_setup.py         # Python, settings, AWS login, cross-account model call
```

`.env`, `bootcamp.env` and `config.env` are git-ignored (see `.gitignore`). Never commit them.

### 3. Test and run locally

```bash
pytest src/tests -q                 # 70 offline tests, no AWS or LOS calls

set -a; source bootcamp.env; set +a
python src/mcp/server.py            # MCP server on http://localhost:8000/mcp
npx @modelcontextprotocol/inspector # Streamable HTTP, URL http://localhost:8000/mcp, paste the token into auth_token
```

### 4. Deploy

```bash
aws sso login --profile poc-agents
./build_and_deploy.sh --build-only  # build both zips into .build/, no AWS calls - try this first
./build_and_deploy.sh               # build, upload, deploy the team-1-capstone stack (~10 min)
```

- Builds two Linux ARM64 zips from `src/`: the MCP package (`src/mcp/`) and the agent package (`src/agent/` +
  `los_agents_common`), uploads them under timestamped S3 keys and deploys `template.yml`.
- On Windows (Git Bash) the script adds an empty `pywin32` placeholder wheel (`setup/make_pywin32_stub.py`) and
  zips with Python when `zip` is not installed - no extra steps.
- Every code change: `pytest src/tests -q && ./build_and_deploy.sh`.

### 5. Talk to the deployed agent

```bash
python src/invoke.py "Show me the details for relationship XYZ0000254C"

# Writes: the first call previews, the reply in the SAME session confirms
python src/invoke.py "Create a commercial relationship named Team1 Demo Co"
python src/invoke.py --session <session-id> "Yes, create it"

streamlit run src/ui.py --server.address localhost   # chat UI on http://localhost:8501
python src/evals/run_presets.py                      # eval presets (add --include-writes for the write ones)
```

Writes only against the POC test tenant.

## Demo

Demo script and questions: [docs/tool-test-questions.txt](docs/tool-test-questions.txt).
Eval presets: [docs/evals.md](docs/evals.md). What every file does, with panel questions: [docs/file-guide.md](docs/file-guide.md).

### Sample read
```
> Show me the details for relationship XYZ0000254C

| Field    | Value              |
|----------|--------------------|
| Name     | Queen Industries   |
| Type     | Commercial         |
| Status   | Prospect (Active)  |
| Profile  | Customer           |
| Industry | Soybean Farming    |
```

### Sample write (confirmation gate)
```
> Create a commercial relationship named Team1 Demo Co

Please confirm:  Type Commercial | Name Team1 Demo Co | Profile Customer
Nothing has been saved yet.

> Yes, create it          (same session, next turn)

Commercial relationship 'Team1 Demo Co' created (profile Customer, status Active).
```

## Challenges & learnings

- **Doubled service prefix** – `_base_url()` already added `/relationship`, and several paths added it again;
  LOS answered **403**, which the agent reported as "sign in again". Found by tests that pin exact URLs and by
  calling LOS directly. The system prompt now says "sign in again" only for a real token error.
- **Unpinned agent dependencies** – a newer `mcp-proxy-for-aws` dropped `sse_read_timeout`; the runtime crashed
  at start (`NotStabilized`). Pinned to the production versions.
- **Building Linux ARM64 packages on Windows** – pip applied `mcp`'s Windows-only `pywin32` dependency to the
  Linux build; solved with an empty placeholder wheel. `zip` is missing in Git Bash; the script falls back to Python.
- **"Session terminated"** – the agent keeps one MCP session from cold start; the gateway dropped it after its
  900 s default. Raised the gateway and both runtime timeouts to 3600 s.
- **Confirmation gate** – an argument-only token let the model confirm in the same turn. The token now carries
  the issuing turn (one `request_id` per user message) and the session, like the production gate.
- **Silent data loss on update** – LOS `PUT` replaces the whole record and the note's contacts; the update tools
  read the current record first, refuse records they would damage (EIN, attached contacts), and read back after saving.

## Future improvements

- Bind the confirmation token to the user ID and an expiry (production binds both)
- Contact and affiliation tools; delete relationship
- Persist conversation history (today it lives in the agent process)
- Split read and CRUD onto two MCP runtimes, like `loan_agent_src`
