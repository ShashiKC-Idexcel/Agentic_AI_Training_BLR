# Cync Agent Bootcamp (Bengaluru)

Five half-day, hands-on sessions on **connecting AI agents to what they need**: the model (cross-account),
LOS APIs, MCP servers through the gateway, and AgentCore Runtime - plus the everyday Global Assist patterns
(streaming, adaptive thinking, embed & retrieve, logs and monitoring).

You already know AWS, SAM and deployments.

## How Claude Code is used this week

Claude Code could do every lab in minutes - and you'd learn nothing. So each lab has a level:

| Level | You | Claude Code | Where |
|---|---|---|---|
| 🚫 **Off** | Type it yourself | Nothing | Day 1, all `practice/` exercises |
| 💡 **Tutor** | Write the code | Explains, asks questions, points to reference code | Day 2-3 Part A (the connection itself) |
| 🛠 **Builder** | Brief, review, explain back | Writes code | Day 2-3 Part B, Day 4-5 |

Every lab ends with an **explain-back checkpoint** you answer without Claude Code. The repo's [CLAUDE.md](CLAUDE.md)
tells Claude Code to stick to these levels. Details: [docs/07-claude-code.md](docs/07-claude-code.md).

## Accounts

| Account | ID | Used for |
|---|---|---|
| Idexcel_Customers (POC agents) | 614414489128 | Agents, Lambdas, AgentCore Runtime, gateways, MCP servers |
| Los_Poc_Bedrock (model account) | 382773571874 | Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`, us-east-1), Titan embeddings |

## Ground rules

- **POC accounts only.** Do not change the dev pipeline, `buildspec.yml` or any dev account resource.
- **Never put tokens or secrets in code or commits.** Use `.env` (git-ignored) or Secrets Manager.
- **Read before you run** anything generated.
- **Clean up** your team's stacks at the end of Day 5.

## Week at a glance

| Day | Theme | Labs | You leave with |
|---|---|---|---|
| [Day 1](day-1/README.md) | Big picture, Python review, model connection | Python review, Lab 1, Lab 2 (+1b stretch) - all 🚫 | A hand-written agent calling Sonnet 4.6 through the cross-account role |
| [Day 2](day-2/README.md) | Connecting to LOS data | Lab 3, Lab 4 (+3b embed & retrieve) | A tool reading real LOS data with the tenant token; guardrails that hold |
| [Day 3](day-3/README.md) | MCP servers & the gateway | Lab 5, Lab 6 | Your tools on an MCP server, called through the POC gateway |
| [Day 4](day-4/README.md) | Running in the POC account | Lab 7, Lab 8 | Your team's agent deployed from the [capstone starter](capstone/starter/README.md), with a first write tool |
| [Day 5](day-5/README.md) | Logs, monitoring, tests, capstone | Debug clinic, smoke tests, demo | A demoed, tested read + CRUD agent for your team's domain |

**Capstone:** each team owns one LOS service domain - relationship, loan, collateral, covenant or risk rating - and
builds its agent with read **and** CRUD tools on the [zip-package starter](capstone/starter/README.md). See [capstone/](capstone/README.md).

Every day: **30 min recap + test → ~2.5 h training → what you achieved**.

## Repo layout

```
CLAUDE.md     Rules Claude Code follows in this repo (Off / Tutor / Builder)
setup/        Account setup, env.example, check_setup.py
docs/         Concept notes - read before the matching day
practice/     12 offline Python exercises with self-checking tests (exercises/ + tests/)
day-N/        Agenda, tasks, and one folder per lab (README with starter code, hints, checkpoint)
participants/ Your own lab code and checkpoint notes (every lab is individual)
teams/        Capstone team folders (the only team work)
capstone/     Team domains (read + CRUD), requirements, rubric, demo script
  starter/    Zip-package template every team deploys with (template.yml, build_and_deploy.sh, agent/, mcp/)
```

## Start here

1. [PREREQUISITES.md](PREREQUISITES.md) - repo, AWS, LOS API and tool access to request **a week before** Day 1.
2. [setup/README.md](setup/README.md) - SSO profiles for both accounts, `.env`, then `python setup/check_setup.py`.
3. [docs/00-prerequisites.md](docs/00-prerequisites.md) - concepts; answer the self-check questions.
4. **Pre-work:** the **HackerRank Python test** (10 short problems, about 1-2 hours, link in the bootcamp channel) before Day 1 - it is your Python baseline score.
   Optional warm-up: [practice/](practice/README.md) exercises 01-06, 08, 09 and 12.

## Docs

| Doc | Topic |
|---|---|
| [01](docs/01-end-to-end-flow.md) | The end-to-end flow and the four connections |
| [02](docs/02-model-connection.md) | Cross-account model access |
| [03](docs/03-los-connection.md) | Agent to LOS data, token path |
| [04](docs/04-mcp-and-gateway.md) | MCP servers, gateway, interceptor |
| [05](docs/05-runtime-in-poc.md) | AgentCore Runtime in the POC account + deployment gotchas |
| [06](docs/06-logs-and-debugging.md) | Logs and debugging (Day 5) |
| [07](docs/07-claude-code.md) | Working with Claude Code without skipping the learning |
| [08](docs/08-global-assist-patterns.md) | Streaming, adaptive thinking, embed & retrieve, monitoring |
| [Glossary](docs/glossary.md) | Terms |

## Reference code (in `cync-los-ai-agents-service` - read, don't modify)

| What | Where |
|---|---|
| Reference agent | `collateral_agent_src/` |
| Cross-account model session | `shared/python/los_agents_common/los_agents_common/agentcore/bedrock_session.py` |
| Token injection into tools | `shared/python/los_agents_common/los_agents_common/agentcore/hooks.py` (`AuthTokenHook`) |
| Loading tools from the gateway | `shared/python/los_agents_common/los_agents_common/agentcore/mcp_tools.py` (`initialize_tools`) |
| Streaming events | `shared/python/los_agents_common/los_agents_common/agentcore/streaming.py` |
| Adaptive thinking | `shared/python/los_agents_common/los_agents_common/agentcore/reasoning_config.py` |
| Embed & retrieve | `globalassist_agent_src/agent/src/service/embed_service.py`, `utils/helpdoc_dynamodb_service.py` |
| MCP server | `collateral_agent_src/mcp/read/` |
| Gateway interceptor | `globalassist_agent_src/mcp/interceptor.py` |
| End-to-end POC (agent + MCP + gateway) | `poc/` |
