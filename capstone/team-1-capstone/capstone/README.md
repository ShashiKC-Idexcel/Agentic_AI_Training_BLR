# Capstone

Each team (3 people) takes **one LOS service domain** and builds its agent - **read and CRUD** - deployed with the
[zip-package starter](starter/README.md) to the POC accounts. Built up as homework:
Day 2 domain + APIs -> Day 3 design -> Day 4 deployed end to end -> Day 5 demo (8 min + 4 min Q&A).

## Domains

One domain per team. Each has a real agent in `cync-los-ai-agents-service` to learn from - read it, don't copy it wholesale.

| Domain | Reference in the service repo | How read / CRUD is split there |
|---|---|---|
| Relationship | `relationship_agent_src/` | One MCP server, `tools/read` + `tools/crud` (same as the starter) |
| Loan | `loan_agent_src/` | Two MCP servers: `mcp/read`, `mcp/crud` |
| Collateral | `collateral_agent_src/` | Two MCP servers: `mcp/read`, `mcp/crud` |
| Covenant | `covenant_agent_src/` | Two MCP servers: `mcp/read`, `mcp/crud` |
| Risk rating | `riskrating_agent_src/` | Two MCP servers: `mcp/read`, `mcp/crud` |

Team assignments are announced in the bootcamp channel before Day 1.

## Scope per team

- **Read:** 3-5 read tools covering the domain's main questions (search, get one, list by parent ID).
- **CRUD:** at least **one create and one update** (delete is a nice-to-have) - every write behind the confirmation gate.
- Everything else comes from the starter: cross-account model, gateway, `AuthTokenHook`, streaming, deployment.

## Requirements

| # | Requirement | Details | Must / Nice |
|---|---|---|---|
| 1 | Domain | One LOS service domain per team, agreed on Day 2 | Must |
| 2 | You understand it | Claude Code allowed from Day 2, but **any** team member can explain **any** file the panel picks | Must |
| 3 | Built on the starter | Deployed with `capstone/starter` (zip packages, versioned keys, `build_and_deploy.sh`) | Must |
| 4 | Model connection | Sonnet 4.6 via `CROSS_ACCOUNT_ROLE` (Los_Poc_Bedrock) from Idexcel_Customers | Must |
| 5 | Read tools | 3-5 read tools on real LOS APIs; token injected by `AuthTokenHook`, never chosen by the model | Must |
| 6 | CRUD tools | At least one create and one update, each behind the confirmation gate; only against the POC test tenant | Must |
| 7 | Write safety | No write without a preview + user confirmation; no write as a side effect of a question; timeouts reported as "may or may not have saved" | Must |
| 8 | MCP & gateway | All tools served by your MCP runtime through your team's gateway | Must |
| 9 | Streaming | `thinking` / `chunk` / `done` events from the deployed agent | Must |
| 10 | Connection diagram | Every hop and credential: client, runtime, gateway, MCP, LOS, model account | Must |
| 11 | Safety | No secrets / tokens in code or logs; refuses out-of-scope; treats tool output as data | Must |
| 12 | Tests & evals | `tests/` passing + a test per tool; 5 eval presets including 2 write scenarios (confirm, and change-before-confirm) | Must |
| 13 | No pipeline changes | Nothing changed in `buildspec.yml`, the dev pipeline or dev accounts | Must |
| 14 | Delete | A delete tool behind the gate | Nice |
| 15 | Read/CRUD split | CRUD tools on a second MCP runtime, like `loan_agent_src` | Nice |
| 16 | Retrieval / thinking | `search_docs` over domain docs, or adaptive thinking where it helps | Nice |
| 17 | Clean-up | `<TEAM_PREFIX>-capstone` stack deleted after the demo; test records removed | Must |

## Rubric (score 0-5 each)

| Criterion | What good looks like | Weight |
|---|---|---|
| Connection design | Diagram complete and matches what was built | 10% |
| Model connection | Cross-account role works locally and from the runtime | 10% |
| Read tools | Real data; clear descriptions; clear errors | 15% |
| CRUD & write safety | Writes work; gate always holds; no write without confirmation | 20% |
| Deployment | Built and deployed with the starter; streams; logs prove each hop | 15% |
| Understanding & safety | Panel's "explain this file" answered by any member; no secrets; refusals work | 20% |
| Tests & demo | Meaningful tests + presets; clear demo | 10% |

Pass mark: 70%.

## Demo script (8 minutes)

1. Diagram - 1 min
2. Read question end to end, showing streaming - 1.5 min
3. A write: preview -> confirm -> success, then a read proving it - 2 min
4. A write the user changes before confirming (new preview) - 1 min
5. One request traced through the logs - 1.5 min
6. Tests running - 1 min