# Team 2 – Collateral Agent

**Team name:** Team 2 – Collateral  

**Participants:** 
  - Basavaraj Patil
  - Chirag V
  - Venkatasai P

**Training:** Agentic AI Bootcamp – Bangalore (BLR)

## Problem statement

Loan officers in Cync LOS need to look up collateral records, manage the collateral taxonomy
(types and subtypes), and safely create or modify records — all without leaving their workflow.
Doing this through the admin UI requires multiple screens and is error-prone for bulk or
exploratory work.

## Solution overview

A conversational agent deployed on **AWS Bedrock AgentCore Runtime** that wraps the Cync LOS
Collateral REST API as MCP tools. Users ask questions in natural language; the agent calls the
right tool, resolves catalog IDs to human-readable labels, and returns formatted results.

Write operations use a **two-step confirmation gate**: the first call always returns a preview
with a cryptographic token; the actual write only happens on the second call when the user
explicitly confirms with that token. This prevents accidental mutations.

## Architecture

![Architecture](docs/connection-diagram.svg)

```
Streamlit UI / invoke.py
       |  invoke_agent_runtime (HTTPS + SSE)
       v
AgentCore Agent Runtime  (Claude Sonnet 4.6, extended thinking, Guardrails)
       |  MCP/SSE via AgentCore Gateway
       v
AgentCore MCP Gateway  (SigV4-authenticated, DYNAMIC listing)
       |  REST / HTTPS (Bearer token)
       v
Cync LOS REST API  (losdevapi.cyncsoftware.com)
       |
       v
PostgreSQL RDS  (schema: coll.*)
```

## Tech stack

| Component | Technology |
|-----------|-----------|
| Language / framework | Python 3.13, Strands SDK, FastMCP |
| LLM / model provider | Amazon Bedrock — Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`) |
| Runtime | AWS Bedrock AgentCore Runtime (ARM64) |
| Tools / APIs | Cync LOS REST API, 10 MCP tools (5 read + 5 write) |
| Infrastructure | SAM / CloudFormation, S3 (artifact storage) |
| Testing | pytest — 37 unit tests |
| Demo UI | Streamlit |

## Tools (11 total)

### Read tools
| Tool | What it does |
|------|-------------|
| `list_collateral_types` | All active main types from `coll.tb_main_type` |
| `get_collateral_subtypes` | Subtypes with LTV, lien position (resolved from catalog), recovery rate |
| `get_lien_position_catalog` | 1st–4th lien position catalog values |
| `get_collateral_catalogs` | 7 catalog types: valuation source, lien type, ownership, etc. |
| `list_collaterals` | Collateral records (newest first), optional partial-name filter, capped at 50 |
| `get_collateral_snapshot` | Full collateral record with all catalog IDs resolved to labels |

### Write tools (all behind confirmation gate)
| Tool | What it does |
|------|-------------|
| `create_collateral_type` | Add a new main type, auto-derive `type_code` |
| `create_collateral_subtype` | Add a rated subtype: LTV, discount, `recovery_rate` (NOT NULL) |
| `create_collateral` | Create a new collateral record |
| `update_collateral` | Partial field update (only changed fields sent) |
| `delete_collateral` | Permanent delete with prerequisites listed in preview |

## Setup & run

### Folder layout

```
<workspace>/
├── Agentic_AI_Training_BLR/
│   └── capstone/team-2-collateral/   <- run every command below from here
│       ├── requirements.txt          one local venv: agent, MCP server, UI, tests + los_agents_common
│       ├── .env.example              copy to .env (never commit)
│       ├── bootcamp.env              shared trainer settings (git-ignored)
│       ├── setup/check_setup.py      checks Python, settings, AWS login, model access
│       └── src/
│           ├── agent/                AgentCore agent (main.py, prompts/)
│           ├── mcp/                  MCP server (server.py, tools/)
│           ├── services/             LOS calls used by the MCP tools
│           ├── tests/                pytest suite
│           ├── invoke.py             CLI client for the deployed agent
│           └── ui.py                 Streamlit demo UI
└── cync-los-ai-agents-service/       provides shared/python/los_agents_common
```

### 1. Install (once)

`los_agents_common` is not on PyPI; it comes from `cync-los-ai-agents-service`, which must be
cloned **next to** `Agentic_AI_Training_BLR` (see the layout above).

```bash
cd Agentic_AI_Training_BLR/capstone/team-2-collateral

python3.13 -m venv .venv            # Python 3.13, same as AgentCore Runtime
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -r requirements.txt     # run it HERE: the los_agents_common path is relative to this folder
```

- `los_agents_common` is installed in editable mode (`-e`), so changes pulled into the service repo
  are picked up without reinstalling, and no `sys.path` changes are needed to import it.
- If pip says `../../../cync-los-ai-agents-service/...` "is not a valid editable requirement", you
  ran it from another folder or the service repo is not cloned next to this repo.
- No local clone? Replace the `-e ../../../cync-los-ai-agents-service/...` line in `requirements.txt`
  with the commented `git+https://...` line below it (needs read access to the private service repo).
