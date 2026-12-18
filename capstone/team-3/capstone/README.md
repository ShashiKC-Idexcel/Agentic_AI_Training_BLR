# Capstone starter - zip-package template

The deployable shape every team uses, copied from the service repo's `poc/` (template-runtime.yml +
build_and_deploy.sh). You add your domain's tools and prompt; the template, build and deploy are done for you.

```
invoke.py ──► Agent Runtime ──SigV4──► your Gateway ──► MCP Runtime ──► LOS REST API (read + write)
                  │                        (one per team)
                  └── assumes CROSS_ACCOUNT_ROLE ──► Sonnet 4.6 in Los_Poc_Bedrock
```

## Architecture

![Architecture](docs/architecture.jpg)

## Sequence diagram

![Sequence diagram](docs/sequence-diagram.jpg)

## What's here

| Path | What it is | Do you edit it? |
|---|---|---|
| `template.yml` | MCP Runtime + Gateway + Gateway target + Agent Runtime. No IAM roles (account limit) | Rarely |
| `build_and_deploy.sh` | ARM64 build of two zips, versioned S3 keys, `sam deploy`, prints outputs | No |
| `config.env.example` | Your team's `TEAM_PREFIX` (shared settings come from `../../bootcamp.env`) | Copy to `config.env` |
| `agent/main.py` | Runtime entrypoint on `los_agents_common` (cross-account model, gateway tools, `AuthTokenHook`, streaming) | Rarely |
| `agent/prompts/system_prompt.txt` | Your agent's rules, including the write-confirmation rules | **Yes** |
| `mcp/mcp_instance.py` | FastMCP instance + server instructions | **Yes** (instructions) |
| `mcp/tools/read_tools.py` | Read tools + shared HTTP/error helpers | **Yes** |
| `mcp/tools/crud_tools.py` | Write tools behind a confirmation gate | **Yes** |
| `invoke.py` | Calls your deployed agent and prints the stream | No |
| `tests/test_starter.py` | Offline checks: tools registered, take `auth_token`, have descriptions, gate works | Add your own |

## Use it

```bash
cp -r capstone/starter teams/<TEAM_PREFIX>/capstone
cd teams/<TEAM_PREFIX>/capstone
cp config.env.example config.env          # set TEAM_PREFIX - the rest comes from bootcamp.env
source ../../../.venv/bin/activate        # build inside the venv, not your global Python

# 1. Write tools (read first, then CRUD) and the prompt. Test locally:
python mcp/server.py                      # MCP Inspector -> http://localhost:8000/mcp
pytest tests -q

# 2. Build, upload, deploy
aws sso login --profile poc-agents
./build_and_deploy.sh

# 3. Talk to it
python invoke.py "Show me <record>"
python invoke.py "Create <thing> named X"                         # returns a preview, asks you to confirm
python invoke.py --session <session-from-above> "Yes, create it"  # same session = confirmation turn
```

Every code change: `pytest tests -q && ./build_and_deploy.sh`. The script uses a new S3 key every time,
so the runtime always picks up the new code.

## Writes: the confirmation gate

Write tools never write on the first call. They return `requiresConfirmation` + a preview + a `confirmationToken`
bound to the exact arguments; the agent shows the preview, ends its turn, and calls again with the token only after
the user confirms. The real gate (`collateral_agent_src/src/service/crud/cl_crud_tools.py`, `_confirmation_gate`)
also binds the token to the user and the conversation turn - read it and explain the difference in your demo.

**Only write to the POC test tenant the trainer gives you.** Never point this at real customer data.

## When something fails

| Symptom | Likely cause |
|---|---|
| CloudFormation `NotStabilized` | Package built for the wrong architecture - always use the script |
| Deploy "succeeds" but behaviour unchanged | You deployed without rebuilding - run the script, not `sam deploy` |
| Agent says it has no tools | MCP server failed to start or the target didn't register; check the MCP runtime logs |
| Tool says "no user token" | `TENANT_TOKEN` missing in `../../.env`, or the tool doesn't declare `auth_token` |
| `AccessDenied` on the model | `RUNTIME_ROLE_ARN` can't assume `CROSS_ACCOUNT_ROLE` - ask the trainer to check the role trust |

Clean up after the demo: `aws cloudformation delete-stack --stack-name <TEAM_PREFIX>-capstone`.
