# Connection diagram - team-1 Relationship agent

Every hop a request takes, and the credential used on it. Everything runs in **Idexcel_Customers
(614414489128)** except the model, which is in **Los_Poc_Bedrock (382773571874)**.

```mermaid
flowchart LR
    U["User<br/>src/invoke.py / src/ui.py<br/>(laptop)"]
    subgraph POC["Idexcel_Customers 614414489128 - us-east-1"]
        A["Agent Runtime<br/>team_1_capstone_agent<br/>src/agent/main.py"]
        G["AgentCore Gateway<br/>team-1-capstone-gw"]
        M["MCP Runtime<br/>team_1_capstone_mcp<br/>src/mcp/server.py"]
        L[("CloudWatch Logs<br/>/aws/bedrock-agentcore/runtimes/...")]
    end
    subgraph BR["Los_Poc_Bedrock 382773571874"]
        B["Bedrock Converse<br/>Sonnet 4.6 + guardrail wikiohcy36my v16"]
    end
    LOS["LOS REST API<br/>losdevapi.cyncsoftware.com/relationship"]

    U -- "1. InvokeAgentRuntime - SigV4, your SSO profile poc-agents<br/>payload: prompt, authToken (tenant JWT), sessionId" --> A
    A -- "2. sts:AssumeRole CROSS_ACCOUNT_ROLE<br/>(as RuntimeRoleArn)" --> B
    A -- "3. MCP over HTTPS - SigV4 (runtime role)<br/>tool args: auth_token, session_id, request_id injected by AuthTokenHook" --> G
    G -- "4. InvokeAgentRuntime - SigV4, GATEWAY_IAM_ROLE" --> M
    M -- "5. HTTPS - Authorization: tenant JWT" --> LOS
    A -. logs .-> L
    M -. logs .-> L
    A -- "6. stream: thinking / chunk / done" --> U
```

## Hops and credentials

| # | From -> to | Protocol | Credential | Where it is set |
|---|---|---|---|---|
| 1 | Client -> Agent Runtime | `bedrock-agentcore:InvokeAgentRuntime`, HTTPS | **SigV4** with your SSO session (`AWS_PROFILE=poc-agents`, permission set `CYNC-LOS-POC-Dev-PS`) | `bootcamp.env`; `src/invoke.py` / `src/ui.py` find the ARN from the stack output `AgentRuntimeArn` |
| 1 | (payload) | JSON | **Tenant JWT** as `authToken` - the data boundary (whose LOS data) | `TENANT_TOKEN` in `.env`; never in code, prompt or logs |
| 2 | Agent Runtime -> Bedrock | Converse stream | Runtime role (`RuntimeRoleArn`) **assumes `CROSS_ACCOUNT_ROLE`** `arn:aws:iam::382773571874:role/Los-Poc-Bedrock-CrssAcc-Role`; every call goes through guardrail `wikiohcy36my` v16 | `template.yml` env `CROSS_ACCOUNT_ROLE`, `MODEL_ID`, `GUARDRAIL_*`; `los_agents_common.create_agent` |
| 3 | Agent Runtime -> Gateway | MCP streamable HTTP | **SigV4** signed with the runtime role (`initialize_tools()` / `mcp-proxy-for-aws`). The gateway has `AuthorizerType: NONE`; its only caller is this agent | env `AGENTCORE_GATEWAY_URL` = stack output `GatewayUrl` |
| 3 | (tool arguments) | MCP `tools/call` | `AuthTokenHook` writes `auth_token`, `session_id`, `request_id` into every tool call from server-side state and **overwrites** anything the model wrote | `src/agent/main.py` |
| 4 | Gateway -> MCP Runtime | `InvokeAgentRuntime` | **SigV4**, `GATEWAY_IAM_ROLE` credential provider (`bedrock-agentcore`) | `template.yml` `McpGatewayTarget` |
| 5 | MCP Runtime -> LOS | HTTPS REST, 10 s timeout | **Tenant JWT** in the `Authorization` header ("Bearer " stripped) | `src/mcp/tools/read_tools.py` `_get`, `crud_tools.py` `_send`; host from env `LOS_API_BASE_URL` + `/relationship` |
| 6 | Agent Runtime -> client | Streamed response | Same connection as hop 1 | `stream_model_events()` |

