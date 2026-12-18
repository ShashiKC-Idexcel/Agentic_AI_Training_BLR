# Lab 6 hints

<details><summary>Hint 1 - tool names look like `target___get_thing`</summary>

The gateway prefixes tools with the target name and `___`. `initialize_tools()` in the service repo strips it for agents.
</details>

<details><summary>Hint 2 - 401 / "no token"</summary>

Is the header exactly `Authorization: Bearer <jwt>`? Is the token fresh? Check with `claude mcp list` that the server entry is there.
</details>

<details><summary>Hint 3 - why the interceptor?</summary>

The gateway calls the MCP Runtime with a SigV4-signed request; the caller's `Authorization` header does not survive that hop.
The interceptor copies it into `params._meta` (replacing what was there) so the tool can still read it.
</details>

<details><summary>Hint 4 - how does an agent (not Claude Code) call the gateway?</summary>

`initialize_tools()` in `los_agents_common/agentcore/mcp_tools.py` - an `MCPClient` over
`aws_iam_streamablehttp_client` (SigV4) using `AGENTCORE_GATEWAY_URL`. You'll wire this on Day 4.
</details>
