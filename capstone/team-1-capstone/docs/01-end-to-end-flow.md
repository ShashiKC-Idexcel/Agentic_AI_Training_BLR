# 01 - The end-to-end flow

Keep this picture in mind all week. Every lab builds one arrow of it.

```
                        POC account                                        Model account
 ┌─────────────────────────────────────────────────────────────────┐   ┌──────────────────┐
 │                                                                 │   │                  │
 │  User / client                                                  │   │  Bedrock model   │
 │  (Global Assist, Claude Code)                                   │   │                  │
 │        │ Authorization: Bearer <tenant JWT>                     │   └────────▲─────────┘
 │        ▼                                                        │            │ (2) assume
 │  ┌───────────────┐   (4) tools   ┌─────────────┐   ┌──────────┐ │            │ CROSS_ACCOUNT_ROLE
 │  │ AgentCore     │──────────────►│ AgentCore   │──►│Intercept-│ │            │
 │  │ Runtime       │   SigV4       │ Gateway     │   │or λ      │ │            │
 │  │  └ your agent ├───────────────┼─────────────┼───┼──────────┼─┼────────────┘
 │  │   (Strands)   │               └─────────────┘   └────┬─────┘ │
 │  └──────┬────────┘                          token in      ▼       │
 │         │ (3) direct tool                   params._meta ┌──────────────┐
 │         ▼                                                │ MCP server   │
 │   LOS REST APIs ◄────────────────────────────────────────┤ (FastMCP on  │
 │   (tenant JWT)                                           │  Runtime)    │
 │                                                          └──────────────┘
 └─────────────────────────────────────────────────────────────────┘
```

## The four connections

| # | Connection | Credential that makes it work | Day |
|---|---|---|---|
| 1 | Client -> Runtime | Tenant JWT in `Authorization` header; reaches the agent as part of the request | 4 |
| 2 | Agent -> Model | STS AssumeRole into `CROSS_ACCOUNT_ROLE` (model account) | 1 |
| 3 | Agent / tool -> LOS API | Tenant JWT, injected into tool calls by `AuthTokenHook` - the model never supplies it | 2 |
| 4 | Agent / Claude Code -> Gateway -> MCP server | SigV4 to the gateway; interceptor moves the caller's JWT into `params._meta` for the server | 3 |

## Who owns what

| Piece | Who builds it | Where |
|---|---|---|
| Agent code, tools, prompts | You, with Claude Code | Your own folder (labs); your team's capstone folder |
| MCP server | You, with Claude Code | Your own folder (Lab 5); the capstone's, deployed as a Runtime |
| Gateway + interceptor | Already in the POC account | Shared - you add targets |
| Cross-account model role | Platform team | Model account |
| Dev pipeline | Core team | **Not touched in this training** |

## Self-check

1. Which credential is used on the agent -> model hop? On the tool -> LOS hop?
2. Why does the interceptor exist? (Hint: the raw `Authorization` header does not survive the gateway's signed call to the Runtime.)
3. Which of the four connections can you test with no AWS deployment at all?