## Sessions and timeouts

| Setting | Value | Why |
|---|---|---|
| Gateway `SessionTimeoutInSeconds` | 3600 | The agent opens one MCP session at cold start; at the old 900 s it got "Session terminated" |
| MCP Runtime `IdleRuntimeSessionTimeout` | 3600 | Same - keep the MCP server session alive between calls |
| Agent Runtime `IdleRuntimeSessionTimeout` | 3600 | A conversation (`--session <id>`) stays alive an hour, so a user can confirm a write later |
| Conversation memory | in-process, per `sessionId` | `src/agent/main.py` `CONVERSATIONS` - lets "yes, create it" see the earlier preview |

## Write path (confirmation gate)

1. Turn 1 - user asks for a write. The tool returns `requiresConfirmation` + preview + `confirmationToken`.
   Nothing is sent to LOS. The token encodes the turn (`request_id`) and is signed over the arguments and the
   conversation (`session_id`).
2. The agent shows the preview and ends its turn.
3. Turn 2 - user says yes. New `request_id`. The tool accepts the token only because it is **from an earlier
   turn of the same conversation, for the same arguments**, then calls LOS.
4. Same-turn reuse, another conversation, or changed details -> a new preview, no write.

## Tracing one request through the logs

| Hop | Log group | What to look for |
|---|---|---|
| Agent | `/aws/bedrock-agentcore/runtimes/team_1_capstone_agent-<id>-DEFAULT` | `REQUEST_RECEIVED`, `Bedrock cross-account session ready`, `Tool #1: <tool>`, `converse_stream: stream ended` |
| MCP | `/aws/bedrock-agentcore/runtimes/team_1_capstone_mcp-<id>-DEFAULT` | `Processing request of type CallToolRequest`, then `GET /relationships/... -> 200` |
| LOS | (MCP log) | `HTTP Request: GET https://losdevapi.cyncsoftware.com/relationship/... "HTTP/1.1 200 OK"` |

Logs hold method, path and status only - never the token or request bodies.

## Example trace (eval preset p1, 2026-12-17, times UTC)

Session `team-1-eval-p1-a86c223f-9b48-41f8-83fb-c4e9bbe72f6b`, question "Show me the details for relationship XYZ0000254C".

| Time | Hop | Log line |
|---|---|---|
| 17:16:39.096 | 1 client -> agent | `REQUEST_RECEIVED container_init_to_request_received_ms=81846.1` |
| 17:16:42.767 | 2 agent -> model account | `Bedrock cross-account session ready ... role: arn:aws:iam::382773571874:role/Los-Poc-Bedrock-CrssAcc-Role` |
| 17:16:44.835 | model picks a tool | `Tool #1: get_relationship` |
| 17:16:45.412 | model turn ends to call the tool | `converse_stream: stream ended stop_reason=tool_use guardrail_id=wikiohcy36my`, guardrail INPUT passed |
| 17:16:46.120 | 3+4 agent -> gateway -> MCP | (MCP log) `Processing request of type CallToolRequest` |
| 17:16:49.322 | 5 MCP -> LOS | (MCP log) `GET https://losdevapi.cyncsoftware.com/relationship/relationships/XYZ0000254C "HTTP/1.1 200 OK"` |
| 17:16:52.477 | 6 answer streamed | `converse_stream: stream ended stop_reason=end_turn` |

To find a session's agent log stream: `aws logs filter-log-events --log-group-name <agent log group>
--log-stream-name-prefix runtime-logs-<sessionId> --profile poc-agents`. The MCP runtime has no session id in its
lines, so match it by time.
