# Prerequisites - get these before Day 1

Access requests take days, so start **at least one week before** the bootcamp. Tick each item; on the morning of
Day 1 there is no time to wait for approvals.

In the tables, **You do** says what you need to do for each item. If something is still missing a few days before
Day 1, post in the bootcamp channel.

Concepts to study (LLM, MCP, agents, cross-account access) are separate: [docs/00-prerequisites.md](docs/00-prerequisites.md).

---

## 1. Repository access (GitHub)

| ✔ | Item | Why you need it | You do | How to check |
|---|---|---|---|---|
| ☐ | **[cync-los-ai-agents-service](https://github.com/cync-los/cync-los-ai-agents-service)** (read) | **This bootcamp lives inside it** (`cync-agent-bootcamp/`), next to the reference agents, MCP servers and `los_agents_common` the labs read | Request read access to the `cync-los` org repo | `git clone` works; `shared/python/los_agents_common` exists |
| ☐ | **[cync-Los-agentic-engineering](https://github.com/idexcel-technologies-pvt-ltd/cync-Los-agentic-engineering)** (read) | **Do this one first.** It handles the initial agent and repo setup: install it as its README describes, then run `cync` in a terminal and follow the prompts | Request read access to the `idexcel-technologies-pvt-ltd` org repo | `cync` runs in a new terminal and its setup steps complete |
| ☐ | GitHub account linked to your company email, with **SSO authorized** for both orgs | Org repos refuse access until SSO is authorized for your token / SSH key | Authorize SSO for your token / SSH key | GitHub -> Settings -> SSH keys / tokens -> "Configure SSO" shows both orgs authorized |

### Initial setup with `cync`

1. Get access to `cync-Los-agentic-engineering` and install it by following **its README**.
2. Open a new terminal and run:
   ```bash
   cync
   ```
3. Follow the prompts - it walks you through the initial agent and repo setup. Finish every step before moving on.
4. Then continue with the rest of this page (AWS profiles, `.env`, `check_setup.py`).

If `cync` is "command not found", open a fresh terminal (so your shell picks up the install), then re-check the install
steps in that repo's README. Still stuck - post in the bootcamp channel before Day 1, not on the morning.

The bootcamp is the `cync-agent-bootcamp/` folder of `cync-los-ai-agents-service`; run every command from that folder.

**Only work inside `cync-agent-bootcamp/`** - your lab code goes in `participants/<your-name>/`, your capstone team's in `teams/<team>/capstone/`. Never change the
`*_agent_src` folders or `shared/`, and never push to `master_2.0` or other shared branches; the trainer will tell you how to share your capstone team's work.

## 2. AWS access

| ✔ | Item | Why | You do | How to check |
|---|---|---|---|---|
| ☐ | **POC account - Idexcel_Customers** (614414489128), permission set `CYNC-LOS-POC-Dev-PS` | Where agents, Lambdas, gateways and MCP servers run; deploy + logs | Check it appears on your AWS SSO portal | `aws sts get-caller-identity --profile poc-agents` shows 614414489128 |
| ☐ | **Bedrock POC account - Los_Poc_Bedrock** (382773571874), permission set `Los-Poc-Bedrock-PrmSet` | Model account: Sonnet 4.6, Titan embeddings, model invocation logs | Check it appears on your AWS SSO portal | Day 5 only: `bash setup/connect_aws.sh --with-bedrock`, then `aws sts get-caller-identity --profile poc-bedrock` shows 382773571874 |
| ☐ | **MFA** set up on the AWS SSO portal | Login is blocked without it | Set up MFA | You can sign in to both portals |
| ☐ | Access to the **cross-account model role** (`CROSS_ACCOUNT_ROLE`) | Lab 1 - calling the model from your laptop | Run the check; report if it fails | `python setup/check_setup.py` passes the "assume role" check |
| ☐ | **Deploy rights** in Idexcel_Customers (CloudFormation / SAM, S3 upload, AgentCore) | Day 4 deploy | Nothing now - tested on Day 4 | Day 4 Lab 8 deploys |
| ☐ | **CloudWatch Logs** read in Idexcel_Customers; **Bedrock invocation logs** read in Los_Poc_Bedrock | Day 5 debugging | Open the consoles once | You can open Log groups in the console |

Profile: run `bash setup/connect_aws.sh` once. It sets up `poc-agents` and signs you in. Details: [setup/README.md](setup/README.md).

## 3. LOS API access

| ✔ | Item | Why | You do | How to check |
|---|---|---|---|---|
| ☐ | **Postman** installed, plus the **LOS API collection and environment** for your team's domain | If you haven't used the LOS APIs before: call them by hand first, so you know what each tool will call and what comes back | Install Postman; import the collection you receive | One GET request returns data |
| ☐ | **Dev access token** (tenant JWT) for API and tool calls | Lab 3 onwards; sent as the `Authorization` header | Keep it in `.env` / Postman only (see below) | Postman request returns 200, not 401 |
| ☐ | **POC test tenant** login (LOS UI) where writes are safe | See the records your agent reads, and check what your CRUD tools changed | Log in once | You can log in and see test data |
| ☐ | Your team's **domain** and its read + write API list | Capstone (relationship, loan, collateral, covenant, risk rating) | Note it when teams are announced | You know your domain and its APIs |
| ☐ | **VPN / network** route to the LOS dev API, if required off-site | API calls from your laptop | Ask IT if Postman can't reach the API | Postman request works from the training room network |

### About the dev access token

The dev token is a **fixed tenant JWT for the POC** so tools and API calls work before a real login flow exists
(same idea as `POC_DEV_AUTH_TOKEN` in the service repo's `poc/`). Rules:

- Put it in your **`.env`** (`TENANT_TOKEN=`) or Postman environment - **never in code, never in a commit, never in chat channels or screenshots**.
- It **expires** (usually within hours). If calls start returning 401, ask for a fresh one in the bootcamp channel.
- It only works against the POC test tenant. Never use a production token.

## 4. Laptop and tools

| ✔ | Item | Why | How to check |
|---|---|---|---|
| ☐ | **Claude Code** installed and **signed in** with your company licence | Used as Tutor / Builder from Day 2 | `claude` starts and answers in the `cync-agent-bootcamp` folder |
| ☐ | Python **3.13** | Matches AgentCore Runtime | `python3 --version` |
| ☐ | AWS CLI **v2** | SSO login | `aws --version` |
| ☐ | AWS **SAM CLI** | Capstone deploy | `sam --version` |
| ☐ | **Node.js 18+** | MCP Inspector (`npx @modelcontextprotocol/inspector`) | `node --version` |
| ☐ | **git**, `zip` | Clone; build packages | `git --version`, `zip -v` |
| ☐ | Editor (VS Code / PyCharm) | Labs | - |
| ☐ | **Admin / install rights**, or IT has pre-installed the above | Installing on Day 1 wastes the session | - |
| ☐ | Network allows **PyPI, npm, GitHub and AWS** endpoints (corporate proxy) | `pip install`, the ARM64 package build, MCP Inspector | `pip download boto3 -d /tmp/x` works |

## 5. Python pre-work

| ✔ | Item | Why | How to check |
|---|---|---|---|
| ☐ | **HackerRank Python test** done by the deadline: 10 short problems, one function each, about 1-2 hours (link shared in the bootcamp channel) | Your Python baseline score; the Day 1 review builds on it | Your score shows on the contest leaderboard |
| ☐ | *Optional:* [practice/](practice/README.md) exercises 01-06, 08, 09 and 12 - the same ideas in more depth, offline | Extra warm-up for the labs | `pytest practice/tests -k ex01 -q` |

Write it yourself - **Claude Code and other AI assistants are off** for the HackerRank test and `practice/`.

## 6. Final check (the day before)

```bash
cync                                    # initial setup done? (see §1) - finish its prompts first
git clone <cync-los-ai-agents-service URL> && cd cync-los-ai-agents-service/cync-agent-bootcamp
python3 -m venv .venv && source .venv/bin/activate
pip install -r setup/requirements.txt
cp setup/env.example .env               # fill in PARTICIPANT and TEAM_PREFIX (shared settings are in bootcamp.env)
aws sso login --profile poc-agents
python setup/check_setup.py             # all 5 checks green
```

Post a screenshot of the green `check_setup.py` output (**with no token visible**) in the bootcamp channel.
