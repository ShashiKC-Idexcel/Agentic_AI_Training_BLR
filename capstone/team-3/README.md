# Loan Assistant for Cync LOS

**Team name:** team-3 (Loans)
**Members:** Vasanth, Vasuki, Rajesh

## Problem statement
Loan officers in Cync LOS move through many screens to answer simple questions ("which loans are in process
for this borrower?", "what exceptions are open on this loan?") and to do routine work such as creating or
withdrawing a loan application. Each screen needs the exact borrower, loan type, product and catalog values.

This assistant lets them do that in plain language, while LOS stays the source of truth: every answer comes from
the LOS API, and nothing is saved without the user seeing a preview and confirming it.

## Solution overview
- **One agent** (Strands, Claude Sonnet 4.6 on Amazon Bedrock) running on **AgentCore Runtime**.
- **17 MCP tools** on the LOS REST API, served by a FastMCP server on its own AgentCore Runtime and reached
  through an **AgentCore Gateway**:
  - Read: `list_inprocess_loans`, `list_withdrawn_loans`, `list_declined_loans`, `get_loan`,
    `get_loan_general_info`, `search_loans`, `get_loan_exceptions`, `get_loan_files`, `get_loan_types`,
    `get_loan_products`, `search_borrowers`, `search_relationship_managers`, `get_withdrawal_options`,
    `token_check` (diagnostic)
  - Write: `create_loan_record`, `withdraw_loan`, `update_loan_general_info`
- **Safe writes:** a write tool first returns a preview and a confirmation token tied to those exact values; it
  saves only when called again with that token after the user says yes.
- **No guessing:** when a name matches several records (loan types, borrowers and managers often share names),
  the tool returns the allowed choices with their ids instead of picking one.
- **The user's own LOS token** is added to every tool call by the agent code (`AuthTokenHook`); the model never
  sees or supplies it.
- **AgentCore Memory** keeps each conversation for 7 days, so "yes, create it" in a later message works.
- **Chat page** (Chainlit) with a login and saved chat history, plus `invoke.py` for the terminal.

## Architecture

```mermaid
flowchart LR
    U[Loan officer] --> UI[Chat page / invoke.py]
    UI -->|prompt + LOS token| A[Agent<br/>AgentCore Runtime]
    A <--> M[(AgentCore Memory<br/>7-day sessions)]
    A -->|assumes cross-account role| B[Claude Sonnet 4.6<br/>Bedrock + guardrail]
    A -->|SigV4| G[AgentCore Gateway]
    G --> S[MCP server<br/>AgentCore Runtime]
    S -->|user's token| L[Cync LOS REST API]
```

Everything is in one CloudFormation stack ([src/template.yml](src/template.yml)): the two runtimes, the gateway and
its target, and the memory.

## Tech stack
- Language / framework: Python 3.13, Strands Agents, FastMCP, Chainlit (chat page)
- LLM / model provider: Claude Sonnet 4.6 on Amazon Bedrock, through a cross-account role and a Bedrock guardrail
- Tools / APIs / vector DB: Cync LOS REST API; Amazon Bedrock AgentCore (Runtime, Gateway, Memory); CloudFormation;
  SQLite for the chat page's history. No vector DB.

## Setup & run

> **This code needs the Cync bootcamp environment.** The agent is built on `los_agents_common` from the
> internal `cync-los-ai-agents-service` repo, and deploying uses the shared bootcamp AWS settings. It cannot run
> from a clean clone of this repo alone; the steps below assume access to both.

Settings: copy [`.env.example`](../.env.example) and [`bootcamp.env.example`](../bootcamp.env.example) (in
`capstone/`) and `src/config.env.example` to the same names without `.example`, and fill them in. Never commit them.

**Tests** (offline, no AWS or LOS calls):
```bash
cd src
pip install pytest httpx "mcp<2" bedrock-agentcore strands-agents
python -m pytest tests -q          # 76 tests; the agent tests are skipped without los_agents_common
```

**MCP server locally**, then open the MCP Inspector at `http://localhost:8000/mcp`:
```bash
cd src/mcp
pip install -r requirements.txt
LOS_API_BASE_URL=<LOS API URL> python server.py
```

**Deploy and call the agent** (run from the team's folder in the bootcamp repo, which provides the shared settings
and `los_agents_common`):
```bash
./build_and_deploy.sh
python invoke.py "Show the latest 5 in-process loans"
python invoke.py --session <session id from above> "Yes, create it"
```

**Chat page:**
```bash
cd src/loan-chat-ui
pip install chainlit boto3 python-dotenv sqlalchemy aiosqlite greenlet
cp .env.example .env               # login, and optionally TENANT_TOKEN
chainlit run app.py --port 8001    # then open http://localhost:8001
```
LOS tokens expire after about 10 minutes; put a fresh one in `.env` (no restart needed).

## Demo
Example conversation (create, with a preview before saving):

> **User:** Create a loan called Team3-003 for borrower Vasuki and manager vasantha
> **Agent:** Two borrowers are named "Vasuki" - which one? *(table with status, city and relationship manager)*
> **User:** The first one, application date today, amount 1 crore, type Agriculture, product Cattle
> **Agent:** Cattle needs a loan structure: Revolving Line of Credit or Term? ... *Preview:* Team3-003, Vasuki,
> 10,000,000 USD, Agriculture / Cattle / Term. Shall I create it?
> **User:** Yes
> **Agent:** Created application XYZ00000xxxxx.

![img.png](img.png)
![img_1.png](img_1.png)

## Challenges & learnings
- **Gateway sessions expire after 15 minutes** ("Session terminated"). Loading the tools on every request instead
  of once at start-up fixed it.
- **Memory:** the starter agent forgot every message, so a write could never be confirmed. AgentCore Memory with one
  session id per conversation fixed it; the user's token is never stored.
- **Saving can take longer than reading.** A 10-second timeout reported failures for loans that were in fact
  created; writes now wait 60 seconds, and an unclear result says "may or may not have been saved".
- **Names repeat in LOS** (e.g. three loan types called "Commercial and Industrial (C&I)"), so tools return choices
  with ids rather than guessing.
- **Optional-looking but required fields** confuse both people and models; each tool's form now marks exactly what
  is required, and the loan type -> product -> structure order is enforced.
- **LOS tokens last about 10 minutes**, which matters for demos.
- **Pinned library versions:** a new release of `mcp-proxy-for-aws` crashed the agent at start-up.

## Future improvements
- Fix `update_loan_general_info`: it does not yet send the full record that the LOS update API expects.
- Per-user sign-in on the chat page, so each person acts with their own LOS token instead of one shared token.
- Loan purpose and borrower contacts when creating a loan.
- An evaluation set of test questions run before every deploy.
