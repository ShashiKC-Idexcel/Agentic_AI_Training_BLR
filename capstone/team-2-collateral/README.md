# Team 2 – Collateral Agent

**Team name:** Team 2 – Collateral  
**Group leader / participant:** Venkatasai P  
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

![Architecture](docs/architecture.svg)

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

```bash
cd src

# Install dependencies
pip install -r agent/requirements.txt
pip install -r mcp/requirements.txt

# Copy env template and fill in your values
cp ../.env.example .env

# Run tests
pytest tests -q

# Start the MCP server locally (inspect via http://localhost:8000/mcp)
python mcp/server.py

# Invoke the deployed agent
python invoke.py "Show me all collateral types"

# Two-step write confirmation
python invoke.py "Create a collateral type called Boat Equipment"
python invoke.py --session <session-id> "Yes, go ahead"

# Launch the Streamlit demo UI
streamlit run ui.py
```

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




## Local setup (one venv for everything)

`capstone/team-2-collateral/requirements.txt` installs everything the capstone imports locally:
the bootcamp packages (boto3, Strands, AgentCore, MCP, httpx, requests, python-dotenv, Streamlit,
pytest) and the shared **`los_agents_common`** package.

`los_agents_common` is not on PyPI. It comes from `cync-los-ai-agents-service`, so clone that repo
**next to** this one first:

```
<workspace>/
├── Agentic_AI_Training_BLR/        # this repo
│   └── capstone/team-2-collateral/ # run the pip command below here
└── cync-los-ai-agents-service/     # provides shared/python/los_agents_common
```

```bash
# from the Agentic_AI_Training_BLR root
git clone https://github.com/cync-los/cync-los-ai-agents-service.git ../cync-los-ai-agents-service

python3.13 -m venv .venv            # Python 3.13, same as AgentCore Runtime
source .venv/bin/activate           # Windows: .venv\Scripts\activate

cd capstone/team-2-collateral
pip install -r requirements.txt     # run it HERE: pip resolves the los_agents_common path from this folder
```

`los_agents_common` is installed in editable mode (`-e`), so changes pulled into the service repo are
picked up without reinstalling. No `sys.path` changes are needed to import it.

If pip says the path `../../../cync-los-ai-agents-service/...` "is not a valid editable requirement",
you ran it from another folder or the service repo is not cloned next to this repo.

No local clone? Replace the `-e ../../../cync-los-ai-agents-service/...` line in `requirements.txt` with
the commented `git+https://...` line below it. That needs read access to the private service repo.

Notes:

- The versions of `strands-agents`, `bedrock-agentcore`, `mcp-proxy-for-aws` and `mcp` are pinned to
  the ones the production agents use. Newer releases break the agent at start, so raise them together
  and only after testing.
- This file is for your local venv only. A deployed capstone is packaged from its own
  `src/agent/requirements.txt` and `src/mcp/requirements.txt`; set `SERVICE_REPO` in the capstone's
  `config.env` to the service repo path so the build can add `los_agents_common` to the agent package.
- Settings and the tenant token go in a `.env` copied from `.env.example`. Never commit it.
