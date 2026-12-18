# Setup

Laptops already have Python 3.13, the AWS CLI, SAM CLI, Node.js (for MCP Inspector) and Claude Code.
This page wires them to the **two POC accounts**.

## 0. Initial setup with `cync`

Before anything below, install [cync-Los-agentic-engineering](https://github.com/idexcel-technologies-pvt-ltd/cync-Los-agentic-engineering)
(see its README), run `cync` in a terminal and complete the setup it prompts for. Details: [PREREQUISITES.md](../PREREQUISITES.md#initial-setup-with-cync).

## The two accounts

| Account | ID | Used for | SSO permission set |
|---|---|---|---|
| **Idexcel_Customers** ("POC agents") | 614414489128 | Agents, Lambdas, AgentCore Runtime, gateways, MCP servers, logs | `CYNC-LOS-POC-Dev-PS` |
| **Los_Poc_Bedrock** ("model account") | 382773571874 | Bedrock models - **Claude Sonnet 4.6** (US inference profile, `us-east-1`), embeddings | `Los-Poc-Bedrock-PrmSet` |

Your code runs in **POC agents** and reaches the model by assuming `CROSS_ACCOUNT_ROLE` in **Los_Poc_Bedrock**
(see [docs/02-model-connection.md](../docs/02-model-connection.md)).

## 1. Connect to AWS (one command)

You only need one AWS profile, `poc-agents`. Run:

```bash
bash setup/connect_aws.sh
```

It creates the profile for you (account, permission set and region are built in), opens your browser to sign in,
and checks you landed in the right account. You should see `Connected: account 614414489128`.
Re-running it is safe. Next time you only need `aws sso login --profile poc-agents`.

You do **not** need a profile for the model account. Your code reaches the model by assuming `CROSS_ACCOUNT_ROLE`
(see section 3). If the trainer asks you to look at Bedrock invocation logs on Day 5, add `--with-bedrock` to the same command.

## 2. Python environment

```bash
cd cync-agent-bootcamp
python3 -m venv .venv
source .venv/bin/activate
pip install -r setup/requirements.txt
```

## 3. Configuration

```bash
cp setup/env.example .env
```

Fill in only your own values: `PARTICIPANT` (your name, for your lab folder) and your capstone `TEAM_PREFIX`.
`TENANT_TOKEN` comes on Day 2.

Everything everyone shares - the cross-account role, model, guardrail, region, and later the LOS and gateway URLs -
is already in **`bootcamp.env`** at the bootcamp root, set by the trainer. Don't edit it or copy it into `.env`. `.env` is git-ignored - never commit it.

## 4. Check everything

```bash
python setup/check_setup.py
```

| Check | Fixes if it fails |
|---|---|
| Python version and packages | Re-run `pip install -r setup/requirements.txt` inside the venv |
| Settings present | `PARTICIPANT` / `TEAM_PREFIX` in your `.env`; anything else - tell the trainer (it's in `bootcamp.env`) |
| POC identity (`sts get-caller-identity`) | `aws sso login --profile poc-agents` |
| Assume the cross-account model role | Tell the trainer - the role's trust policy may not include you yet |
| One small Bedrock call (Sonnet 4.6) | Check region and `MODEL_ID`; model access is per account and region |

All green = ready for Day 1.

## 5. Claude Code

Open the `cync-los-ai-agents-service` repo in Claude Code and ask:

> Explain what collateral_agent_src does, folder by folder, in under 15 lines.

A sensible answer means Claude Code is ready.
