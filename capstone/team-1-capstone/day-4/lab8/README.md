# Lab 8 - Deploy & connect end to end - 60 min

**Claude Code: 🛠 Builder for your tools; you run the build/deploy script and every AWS command yourself**,
and must be able to say what each step does.

**Capstone team lab.** Every member runs at least one of the commands below and can say what it does; the
checkpoint is answered by each person on their own.

**Goal:** deploy your team's capstone starter to **Idexcel_Customers (614414489128)** and get an end-to-end answer -
then add your first write tool.

## Steps

1. Read `teams/<TEAM_PREFIX>/capstone/build_and_deploy.sh` top to bottom. Write one line per step in your own notes.
2. Deploy:
   ```bash
   aws sso login --profile poc-agents
   ./build_and_deploy.sh
   ```
3. Talk to it:
   ```bash
   python invoke.py "<a question your read tools can answer>"
   ```
4. Change one tool description, redeploy, and confirm the new behaviour - prove the versioned key worked.
5. Add your first **write** tool in `mcp/tools/crud_tools.py` behind the confirmation gate (Claude Code may write it;
   you review). Test it locally with `pytest`, redeploy, then:
   ```bash
   python invoke.py "Create <thing> ..."                          # preview + requiresConfirmation
   python invoke.py --session <same-session> "Yes, go ahead"       # writes
   ```
   Only against the POC test tenant.

## Done when

- [ ] `<TEAM_PREFIX>-capstone` stack deployed; outputs printed
- [ ] End-to-end answer from real LOS data via `invoke.py`
- [ ] Redeploy picked up a change
- [ ] One write tool works through preview -> confirm
- [ ] Checkpoint answered

## Checkpoint (no Claude Code)

1. Why ARM64, and what does the failure look like if you forget?
2. Why does the script put a timestamp in the S3 key?
3. Which permission lets the deployed runtime reach Sonnet 4.6, and in which account is each half of it set?
4. Why does the write tool need a second call, and what stops the model confirming on the user's behalf?

## Hints

<details><summary>NotStabilized / runtime won't start</summary>

Wrong architecture - only build with the script. Or the MCP server crashed on import: run `python mcp/server.py` locally first.
</details>

<details><summary>Agent says it has no tools</summary>

The agent loads tools once at cold start. Check the MCP runtime started and the gateway target exists; redeploy.
</details>

<details><summary>Agent can't reach the model when deployed</summary>

The runtime role must be allowed to assume `CROSS_ACCOUNT_ROLE`, and the role must trust it - if it doesn't, ask the trainer.
Logs are Day 5 - for now check the stack parameters.
</details>
