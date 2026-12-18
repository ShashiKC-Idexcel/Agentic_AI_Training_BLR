# Day 04 – Running the agent on AgentCore Runtime

## What I covered
- **Lab 7 Part A** (`code/agent/hello_runtime.py`): a bare `BedrockAgentCoreApp` entrypoint streaming
  `thinking`, two `chunk`s, `done`.
- **Lab 7 Part B / Lab 8**: the team capstone (commitments) built on the starter and deployed as stack
  `team-5-capstone` - see [`capstone/team-5`](../../../capstone/team-5/).
- Deploy findings: the starter's unpinned `agent/requirements.txt` pulled `mcp-proxy-for-aws` 2.x and crashed at cold
  start (pinned to the service repo versions); the gateway ends its MCP session after 900 s, so the agent reloads its
  tools every 10 min; another team deploying with our prefix replaced our agent until they changed prefix.
- Checkpoint answers: `code/notes/day-4.md`.

## How to run (from the bootcamp folder, venv active)
```bash
cd participants/dineshbabu/agent && python hello_runtime.py      # terminal 1
curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi"}'
```

## Key learnings / questions
- ARM64 builds and timestamped S3 keys - otherwise `NotStabilized` or a deploy that changes nothing.
- Check the agent runtime log first: the CloudFormation message only says "process exited unexpectedly".