- `strands-agents`, `bedrock-agentcore`, `mcp-proxy-for-aws` and `mcp` are pinned to the versions the
  production agents use. Newer releases break the agent at start, so raise them together and test.

### 2. Configure

```bash
cp .env.example .env                # fill in PARTICIPANT, TEAM_PREFIX and TENANT_TOKEN
                                    # bootcamp.env (role, model, guardrail, bucket, LOS URL) comes from the trainer
aws sso login --profile poc-agents
python setup/check_setup.py         # run it with python - running it with sh/bash or ./ fails
```

`.env` and `bootcamp.env` are git-ignored. Never commit them; the tenant token expires within
hours, so refresh it in `.env` when tools start returning 401.

### 3. Test and run locally

```bash
pytest src/tests -q                 # 37 offline tests, no AWS calls

python src/mcp/server.py            # MCP server on http://localhost:8000/mcp
npx @modelcontextprotocol/inspector # Streamable HTTP, URL http://localhost:8000/mcp
```

### 4. Talk to the deployed agent

```bash
python src/invoke.py "Show me all collateral types"

# Two-step write confirmation: reuse the session id printed by the first call
python src/invoke.py "Create a collateral type called Boat Equipment"
python src/invoke.py --session <session-id> "Yes, go ahead"

streamlit run src/ui.py             # Streamlit demo UI on http://localhost:8501
```

`invoke.py` and `ui.py` read `.env` and `bootcamp.env` from this folder, and call the agent with
your `poc-agents` SSO login.

### 5. Deploy

```bash
source .venv/bin/activate
aws sso login --profile poc-agents

./build_and_deploy.sh --build-only  # build both zips into .build/, no AWS calls - try this first
./build_and_deploy.sh               # build, upload, deploy the <TEAM_PREFIX>-capstone stack
# Windows (Git Bash): bash build_win.sh [--build-only | --no-deploy]
```

- The scripts build two Linux ARM64 zips from `src/`: the MCP package (`src/mcp/` + `src/services/`)
  and the agent package (`src/agent/` + `los_agents_common`). They upload them under versioned S3
  keys and deploy `template.yml`.
- Team values (`TEAM_PREFIX`, optional `SERVICE_REPO`, `ENABLE_REASONING`) come from `config.env` if
  it exists, otherwise from `.env`. Shared values come from `bootcamp.env`.
- `los_agents_common` is taken from `cync-los-ai-agents-service` cloned next to this repo. Set
  `SERVICE_REPO=/path/to/cync-los-ai-agents-service` in `.env` if your clone is somewhere else.
- The deployed runtimes do **not** use the top-level `requirements.txt`: each package installs its
  own `src/agent/requirements.txt` / `src/mcp/requirements.txt`, which carry the same version pins.
- Every code change: `pytest src/tests -q && ./build_and_deploy.sh`. A new S3 key is used every
  time, so the runtime always picks up the new code.

## Demo

### Sample read query
```
> Show me all collateral types

Here are the available collateral types:

| ID      | Name                      | Code    | System |
|---------|---------------------------|---------|--------|
| 1000001 | Account Receivables       | ACCREC  | Yes    |
| 1000003 | Equipment                 | EQP     | Yes    |
...
```

### Sample write (confirmation gate)
```
> Create a collateral type called Heavy Machinery

| Field       | Value         |
|-------------|---------------|
| Type Name   | Heavy Machinery |
| Type Code   | HEAVMACH      |
| System Type | No (custom)   |

Would you like to confirm? (Reply "Yes, go ahead")

> Yes, go ahead

Collateral type "Heavy Machinery" (ID: 1000013) created successfully.
```

See [`docs/evals.md`](docs/evals.md) for 5 eval presets covering all scenarios.

## Challenges & learnings

- **ARM64 cross-compilation on Windows** — `uv pip install --python-platform aarch64-manylinux_2_28`
  is mandatory; `pip` on Windows produces x86-64 extensions that crash the ARM64 runtime.
- **Double-encoded Unicode in docstrings** — Windows `cp1252` vs UTF-8 mismatch caused
  `check_day.py` to crash reading source files; fixed by keeping docstrings ASCII-only.
- **Strands streams tool calls as chunk events** — `<function_calls>` XML appears inline in
  the SSE stream; fixed with `_strip_tool_xml()` in `invoke.py` and `_clean()` in `ui.py`.
- **Catalog ID resolution** — the LOS API returns integer catalog IDs (e.g. `1000008` = "1st lien").
  Read tools resolve these to human-readable strings by joining the catalog table.

## Future improvements

- Add search / filter tools (search by entity, value range, type)
- Persist session history to DynamoDB for multi-device access
- Add a webhook-based notification tool when a pledge changes
- Extend confirmation gate to bind token to user identity and session turn (matches production)
