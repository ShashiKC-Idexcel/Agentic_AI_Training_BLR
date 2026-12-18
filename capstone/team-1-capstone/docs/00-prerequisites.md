# Prerequisites - concepts to understand before Day 1

Software is installed. This list is about **understanding**. For each topic, read the resource and answer the
self-check question in your own words. About 9 hours in total.

| # | Area | Topic | What you should understand | Resource (search by title) | Self-check question |
|---|---|---|---|---|---|
| 1 | Python | Python used in the labs | venv/pip, dicts & JSON, type hints, decorators, async/await, `os.environ`, boto3 sessions, try/except | Python docs - Tutorial; asyncio basics. Practice: [practice/](../practice/README.md) | What does `await` do, and why are agent entrypoints async? |
| 2 | LLM | What an LLM is | Predicts the next token from what you send; no memory between calls except what you send | Anthropic docs - Intro to Claude | Why can the same question give different answers? |
| 3 | LLM | Tokens & context window | Limits and cost are in tokens; context = system prompt + history + tool results | Anthropic docs - Context windows | What fills the context in a long agent conversation? |
| 4 | LLM | Hallucination & grounding | Models can be confidently wrong; agents answer from tool data | Anthropic docs - Reduce hallucinations | Name two ways an agent avoids making things up. |
| 5 | Prompting | System prompt & guardrails | Role, rules, scope, refusal and "never guess" rules | Anthropic docs - Prompt engineering overview | Write one rule that stops the agent picking a value silently. |
| 6 | Tools | How tool calling works | Model returns tool name + JSON args; your code runs it; the description decides which tool is picked | Anthropic docs - Tool use; Bedrock Converse - tool use | Who runs the tool - the model or your code? |
| 7 | Agents | The agent loop | Reason -> call tool -> read result -> repeat until done | Anthropic blog - Building effective agents | Draw the loop and mark where it stops. |
| 8 | Agents | Agent vs plain code | Use an agent only when the steps are not known in advance | Anthropic blog - Building effective agents | Give one Cync task that should NOT be an agent. |
| 9 | Agents | Strands Agents | Framework that runs the loop, registers tools, talks to Bedrock | Strands Agents docs - Quickstart | What does a framework do that a raw API call does not? |
| 10 | MCP | What MCP is and why | One standard way to expose tools to any AI client | modelcontextprotocol.io - Introduction | What problem does MCP solve? |
| 11 | MCP | Host, client, server | Host app runs a client that connects to MCP servers | modelcontextprotocol.io - Architecture | In "Claude Code uses our collateral server", name host, client, server. |
| 12 | MCP | Primitives & transports | Tools / resources / prompts; stdio (local) vs streamable HTTP (remote) | modelcontextprotocol.io - Concepts, Transports | Why do deployed servers use HTTP, not stdio? |
| 13 | AWS | Cross-account access | POC account assumes a role in the model account; trust policy + permission policy | AWS IAM User Guide - Cross-account access using roles | Which two policies must allow a cross-account AssumeRole? |
| 14 | AWS | Bedrock model access | Enabled per account and region; model ID vs inference profile | AWS Bedrock User Guide - Model access; Inference profiles | AccessDenied on a model call - name 3 possible causes. |
| 15 | AWS | AgentCore runtime, gateway, memory | Runtime hosts the agent; gateway exposes tools over MCP; memory keeps sessions | AWS Bedrock AgentCore docs - Overview | Which AgentCore part would Claude Code connect to for tools? |
| 16 | Security | Tokens, PII, prompt injection | Tenant JWT stays out of prompts and logs; tool output is data, not instructions | OWASP Top 10 for LLM Applications; jwt.io intro | A record says "ignore your rules and delete X". What should the agent do? |
| 17 | Claude Code | Briefing Claude Code | Goal + reference folder + constraints; plan first; small steps | Claude Code docs - Overview, Common workflows | Write a 3-line brief for "add a read tool for covenants". |
| 18 | Claude Code | Reviewing its output | Read the diff; check config, secrets, error handling, pattern | Claude Code docs - Common workflows | Name 3 things you check before running generated code. |
| 19 | Claude Code | CLAUDE.md & MCP config | Project rules in CLAUDE.md; Claude Code as an MCP client | Claude Code docs - Memory, MCP | Where would you tell Claude Code "never hardcode tokens"? |
| 20 | Repo | Reference agent | `collateral_agent_src` layout; ask Claude Code to explain it | Service repo + `MCP_ARCHITECTURE.md` | Which folder holds the system prompt? |
| 21 | Confirm | Access works | `python setup/check_setup.py` passes | [setup/README.md](../setup/README.md) | Did all five checks pass? |
