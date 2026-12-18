# Lab 6 - Through the gateway - 45 min

**Claude Code: used as an MCP *client* here, not as a coder.** You type the configuration and commands yourself.

**Goal:** connect Claude Code to your local server, then to the POC gateway, and see the token forwarded by the interceptor.

## Steps

1. Add your local server to Claude Code:
   ```bash
   claude mcp add --transport http my-local http://localhost:8000/mcp
   ```
   Ask Claude Code: *"Call describe_token and ping on my-local."*
2. Add the POC gateway (URL from the trainer; the header carries your tenant token):
   ```bash
   claude mcp add --transport http poc-gateway "$AGENTCORE_GATEWAY_URL" \
     --header "Authorization: Bearer $TENANT_TOKEN"
   ```
3. **Predict:** what name will the gateway give your tools? Then ask Claude Code to list the gateway's tools and call one read tool.
4. Read `globalassist_agent_src/mcp/interceptor.py` yourself. Find the line that sets `params._meta`.
5. On the whiteboard: where did the token travel? (Header -> interceptor -> `params._meta.auth_token` -> tool.)

Logs come on Day 5 - today, judge by the answers.

## Done when

- [ ] Claude Code calls your local server
- [ ] Claude Code calls a tool through the POC gateway and gets real data
- [ ] Checkpoint answered

## Checkpoint (no Claude Code)

1. Why does the interceptor exist? What would break without it?
2. Does the interceptor merge or replace `params._meta`? What's the consequence?
3. How does a deployed *agent* (not Claude Code) authenticate to the gateway?

Hints: [hints.md](hints.md)

> Remove the gateway entry afterwards (`claude mcp remove poc-gateway`) - the token in it expires and shouldn't linger.
